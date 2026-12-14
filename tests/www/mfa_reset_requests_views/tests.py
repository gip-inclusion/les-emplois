from urllib.parse import quote

import pytest
from django.urls import reverse
from django.utils import timezone
from freezegun import freeze_time
from pytest_django.asserts import assertContains, assertNotContains, assertRedirects

from itou.otp.enums import ResetRequestState
from itou.otp.models import ResetRequest
from itou.utils import constants as global_constants
from tests.companies.factories import CompanyMembershipFactory, CompanyWith2MembershipsFactory
from tests.institutions.factories import InstitutionWith2MembershipFactory
from tests.otp.factories import ItouTOTPDeviceFactory, ResetRequestFactory
from tests.prescribers.factories import PrescriberMembershipFactory, PrescriberOrganizationWith2MembershipFactory
from tests.users.factories import EmployerFactory


WEEKDAY = "2026-08-27 12:32"  # A thursday: the request is not suspicious
WEEKEND = "2026-08-29 12:32"  # A saturday: the request is suspicious (no audit trail)

LIST_URL = reverse("mfa_reset_requests_views:list")


def _admin_and_member(org):
    return (
        org.memberships.filter(is_admin=True).earliest("pk").user,
        org.memberships.filter(is_admin=False).earliest("pk").user,
    )


@pytest.fixture(
    params=[
        CompanyWith2MembershipsFactory,
        PrescriberOrganizationWith2MembershipFactory,
        InstitutionWith2MembershipFactory,
    ]
)
def org(request):
    return request.param()


def details_url(reset_request):
    return reverse("mfa_reset_requests_views:details", args=(reset_request.pk,))


def test_list_and_dashboard(client, org):
    admin, member = _admin_and_member(org)
    ItouTOTPDeviceFactory(user=member)
    client.force_login(admin)

    # No request yet: a simple link on the dashboard
    response = client.get(reverse("dashboard:index"))
    assertContains(response, f'href="{LIST_URL}"')
    assertNotContains(response, f'href="{LIST_URL}?only_pending=on"')
    response = client.get(LIST_URL)
    assertContains(response, "Aucune demande de réinitialisation pour le moment")

    with freeze_time(WEEKDAY):
        pending = ResetRequestFactory(user=member)
    done = ResetRequestFactory(user=member, state=ResetRequestState.DONE)
    cancelled = ResetRequestFactory(user=member, state=ResetRequestState.CANCELLED)
    # Requests from other organizations are not visible
    other = ResetRequestFactory(user=EmployerFactory())
    # The admin's own requests are not visible
    own = ResetRequestFactory(user=admin, state=ResetRequestState.DENIED)

    response = client.get(reverse("dashboard:index"))
    assertContains(response, f'href="{LIST_URL}?only_pending=on"')

    response = client.get(LIST_URL)
    assertContains(response, "3 résultats")
    for reset_request in (pending, done, cancelled):
        assertContains(response, details_url(reset_request))
    for reset_request in (other, own):
        assertNotContains(response, details_url(reset_request))
    assertContains(response, member.get_inverted_full_name())
    assertContains(response, str(org))
    assertContains(response, "27/08/2026")
    assertContains(response, "À traiter")
    assertContains(response, "Traitée")
    assertContains(response, "Annulée")

    response = client.get(LIST_URL, {"only_pending": "on"})
    assertContains(response, "1 résultat")
    assertContains(response, details_url(pending))
    assertNotContains(response, details_url(done))


def test_non_admins_cannot_access(client, org):
    admin, member = _admin_and_member(org)
    reset_request = ResetRequestFactory(user=admin)
    client.force_login(member)

    response = client.get(reverse("dashboard:index"))
    assertNotContains(response, LIST_URL)
    assert client.get(LIST_URL).status_code == 404
    assert client.get(details_url(reset_request)).status_code == 404
    assert client.post(details_url(reset_request), {"action": "deny"}).status_code == 404
    reset_request.refresh_from_db()
    assert reset_request.state == ResetRequestState.PENDING


def test_admin_cannot_process_requests_from_other_organizations(client):
    org = CompanyWith2MembershipsFactory()
    admin, _ = _admin_and_member(org)
    # A member of another organization the admin is a simple member of
    other_org = PrescriberOrganizationWith2MembershipFactory()
    PrescriberMembershipFactory(organization=other_org, user=admin, is_admin=False)
    _, other_member = _admin_and_member(other_org)
    reset_request = ResetRequestFactory(user=other_member)
    client.force_login(admin)

    assert client.get(details_url(reset_request)).status_code == 404
    assert client.post(details_url(reset_request), {"action": "accept", "attestation": "on"}).status_code == 404
    reset_request.refresh_from_db()
    assert reset_request.state == ResetRequestState.PENDING


