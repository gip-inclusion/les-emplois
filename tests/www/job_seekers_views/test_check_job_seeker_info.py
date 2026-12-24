import datetime

import pytest
from django.urls import reverse
from pytest_django.asserts import assertContains, assertRedirects

from itou.asp.models import Country
from itou.companies.enums import CompanyKind
from itou.users.enums import LackOfPoleEmploiId
from itou.www.apply.views.submit_views import APPLY_SESSION_KIND
from tests.cities.factories import create_city_geispolsheim
from tests.companies.factories import CompanyFactory
from tests.prescribers.factories import PrescriberFactory, PrescriberMembershipFactory
from tests.users.factories import JobSeekerFactory
from tests.utils.testing import get_session_name
from tests.www.apply.test_submit import CHECK_INFO_ADDRESS_POST_DATA, fake_session_initialization


EXPLANATION = (
    "Ces informations n’ont pas été demandées lors de la création du profil de l’usager. "
    "Elles sont nécessaires pour postuler."
)


def check_infos_url(apply_session):
    return reverse("job_seekers_views:check_job_seeker_info", kwargs={"session_uuid": apply_session.name})


def complete_job_seeker(**kwargs):
    """A job seeker with every field required to apply."""
    return JobSeekerFactory(
        jobseeker_profile__with_pole_emploi_id=True,
        jobseeker_profile__birth_country=Country.objects.exclude(pk=Country.FRANCE_ID).order_by("pk").first(),
        with_ban_geoloc_address=True,
        **{"phone": "0123456789", **kwargs},
    )


