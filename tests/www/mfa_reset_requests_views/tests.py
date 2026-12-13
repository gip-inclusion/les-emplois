from urllib.parse import quote

import pytest
from django.urls import reverse
from freezegun import freeze_time
from pytest_django.asserts import assertContains, assertNotContains, assertRedirects

from itou.otp.enums import ResetRequestState
from tests.companies.factories import CompanyWith2MembershipsFactory
from tests.institutions.factories import InstitutionWith2MembershipFactory
from tests.otp.factories import ResetRequestFactory
from tests.prescribers.factories import PrescriberMembershipFactory, PrescriberOrganizationWith2MembershipFactory


WEEKDAY = "2026-08-27 12:32"  # A thursday: the request is not suspicious
WEEKEND = "2026-08-29 12:32"  # A saturday: the request is suspicious (no audit trail)

DASHBOARD_URL = reverse("dashboard:index")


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


def test_non_admins_cannot_access(client, org):
    admin, member = _admin_and_member(org)
    reset_request = ResetRequestFactory(user=admin)
    client.force_login(member)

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
    assertRedirects(response, DASHBOARD_URL)
    reset_request.refresh_from_db()
    assert reset_request.state == ResetRequestState.ACCEPTED
    transition = reset_request.logs.get()
    assert transition.user == admin
    [email] = mailoutbox
    assert email.to == [member.email]
    assert reset_request.reset_link in email.body

    # Cannot be processed twice
    response = client.post(details_url(reset_request), {"action": "deny"})
    assertRedirects(response, DASHBOARD_URL)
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
    assertRedirects(response, DASHBOARD_URL)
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
    assertRedirects(response, DASHBOARD_URL)