def test_admin_cannot_process_own_request(client):
    org = CompanyWith2MembershipsFactory()
    admin, _ = _admin_and_member(org)
    reset_request = ResetRequestFactory(user=admin)
    client.force_login(admin)
    assert client.post(details_url(reset_request), {"action": "accept", "attestation": "on"}).status_code == 404


@freeze_time(WEEKDAY)
def test_accept(client, mailoutbox):
    org = CompanyWith2MembershipsFactory()
    admin, member = _admin_and_member(org)
    reset_request = ResetRequestFactory(user=member)
    client.force_login(admin)

    response = client.get(details_url(reset_request))
    assertContains(response, f"de {member.get_full_name()}")
    assertContains(response, "27/08/2026 à 14h32")
    assertContains(response, member.email)
    assertContains(response, "Ne vous fiez pas uniquement aux échanges par e-mail")
    assertNotContains(response, "Paramètres de connexion inhabituels")

    # The attestation is required
    response = client.post(details_url(reset_request), {"action": "accept"})
    assert response.status_code == 200
    assertContains(response, "Ce champ est obligatoire")
    reset_request.refresh_from_db()
    assert reset_request.state == ResetRequestState.PENDING
    assert mailoutbox == []

    response = client.post(details_url(reset_request), {"action": "accept", "attestation": "on"})
    assertRedirects(response, f"{LIST_URL}?only_pending=on")
    reset_request.refresh_from_db()
    assert reset_request.state == ResetRequestState.ACCEPTED
    transition = reset_request.logs.get()
    assert transition.user == admin
    [email] = mailoutbox
    assert email.to == [member.email]
    assert reset_request.reset_link in email.body

    # Cannot be processed twice
    response = client.post(details_url(reset_request), {"action": "deny"})
    assertRedirects(response, f"{LIST_URL}?only_pending=on")
    reset_request.refresh_from_db()
    assert reset_request.state == ResetRequestState.ACCEPTED

    response = client.get(details_url(reset_request))
    assertNotContains(response, "Accepter")
    assertContains(response, "Traitée")


@freeze_time(WEEKDAY)
def test_deny(client, mailoutbox):
    org = PrescriberOrganizationWith2MembershipFactory()
    admin, member = _admin_and_member(org)
    reset_request = ResetRequestFactory(user=member)
    client.force_login(admin)

    # No attestation required to deny
    response = client.post(details_url(reset_request), {"action": "deny"})
    assertRedirects(response, f"{LIST_URL}?only_pending=on")
    reset_request.refresh_from_db()
    assert reset_request.state == ResetRequestState.DENIED
    [email] = mailoutbox
    assert email.to == [member.email]


@pytest.mark.parametrize("data", [{}, {"action": "unknown"}])
def test_unknown_action(client, data):
    org = CompanyWith2MembershipsFactory()
    admin, member = _admin_and_member(org)
    reset_request = ResetRequestFactory(user=member)
    client.force_login(admin)

    response = client.post(details_url(reset_request), data | {"attestation": "on"})
    assert response.status_code == 400
    reset_request.refresh_from_db()
    assert reset_request.state == ResetRequestState.PENDING


@freeze_time(WEEKEND)
def test_suspicious_request(client):
    org = CompanyWith2MembershipsFactory()
    admin, member = _admin_and_member(org)
    reset_request = ResetRequestFactory(user=member)
    assert reset_request.is_suspicious
    client.force_login(admin)

    response = client.get(details_url(reset_request))
    assertContains(response, "Paramètres de connexion inhabituels")
    assertContains(response, "J’atteste avoir pris connaissance de l’alerte ci-dessus")
    assertNotContains(response, "Ne vous fiez pas uniquement aux échanges par e-mail")


@freeze_time(WEEKDAY)
@pytest.mark.parametrize("action", ["accept", "deny"])
def test_back_url(client, action):
    org = CompanyWith2MembershipsFactory()
    admin, member = _admin_and_member(org)
    reset_request = ResetRequestFactory(user=member)
    client.force_login(admin)
    back_url = "/some/page?param=1"
    url = f"{details_url(reset_request)}?back_url={quote(back_url)}"

    response = client.get(url)
    assertContains(response, f'href="{back_url}"')

    response = client.post(url, {"action": action, "attestation": "on"})
    assertRedirects(response, back_url, fetch_redirect_response=False)


def test_unsafe_back_url(client):
    org = CompanyWith2MembershipsFactory()
    admin, member = _admin_and_member(org)
    reset_request = ResetRequestFactory(user=member)
    client.force_login(admin)

    response = client.post(f"{details_url(reset_request)}?back_url=https://evil.com", {"action": "deny"})
    assertRedirects(response, f"{LIST_URL}?only_pending=on")


def test_list_links_to_details_with_back_url(client):
    org = CompanyWith2MembershipsFactory()
    admin, member = _admin_and_member(org)
    reset_request = ResetRequestFactory(user=member)
    client.force_login(admin)

    response = client.get(LIST_URL, {"only_pending": "on", "page": 1})
    back_url = quote(f"{LIST_URL}?only_pending=on&page=1")
    assertContains(response, f"{details_url(reset_request)}?back_url={back_url}")