@pytest.mark.usefixtures("mock_get_geocoding_data_resolved")
class TestCheckJobSeekerInformations:
    def test_missing_infos_are_collected_and_saved(self, client):
        create_city_geispolsheim()
        company = CompanyFactory(with_membership=True, kind=CompanyKind.AI)
        prescriber = PrescriberFactory(membership__organization__authorized=True)
        client.force_login(prescriber)
        job_seeker = JobSeekerFactory(
            jobseeker_profile__nir="",
            jobseeker_profile__birthdate=None,
            jobseeker_profile__pole_emploi_id="",
            phone="",
        )
        apply_session = fake_session_initialization(client, company, job_seeker, {})
        url = check_infos_url(apply_session)

        response = client.get(url)
        assertContains(response, EXPLANATION)
        assert set(response.context["forms"]["personal_data"].fields) == {
            "nir",
            "lack_of_nir",
            "lack_of_nir_reason",
            "pole_emploi_id",
            "lack_of_pole_emploi_id_reason",
        }
        assert list(response.context["forms"]["birth_data"].fields) == ["birth_place", "birth_country", "birthdate"]
        assert "address_line_1" in response.context["forms"]["user_address"].fields
        assert list(response.context["forms"]["contact"].fields) == ["phone"]

        country = Country.objects.exclude(pk=Country.FRANCE_ID).order_by("pk").first()
        post_data = {
            "nir": "178122978200508",
            "birthdate": "20/12/1978",
            "birth_country": country.pk,
            "pole_emploi_id": "3454471C",
            "phone": "0610203040",
        } | CHECK_INFO_ADDRESS_POST_DATA
        response = client.post(url, data=post_data)
        assertRedirects(
            response,
            reverse("apply:step_check_prev_applications", kwargs={"session_uuid": apply_session.name}),
            fetch_redirect_response=False,
        )

        job_seeker.refresh_from_db()
        job_seeker.jobseeker_profile.refresh_from_db()
        assert job_seeker.jobseeker_profile.nir == "178122978200508"
        assert job_seeker.jobseeker_profile.birthdate == datetime.date(1978, 12, 20)
        assert job_seeker.jobseeker_profile.birth_country == country
        assert job_seeker.jobseeker_profile.pole_emploi_id == "3454471C"
        assert job_seeker.phone == "0610203040"
        assert job_seeker.address_line_1 == CHECK_INFO_ADDRESS_POST_DATA["address_line_1"]

    def test_step_is_skipped_when_nothing_is_missing(self, client):
        company = CompanyFactory(with_membership=True, kind=CompanyKind.AI)
        prescriber = PrescriberFactory(membership__organization__authorized=True)
        client.force_login(prescriber)
        job_seeker = complete_job_seeker()
        apply_session = fake_session_initialization(client, company, job_seeker, {})

        response = client.get(check_infos_url(apply_session))
        assertRedirects(
            response,
            reverse("apply:step_check_prev_applications", kwargs={"session_uuid": apply_session.name}),
            fetch_redirect_response=False,
        )

    def test_step_is_skipped_without_edit_permission(self, client):
        company = CompanyFactory(with_membership=True, kind=CompanyKind.AI)
        # An "orienteur" can not edit the personal information of a job seeker they did not create.
        prescriber = PrescriberMembershipFactory(organization__authorized=False).user
        client.force_login(prescriber)
        job_seeker = JobSeekerFactory(jobseeker_profile__birthdate=None, phone="")
        apply_session = fake_session_initialization(client, company, job_seeker, {})

        response = client.get(check_infos_url(apply_session))
        assertRedirects(
            response,
            reverse("apply:step_check_prev_applications", kwargs={"session_uuid": apply_session.name}),
            fetch_redirect_response=False,
        )

    @pytest.mark.parametrize("actor", ["authorized_prescriber", "employer", "creator_orienteur"])
    def test_screen_is_displayed_to_the_professional_applying(self, client, actor):
        company = CompanyFactory(with_membership=True, kind=CompanyKind.AI)
        job_seeker = JobSeekerFactory(jobseeker_profile__birthdate=None)
        if actor == "authorized_prescriber":
            user = PrescriberFactory(membership__organization__authorized=True)
        elif actor == "employer":
            user = company.members.get()
        else:
            user = PrescriberMembershipFactory(organization__authorized=False).user
            job_seeker.created_by = user
            job_seeker.save(update_fields=["created_by"])
        client.force_login(user)
        apply_session = fake_session_initialization(client, company, job_seeker, {})

        response = client.get(check_infos_url(apply_session))
        assertContains(response, EXPLANATION)

    def test_job_seekers_are_only_asked_the_approval_lookup_fields(self, client):
        """Job seekers fill in what allows us to find a pre-existing approval, nothing more."""
        company = CompanyFactory(with_membership=True, kind=CompanyKind.AI)
        job_seeker = JobSeekerFactory(
            jobseeker_profile__nir="",
            jobseeker_profile__birthdate=None,
            jobseeker_profile__pole_emploi_id="",
            phone="",
        )
        client.force_login(job_seeker)
        apply_session = fake_session_initialization(client, company, job_seeker, {})
        url = check_infos_url(apply_session)

        response = client.get(url)
        # The NIR was asked on the previous step, the birth place and the address are for professionals.
        assert list(response.context["forms"]["personal_data"].fields) == [
            "pole_emploi_id",
            "lack_of_pole_emploi_id_reason",
        ]
        assert list(response.context["forms"]["birth_data"].fields) == ["birthdate"]
        assert response.context["forms"]["user_address"] is None
        assert list(response.context["forms"]["contact"].fields) == ["phone"]

        response = client.post(
            url,
            data={"birthdate": "20/12/1978", "pole_emploi_id": "1234567A", "phone": "0610203040"},
        )
        assertRedirects(
            response,
            reverse("apply:step_check_prev_applications", kwargs={"session_uuid": apply_session.name}),
            fetch_redirect_response=False,
        )
        job_seeker.refresh_from_db()
        assert job_seeker.jobseeker_profile.birthdate == datetime.date(1978, 12, 20)
        assert job_seeker.jobseeker_profile.pole_emploi_id == "1234567A"
        assert job_seeker.phone == "0610203040"

    @pytest.mark.parametrize("actor", ["authorized_prescriber", "job_seeker"])
    def test_step_is_skipped_when_only_the_phone_is_missing(self, client, actor):
        """The phone is optional, like on the job seeker edition form: it alone does not show the screen."""
        company = CompanyFactory(with_membership=True, kind=CompanyKind.AI)
        job_seeker = complete_job_seeker(phone="")
        if actor == "authorized_prescriber":
            client.force_login(PrescriberFactory(membership__organization__authorized=True))
        else:
            client.force_login(job_seeker)
        apply_session = fake_session_initialization(client, company, job_seeker, {})

        response = client.get(check_infos_url(apply_session))
        assertRedirects(
            response,
            reverse("apply:step_check_prev_applications", kwargs={"session_uuid": apply_session.name}),
            fetch_redirect_response=False,
        )

    def test_phone_can_be_left_empty(self, client):
        """The phone never blocks: the screen is shown for the other fields and submits without it."""
        create_city_geispolsheim()
        company = CompanyFactory(with_membership=True, kind=CompanyKind.AI)
        prescriber = PrescriberFactory(membership__organization__authorized=True)
        client.force_login(prescriber)
        job_seeker = JobSeekerFactory(jobseeker_profile__pole_emploi_id="", phone="")
        apply_session = fake_session_initialization(client, company, job_seeker, {})
        url = check_infos_url(apply_session)

        response = client.get(url)
        assert response.context["forms"]["contact"].fields["phone"].required is False

        post_data = {
            "phone": "",
            "birth_country": Country.objects.exclude(pk=Country.FRANCE_ID).order_by("pk").first().pk,
            "lack_of_pole_emploi_id_reason": LackOfPoleEmploiId.REASON_NOT_REGISTERED.value,
        } | CHECK_INFO_ADDRESS_POST_DATA
        response = client.post(url, data=post_data)
        assertRedirects(
            response,
            reverse("apply:step_check_prev_applications", kwargs={"session_uuid": apply_session.name}),
            fetch_redirect_response=False,
        )
        job_seeker.refresh_from_db()
        assert job_seeker.phone == ""

    def test_apply_start_with_a_known_job_seeker_goes_through_the_step(self, client):
        company = CompanyFactory(with_membership=True, kind=CompanyKind.AI)
        prescriber = PrescriberFactory(membership__organization__authorized=True)
        client.force_login(prescriber)
        job_seeker = JobSeekerFactory(jobseeker_profile__birthdate=None)

        response = client.get(
            reverse("apply:start", kwargs={"company_pk": company.pk}),
            {"job_seeker_public_id": job_seeker.public_id},
        )
        apply_session_name = get_session_name(client.session, APPLY_SESSION_KIND)
        assertRedirects(
            response,
            reverse("job_seekers_views:check_job_seeker_info", kwargs={"session_uuid": apply_session_name}),
            fetch_redirect_response=False,
        )

    def test_stored_nir_and_birthdate_inconsistency_does_not_block(self, client):
        """Neither field is editable here, the user must not be stuck on this screen."""
        create_city_geispolsheim()
        company = CompanyFactory(with_membership=True, kind=CompanyKind.AI)
        prescriber = PrescriberFactory(membership__organization__authorized=True)
        client.force_login(prescriber)
        job_seeker = JobSeekerFactory(
            jobseeker_profile__nir="199127500000056",  # nir indicates birthday in December 1999
            jobseeker_profile__birthdate=datetime.date(1970, 1, 1),
            title="M",
        )
        apply_session = fake_session_initialization(client, company, job_seeker, {})
        url = check_infos_url(apply_session)

        response = client.get(url)
        assert "nir" not in response.context["forms"]["personal_data"].fields
        assert "birthdate" not in response.context["forms"]["birth_data"].fields

        post_data = {
            "birth_country": Country.objects.exclude(pk=Country.FRANCE_ID).order_by("pk").first().pk,
            "lack_of_pole_emploi_id_reason": LackOfPoleEmploiId.REASON_NOT_REGISTERED.value,
        } | CHECK_INFO_ADDRESS_POST_DATA
        response = client.post(url, data=post_data)
        assertRedirects(
            response,
            reverse("apply:step_check_prev_applications", kwargs={"session_uuid": apply_session.name}),
            fetch_redirect_response=False,
        )

    @pytest.mark.parametrize(
        "typed,expected",
        [
            ("0612345678", "0612345678"),
            ("06 12 34 56 78", "0612345678"),
            ("06.12.34.56.78", "0612345678"),
            ("+33 6 12 34 56 78", "0612345678"),
            ("0033612345678", "0612345678"),
        ],
    )
    def test_phone_is_normalized(self, client, typed, expected):
        create_city_geispolsheim()
        company = CompanyFactory(with_membership=True, kind=CompanyKind.AI)
        prescriber = PrescriberFactory(membership__organization__authorized=True)
        client.force_login(prescriber)
        job_seeker = JobSeekerFactory(phone="")
        apply_session = fake_session_initialization(client, company, job_seeker, {})
        url = check_infos_url(apply_session)

        post_data = {
            "phone": typed,
            "birth_country": Country.objects.exclude(pk=Country.FRANCE_ID).order_by("pk").first().pk,
            "lack_of_pole_emploi_id_reason": LackOfPoleEmploiId.REASON_NOT_REGISTERED.value,
        } | CHECK_INFO_ADDRESS_POST_DATA
        response = client.post(url, data=post_data)
        assertRedirects(
            response,
            reverse("apply:step_check_prev_applications", kwargs={"session_uuid": apply_session.name}),
            fetch_redirect_response=False,
        )
        job_seeker.refresh_from_db()
        assert job_seeker.phone == expected

    @pytest.mark.parametrize("typed", ["abcd", "0612345", "06123456789012"])
    def test_invalid_phone_is_refused(self, client, typed):
        create_city_geispolsheim()
        company = CompanyFactory(with_membership=True, kind=CompanyKind.AI)
        prescriber = PrescriberFactory(membership__organization__authorized=True)
        client.force_login(prescriber)
        job_seeker = JobSeekerFactory(phone="")
        apply_session = fake_session_initialization(client, company, job_seeker, {})
        url = check_infos_url(apply_session)

        post_data = {
            "phone": typed,
            "birth_country": Country.objects.exclude(pk=Country.FRANCE_ID).order_by("pk").first().pk,
            "lack_of_pole_emploi_id_reason": LackOfPoleEmploiId.REASON_NOT_REGISTERED.value,
        } | CHECK_INFO_ADDRESS_POST_DATA
        response = client.post(url, data=post_data)
        assertContains(response, "Saisissez un numéro de téléphone valide, par exemple 06 12 34 56 78.")
        job_seeker.refresh_from_db()
        assert job_seeker.phone == ""

    def test_inconsistent_nir_and_birthdate(self, client):
        create_city_geispolsheim()
        company = CompanyFactory(with_membership=True, kind=CompanyKind.AI)
        prescriber = PrescriberFactory(membership__organization__authorized=True)
        client.force_login(prescriber)
        job_seeker = JobSeekerFactory(
            jobseeker_profile__nir="178122978200508",
            jobseeker_profile__birthdate=None,
            title="M",
        )
        apply_session = fake_session_initialization(client, company, job_seeker, {})

        post_data = {
            "birthdate": "20/11/1978",  # inconsistent with the NIR
            "birth_country": Country.objects.exclude(pk=Country.FRANCE_ID).order_by("pk").first().pk,
            "lack_of_pole_emploi_id_reason": LackOfPoleEmploiId.REASON_NOT_REGISTERED.value,
        } | CHECK_INFO_ADDRESS_POST_DATA
        response = client.post(check_infos_url(apply_session), data=post_data)
        assertContains(
            response,
            "La date de naissance renseignée ne correspond pas au numéro de sécurité "
            "sociale 178122978200508 enregistré.",
        )
        job_seeker.jobseeker_profile.refresh_from_db()
        assert job_seeker.jobseeker_profile.birthdate is None
