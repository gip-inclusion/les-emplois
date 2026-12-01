import pytest
from django.urls import reverse
from itoutils.django.testing import assertSnapshotQueries
from pytest_django.asserts import assertContains, assertNotContains

from itou.cities.models import DirectoryActiveCity
from itou.directory.models import DirectoryProfile
from itou.www.directory_views.views import MembershipKind
from tests.cities.factories import create_city_geispolsheim, create_city_vannes
from tests.companies.factories import CompanyFactory, CompanyMembershipFactory
from tests.prescribers.factories import PrescriberMembershipFactory
from tests.www.directory_views.utils import MEMBERSHIP_TO_KIND


ADDRESS_ICON = '<i class="ri-map-pin-2-line fw-normal me-2" aria-hidden="true"></i>'
WEBSITE_ICON = '<i class="ri-global-line fw-normal me-2" aria-hidden="true"></i>'
NOT_PROVIDED = '<i class="text-disabled">Non renseigné</i>'


@pytest.fixture
def directory_active_city():
    city = create_city_vannes()
    DirectoryActiveCity.objects.create(city=city)
    return city


@pytest.fixture
def directory_user(directory_active_city):
    return CompanyMembershipFactory(
        company__coords=directory_active_city.coords, company__insee_city=directory_active_city
    ).user


def detail_url(membership):
    return reverse(
        "directory:membership_detail",
        kwargs={"membership_kind": MEMBERSHIP_TO_KIND[membership._meta.model], "membership_id": membership.id},
    )


@pytest.mark.parametrize(
    "membership_factory",
    [
        pytest.param(lambda coords: CompanyMembershipFactory(company__coords=coords), id="company_membership"),
        pytest.param(
            lambda coords: PrescriberMembershipFactory(organization__coords=coords), id="prescriber_membership"
        ),
    ],
)
def test_membership_detail(client, directory_active_city, directory_user, membership_factory, snapshot):
    membership = membership_factory(directory_active_city.coords)

    client.force_login(directory_user)
    with assertSnapshotQueries(snapshot):
        response = client.get(detail_url(membership))

    assert response.status_code == 200


def test_back_url_is_preserved(client, directory_active_city, directory_user):
    membership = CompanyMembershipFactory(company__coords=directory_active_city.coords)
    back_url = f"{reverse('directory:people_results')}?page=2"

    client.force_login(directory_user)
    response = client.get(detail_url(membership), {"back_url": back_url})

    assertContains(response, f'href="{back_url}"')


def test_display_function(client, directory_active_city, directory_user):
    membership = CompanyMembershipFactory(
        company__coords=directory_active_city.coords, function="Chargée de recrutement"
    )

    client.force_login(directory_user)
    response = client.get(detail_url(membership))

    assertContains(
        response,
        f"<p>Chargée de recrutement - {membership.company.display_name}</p>",
        html=True,
    )


@pytest.mark.parametrize(
    "membership_factory,expected",
    [
        pytest.param(lambda coords: CompanyMembershipFactory(company__coords=coords), "Employeur", id="company"),
        pytest.param(
            lambda coords: PrescriberMembershipFactory(organization__coords=coords, organization__authorized=True),
            "Prescripteur habilité",
            id="authorized_prescriber",
        ),
        pytest.param(
            lambda coords: PrescriberMembershipFactory(organization__coords=coords), "Orienteur", id="prescriber"
        ),
    ],
)
def test_function_fallback_on_member_kind(client, directory_active_city, directory_user, membership_factory, expected):
    membership = membership_factory(directory_active_city.coords)

    client.force_login(directory_user)
    response = client.get(detail_url(membership))

    assertContains(
        response,
        f"<p>{expected} - {membership.get_organization().display_name}</p>",
        html=True,
    )


def test_display_contact_info(client, directory_active_city, directory_user):
    user_email = "alice@example.com"
    user_phone = "0601020304"
    company_email = "contact@example.com"
    company_phone = "0299999999"
    company_website = "https://example.com"

    membership = CompanyMembershipFactory(
        company__coords=directory_active_city.coords,
        user__email=user_email,
        user__phone=user_phone,
        company__email=company_email,
        company__phone=company_phone,
        company__website=company_website,
    )

    client.force_login(directory_user)
    response = client.get(detail_url(membership))

    assertContains(response, user_email)
    assertContains(response, user_phone)
    assertContains(response, company_email)
    assertContains(response, company_phone)
    assertContains(response, company_website)
    assertContains(response, WEBSITE_ICON)
    assertContains(response, ADDRESS_ICON)
    assertNotContains(response, NOT_PROVIDED)


def test_user_without_phone(client, directory_active_city, directory_user):
    membership = CompanyMembershipFactory(company__coords=directory_active_city.coords, user__phone="")

    client.force_login(directory_user)
    response = client.get(detail_url(membership))

    assertContains(response, NOT_PROVIDED, count=1)


def test_organization_without_email_nor_phone(client, directory_active_city, directory_user):
    membership = CompanyMembershipFactory(
        company__coords=directory_active_city.coords, company__email="", company__phone=""
    )

    client.force_login(directory_user)
    response = client.get(detail_url(membership))

    assertContains(response, NOT_PROVIDED, count=2)


def test_organization_without_address_nor_website(client, directory_active_city, directory_user):
    membership = CompanyMembershipFactory(
        company__coords=directory_active_city.coords, company__address_line_1="", company__website=""
    )

    client.force_login(directory_user)
    response = client.get(detail_url(membership))

    assertNotContains(response, ADDRESS_ICON)
    assertNotContains(response, WEBSITE_ICON)


@pytest.mark.parametrize("membership_kind", [MembershipKind.PRESCRIBER, "institution"])
def test_invalid_membership_kind(client, directory_active_city, directory_user, membership_kind):
    membership = CompanyMembershipFactory(company__coords=directory_active_city.coords)

    client.force_login(directory_user)
    response = client.get(
        reverse(
            "directory:membership_detail",
            kwargs={"membership_kind": membership_kind, "membership_id": membership.id},
        )
    )

    assert response.status_code == 404


def test_organization_out_of_radius(client, directory_user):
    geispolsheim = create_city_geispolsheim()
    membership = CompanyMembershipFactory(company__coords=geispolsheim.coords)

    client.force_login(directory_user)
    response = client.get(detail_url(membership))

    assert response.status_code == 404


def test_opted_out_user(client, directory_active_city, directory_user):
    membership = CompanyMembershipFactory(company__coords=directory_active_city.coords)
    DirectoryProfile.objects.create(user=membership.user, is_opted_out=True)

    client.force_login(directory_user)
    response = client.get(detail_url(membership))

    assert response.status_code == 404


def test_inactive_company(client, directory_active_city, directory_user):
    inactive_company = CompanyFactory(
        subject_to_iae_rules=True,
        convention__is_active=False,
        coords=directory_active_city.coords,
    )
    membership = CompanyMembershipFactory(company=inactive_company)

    client.force_login(directory_user)
    response = client.get(detail_url(membership))

    assert response.status_code == 404


def test_inactive_membership(client, directory_active_city, directory_user):
    membership = CompanyMembershipFactory(company__coords=directory_active_city.coords, is_active=False)

    client.force_login(directory_user)
    response = client.get(detail_url(membership))

    assert response.status_code == 404


def test_inactive_user(client, directory_active_city, directory_user):
    membership = CompanyMembershipFactory(company__coords=directory_active_city.coords, user__is_active=False)

    client.force_login(directory_user)
    response = client.get(detail_url(membership))

    assert response.status_code == 404