def test_list_empty_with_only_pending_filter(client):
    org = CompanyWith2MembershipsFactory()
    admin, member = _admin_and_member(org)
    ResetRequestFactory(user=member, state=ResetRequestState.DONE)
    client.force_login(admin)

    response = client.get(LIST_URL, {"only_pending": "on"})
    assertContains(response, "0 résultat")
    assertContains(response, "Aucune demande à traiter")
    assertContains(response, f'href="{LIST_URL}"')
    assertNotContains(response, "Aucune demande de réinitialisation pour le moment")

    response = client.get(LIST_URL)
    assertContains(response, "1 résultat")
    assertNotContains(response, "Aucune demande à traiter")


def test_admin_of_several_organizations(client):
    org1 = CompanyWith2MembershipsFactory()
    admin, member1 = _admin_and_member(org1)
    org2 = PrescriberOrganizationWith2MembershipFactory()
    PrescriberMembershipFactory(organization=org2, user=admin, is_admin=True)
    _, member2 = _admin_and_member(org2)
    # member2 is also a member of org1
    CompanyMembershipFactory(company=org1, user=member2, is_admin=False)
    req1 = ResetRequestFactory(user=member1)
    req2 = ResetRequestFactory(user=member2)
    client.force_login(admin)

    response = client.get(LIST_URL)
    assertContains(response, "2 résultats")
    assertContains(response, details_url(req1))
    assertContains(response, details_url(req2))
    assert ResetRequest.objects.count() == 2


def _set_current_organization(client, organization):
    session = client.session
    session[global_constants.ITOU_SESSION_CURRENT_ORGANIZATION_KEY] = organization.organization_switch_key
    session.save()


def test_dashboard_counts_requests_of_all_administered_organizations(client):
    org1 = CompanyWith2MembershipsFactory()
    admin, member1 = _admin_and_member(org1)
    org2 = PrescriberOrganizationWith2MembershipFactory()
    PrescriberMembershipFactory(organization=org2, user=admin, is_admin=True)
    _, member2 = _admin_and_member(org2)
    ResetRequestFactory(user=member1)
    ResetRequestFactory(user=member2)
    ResetRequestFactory(user=member2, state=ResetRequestState.DONE)
    ResetRequestFactory(user=admin)  # The admin's own request is not counted
    client.force_login(admin)

    for organization in (org1, org2):
        _set_current_organization(client, organization)
        response = client.get(reverse("dashboard:index"))
        assert response.context["pending_mfa_reset_requests"] == 2
        assertContains(response, f'href="{LIST_URL}?only_pending=on"')


def test_dashboard_displayed_when_admin_of_another_organization(client):
    org1 = CompanyWith2MembershipsFactory()
    admin, member1 = _admin_and_member(org1)
    org2 = PrescriberOrganizationWith2MembershipFactory()
    PrescriberMembershipFactory(organization=org2, user=admin, is_admin=False)
    _, member2 = _admin_and_member(org2)
    ResetRequestFactory(user=member2)  # Not counted: the user is a simple member of org2
    ItouTOTPDeviceFactory(user=member1)
    client.force_login(admin)
    _set_current_organization(client, org2)

    response = client.get(reverse("dashboard:index"))
    assert response.context["pending_mfa_reset_requests"] == 0
    assertContains(response, f'href="{LIST_URL}"')
    assertNotContains(response, f'href="{LIST_URL}?only_pending=on"')

    ResetRequestFactory(user=member1)
    response = client.get(reverse("dashboard:index"))
    assert response.context["pending_mfa_reset_requests"] == 1
    assertContains(response, f'href="{LIST_URL}?only_pending=on"')


def test_dashboard_link_hidden_when_no_member_uses_totp(client):
    org1 = CompanyWith2MembershipsFactory()
    admin, member1 = _admin_and_member(org1)
    org2 = PrescriberOrganizationWith2MembershipFactory()
    PrescriberMembershipFactory(organization=org2, user=admin, is_admin=False)
    _, member2 = _admin_and_member(org2)
    # Not taken into account: the admin's own device, a disabled device,
    # and the device of a member of an organization the user doesn't administer
    ItouTOTPDeviceFactory(user=admin)
    ItouTOTPDeviceFactory(user=member1, disabled_at=timezone.now())
    ItouTOTPDeviceFactory(user=member2)
    client.force_login(admin)

    response = client.get(reverse("dashboard:index"))
    assert response.context["pending_mfa_reset_requests"] is None
    assertNotContains(response, LIST_URL)

    ItouTOTPDeviceFactory(user=member1)
    response = client.get(reverse("dashboard:index"))
    assert response.context["pending_mfa_reset_requests"] == 0
    assertContains(response, f'href="{LIST_URL}"')
