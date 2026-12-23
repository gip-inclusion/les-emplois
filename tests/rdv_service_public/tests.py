import datetime

import httpx
import pytest
from django.db import IntegrityError
from django.utils import timezone
from freezegun import freeze_time

from itou.common_apps.address.models import lat_lon_to_coords
from itou.companies.models import Company
from itou.rdv_service_public.enums import AppointmentProposalError, AppointmentProposalState
from itou.rdv_service_public.models import AppointmentProposal, OAuthToken
from itou.rdv_service_public.tasks import async_create_rdv_plan, schedule_rdv_plan_creation
from itou.rdv_service_public.utils import (
    DEFAULT_MOTIFS,
    CannotJoinOrganisationError,
    add_employer_to_organisation,
    set_up_organisation,
)
from itou.utils.apis.rdv_service_public import (
    RdvServicePublicApiClient,
    RdvServicePublicApiError,
    RdvServicePublicRequestRefusedError,
    TokenData,
)
from itou.utils.mocks.rdv_service_public import (
    RDV_SERVICE_PUBLIC_AGENT_BODY,
    RDV_SERVICE_PUBLIC_LIEU_BODY,
    RDV_SERVICE_PUBLIC_MOTIF_BODY,
    RDV_SERVICE_PUBLIC_ORGANISATION_BODY,
    RDV_SERVICE_PUBLIC_RDV_PLAN_BODY,
    RDV_SERVICE_PUBLIC_TOKEN_BODY,
)
from tests.companies.factories import CompanyFactory, CompanyMembershipFactory
from tests.rdv_service_public.factories import AppointmentProposalFactory, OAuthTokenFactory
from tests.users.factories import EmployerFactory


BASE_URL = "https://rdv-service-public.fake"
TOKEN_URL = f"{BASE_URL}/oauth/token"
ORGANISATIONS_URL = f"{BASE_URL}/api/v1/organisations"
MOTIFS_URL = f"{BASE_URL}/api/v1/motifs"
LIEUX_URL = f"{BASE_URL}/api/v1/lieux"
AGENTS_URL = f"{BASE_URL}/api/v1/agents"
RDV_PLANS_URL = f"{BASE_URL}/api/v1/rdv_plans"
JOB_APPLICATION_URL = "http://localhost:8000/job-application"


@pytest.fixture(autouse=True)
def rdvsp_settings(settings):
    settings.RDV_SERVICE_PUBLIC_BASE_URL = BASE_URL
    settings.RDV_SERVICE_PUBLIC_CLIENT_ID = "client-id"
    settings.RDV_SERVICE_PUBLIC_CLIENT_SECRET = "S3cr3t!"
    return settings


def mock_get_organisation_ids(respx_mock, organisation_ids):
    respx_mock.get(ORGANISATIONS_URL).respond(200, json={"organisations": [{"id": pk} for pk in organisation_ids]})


class TestGetFresh:
    def test_no_token(self, respx_mock):
        # The token of another user
        OAuthTokenFactory()
        assert OAuthToken.get_fresh(EmployerFactory()) is None

    def test_valid_token(self, respx_mock):
        token = OAuthTokenFactory(expires_at=timezone.now() + datetime.timedelta(minutes=2))

        fresh_token = OAuthToken.get_fresh(token.user)
        assert fresh_token == token
        assert fresh_token.access_token == token.access_token

    @freeze_time("2026-11-18 10:00")
    def test_refresh(self, respx_mock):
        token = OAuthTokenFactory(
            refresh_token="old-refresh-token",
            expires_at=timezone.now() + datetime.timedelta(seconds=30),
        )
        respx_mock.post(
            TOKEN_URL,
            data={
                "client_id": "client-id",
                "client_secret": "S3cr3t!",
                "grant_type": "refresh_token",
                "refresh_token": "old-refresh-token",
            },
        ).respond(200, json=RDV_SERVICE_PUBLIC_TOKEN_BODY)

        assert OAuthToken.get_fresh(token.user).access_token == "access-token"
        token.refresh_from_db()
        assert token.access_token == "access-token"
        assert token.refresh_token == "refresh-token"
        assert token.expires_at == datetime.datetime(2026, 11, 18, 12, 0, tzinfo=datetime.UTC)

    def test_refused(self, respx_mock):
        token = OAuthTokenFactory(expires_at=timezone.now())
        respx_mock.post(TOKEN_URL).respond(400, json={"error": "invalid_grant"})

        assert OAuthToken.get_fresh(token.user) is None
        assert not OAuthToken.objects.exists()

    def test_rdv_service_public_unavailable(self, respx_mock):
        token = OAuthTokenFactory(refresh_token="refresh-token", expires_at=timezone.now())
        respx_mock.post(TOKEN_URL).respond(500)

        with pytest.raises(RdvServicePublicApiError):
            OAuthToken.get_fresh(token.user)
        # The token is kept, to be refreshed once RDV Service Public is back
        token.refresh_from_db()
        assert token.refresh_token == "refresh-token"


class TestSaveForUser:
    def test_existing_token_keeps_its_agent_id(self):
        token = OAuthTokenFactory(rdv_service_public_agent_id=42)

        token_data = TokenData(access_token="new-access-token", refresh_token="new-refresh-token", expires_in=7200)
        OAuthToken.save_for_user(token.user, token_data, agent_id=43)
        token.refresh_from_db()
        assert token.access_token == "new-access-token"
        assert token.refresh_token == "new-refresh-token"
        assert token.rdv_service_public_agent_id == 42


class TestAppointmentProposalHasTimedOut:
    @pytest.mark.parametrize(
        "state, max_time",
        [
            (AppointmentProposalState.PENDING, datetime.timedelta(seconds=30)),
            (AppointmentProposalState.CHECKING_TOKEN, datetime.timedelta(minutes=1)),
            (AppointmentProposalState.CREATING_PLAN, datetime.timedelta(minutes=1)),
        ],
    )
    @freeze_time("2026-12-23 10:00")
    def test_has_timed_out(self, state, max_time):
        proposal = AppointmentProposal(state=state, enqueued_at=timezone.now() - max_time)
        assert not proposal.has_timed_out

        proposal.enqueued_at -= datetime.timedelta(seconds=1)
        assert proposal.has_timed_out


class TestAppointmentProposalStateErrorConstraint:
    @pytest.mark.parametrize(
        "state, error",
        [
            (AppointmentProposalState.CREATED, AppointmentProposalError.UNAVAILABLE),
            (AppointmentProposalState.FAILED, ""),
        ],
    )
    def test_incoherent_state_and_error(self, state, error):
        with pytest.raises(IntegrityError, match=r".*appointment_proposal_state_error.*"):
            AppointmentProposalFactory(state=state, error=error)


class TestSetUpOrganisation:
    @pytest.fixture
    def company(self):
        return CompanyFactory(
            phone="0102030405",
            address_line_1="1 rue de la Paix",
            post_code="75002",
            city="Paris",
            coords=lat_lon_to_coords(48.8686, 2.3314),
        )

    @staticmethod
    def mock_create_organisation(respx_mock, company, *, phone_number):
        return respx_mock.post(
            ORGANISATIONS_URL,
            json={
                "name": company.display_name,
                "phone_number": phone_number,
                "email": company.email,
                "verticale": "rdv_mairie",
                "external_reference": {"external_id": str(company.uid)},
            },
        ).respond(200, json=RDV_SERVICE_PUBLIC_ORGANISATION_BODY)

    def test_set_up_organisation(self, respx_mock, company):
        mock_get_organisation_ids(respx_mock, [])
        self.mock_create_organisation(respx_mock, company, phone_number="0102030405")
        motif_routes = [
            respx_mock.post(
                MOTIFS_URL,
                json={
                    **motif_attributes,
                    "organisation_id": 812,
                    "external_reference": {"external_id": f"{external_id_prefix}-{company.uid}"},
                },
            ).respond(200, json=RDV_SERVICE_PUBLIC_MOTIF_BODY)
            for external_id_prefix, motif_attributes in DEFAULT_MOTIFS.items()
        ]
        lieu_route = respx_mock.post(
            LIEUX_URL,
            json={
                "name": company.display_name,
                "address": "1 rue de la Paix, 75002 Paris",
                "latitude": 48.8686,
                "longitude": 2.3314,
                "organisation_id": 812,
                "external_reference": {"external_id": str(company.uid)},
            },
        ).respond(200, json=RDV_SERVICE_PUBLIC_LIEU_BODY)

        set_up_organisation(company, RdvServicePublicApiClient("access-token"))
        company.refresh_from_db()
        assert company.rdv_service_public_organisation_id == 812
        assert all(route.called for route in motif_routes)
        assert lieu_route.called

    def test_phone_number_refused(self, respx_mock, company):
        company.phone = "12"
        company.save()
        mock_get_organisation_ids(respx_mock, [])
        self.mock_create_organisation(respx_mock, company, phone_number="12").respond(
            422, json={"errors": {"phone_number": [{"error": "invalid"}]}}
        )
        self.mock_create_organisation(respx_mock, company, phone_number="")
        respx_mock.post(MOTIFS_URL).respond(200, json=RDV_SERVICE_PUBLIC_MOTIF_BODY)
        respx_mock.post(LIEUX_URL).respond(200, json=RDV_SERVICE_PUBLIC_LIEU_BODY)

        set_up_organisation(company, RdvServicePublicApiClient("access-token"))
        company.refresh_from_db()
        assert company.rdv_service_public_organisation_id == 812

    def test_without_coordinates(self, respx_mock, company):
        company.coords = None
        company.save()
        mock_get_organisation_ids(respx_mock, [])
        self.mock_create_organisation(respx_mock, company, phone_number="0102030405")
        respx_mock.post(MOTIFS_URL).respond(200, json=RDV_SERVICE_PUBLIC_MOTIF_BODY)
        lieu_route = respx_mock.post(LIEUX_URL)

        set_up_organisation(company, RdvServicePublicApiClient("access-token"))
        company.refresh_from_db()
        assert company.rdv_service_public_organisation_id == 812
        assert not lieu_route.called

    def test_default_motifs_error(self, respx_mock, caplog, company):
        mock_get_organisation_ids(respx_mock, [])
        self.mock_create_organisation(respx_mock, company, phone_number="0102030405")
        respx_mock.post(MOTIFS_URL).respond(500)

        set_up_organisation(company, RdvServicePublicApiClient("access-token"))
        company.refresh_from_db()
        assert company.rdv_service_public_organisation_id == 812
        assert "Error creating the default motifs and lieu in RDV Service Public" in caplog.messages

    def test_created_by_a_colleague_meanwhile(self, respx_mock, company):
        Company.objects.filter(pk=company.pk).update(rdv_service_public_organisation_id=812)

        set_up_organisation(company, RdvServicePublicApiClient("access-token"))
        assert company.rdv_service_public_organisation_id == 812
        assert not respx_mock.calls


class TestAddEmployerToOrganisation:
    @pytest.fixture
    def company(self):
        return CompanyFactory(rdv_service_public_organisation_id=812)

    @pytest.fixture
    def employer(self, company):
        return EmployerFactory(membership__company=company)

    @staticmethod
    def colleague_token(company, *, is_active=True, **kwargs):
        membership = CompanyMembershipFactory(company=company, is_active=is_active)
        return OAuthTokenFactory(user=membership.user, **kwargs)

    @staticmethod
    def mock_add_agent(respx_mock, access_token, email):
        return respx_mock.post(
            AGENTS_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            json={"email": email, "organisation_ids": [812], "access_level": "admin"},
        )

    def test_add_employer(self, respx_mock, company, employer):
        self.colleague_token(company, access_token="colleague-token")
        add_agent_route = self.mock_add_agent(respx_mock, "colleague-token", employer.email).respond(
            200, json=RDV_SERVICE_PUBLIC_AGENT_BODY
        )

        add_employer_to_organisation(company, employer)
        assert add_agent_route.called

    def test_colleague_not_admin(self, respx_mock, company, employer):
        self.colleague_token(company, access_token="older-token")
        self.colleague_token(company, access_token="recent-token")
        self.mock_add_agent(respx_mock, "recent-token", employer.email).respond(
            403, json={"errors": [{"base": "forbidden"}]}
        )
        older_colleague_route = self.mock_add_agent(respx_mock, "older-token", employer.email).respond(
            200, json=RDV_SERVICE_PUBLIC_AGENT_BODY
        )

        add_employer_to_organisation(company, employer)
        assert older_colleague_route.called

    def test_already_added_meanwhile(self, respx_mock, company, employer):
        self.colleague_token(company, access_token="older-token")
        self.colleague_token(company, access_token="recent-token")
        self.mock_add_agent(respx_mock, "recent-token", employer.email).respond(
            422, json={"error_messages": [f"L’agent {employer.email} fait déjà partie de votre organisation."]}
        )
        older_colleague_route = self.mock_add_agent(respx_mock, "older-token", employer.email)

        with pytest.raises(RdvServicePublicRequestRefusedError):
            add_employer_to_organisation(company, employer)
        assert not older_colleague_route.called

    def test_refresh_colleague_token(self, respx_mock, company, employer):
        token = self.colleague_token(company, expires_at=timezone.now())
        respx_mock.post(TOKEN_URL).respond(200, json=RDV_SERVICE_PUBLIC_TOKEN_BODY)
        # With the new access token of the colleague
        add_agent_route = self.mock_add_agent(respx_mock, "access-token", employer.email).respond(
            200, json=RDV_SERVICE_PUBLIC_AGENT_BODY
        )

        add_employer_to_organisation(company, employer)
        assert add_agent_route.called
        token.refresh_from_db()
        assert token.access_token == "access-token"

    def test_no_usable_token(self, respx_mock, caplog, company, employer):
        revoked_token = self.colleague_token(company, access_token="revoked-token")
        # Never used: this colleague left the company
        self.colleague_token(company, is_active=False)
        self.mock_add_agent(respx_mock, "revoked-token", employer.email).respond(401)

        with pytest.raises(CannotJoinOrganisationError):
            add_employer_to_organisation(company, employer)
        assert not OAuthToken.objects.filter(pk=revoked_token.pk).exists()
        assert f"No member of the company {company.pk} can add an employer to its organisation" in caplog.messages


class TestScheduleRdvPlanCreation:
    @freeze_time("2026-12-23 10:00")
    def test_schedule(self, respx_mock, django_capture_on_commit_callbacks):
        proposal = AppointmentProposalFactory(company__rdv_service_public_organisation_id=812)
        OAuthTokenFactory(user=proposal.created_by)
        mock_get_organisation_ids(respx_mock, [812])
        respx_mock.post(RDV_PLANS_URL).respond(201, json=RDV_SERVICE_PUBLIC_RDV_PLAN_BODY)

        with django_capture_on_commit_callbacks(execute=True):
            schedule_rdv_plan_creation(proposal, job_application_url=JOB_APPLICATION_URL)
            proposal.refresh_from_db()
            assert proposal.enqueued_at == timezone.now()
            assert proposal.state == AppointmentProposalState.PENDING

        proposal.refresh_from_db()
        assert proposal.state == AppointmentProposalState.CREATED


class TestAsyncCreateRdvPlan:
    @pytest.fixture
    def proposal(self, respx_mock):
        mock_get_organisation_ids(respx_mock, [812])
        return AppointmentProposalFactory(
            company__rdv_service_public_organisation_id=812,
            job_seeker__email="jacques.henry@example.com",
            job_seeker__phone="0601020304",
            enqueued_at=timezone.now(),
        )

    @staticmethod
    def run_task(proposal):
        async_create_rdv_plan.call_local(proposal.pk, job_application_url=JOB_APPLICATION_URL)
        proposal.refresh_from_db()

    def test_success(self, respx_mock, proposal):
        OAuthTokenFactory(user=proposal.created_by, access_token="access-token")
        job_seeker = proposal.job_seeker
        respx_mock.post(
            RDV_PLANS_URL,
            headers={"Authorization": "Bearer access-token"},
            json={
                "user": {
                    "external_id": f"{job_seeker.public_id}-{proposal.company.uid}",
                    "first_name": job_seeker.first_name,
                    "last_name": job_seeker.last_name,
                    "email": "jacques.henry@example.com",
                    "phone_number": "0601020304",
                    "address": job_seeker.address_on_one_line,
                },
                "return_url": JOB_APPLICATION_URL,
                "dossier_url": JOB_APPLICATION_URL,
            },
        ).respond(201, json=RDV_SERVICE_PUBLIC_RDV_PLAN_BODY)

        self.run_task(proposal)
        assert proposal.state == AppointmentProposalState.CREATED
        assert proposal.error == ""
        assert proposal.rdv_service_public_plan_url == RDV_SERVICE_PUBLIC_RDV_PLAN_BODY["rdv_plan"]["url"]
        assert proposal.rdv_service_public_user_id == 5678

    @pytest.mark.parametrize(
        "api_response, error, is_logged",
        [
            pytest.param(
                httpx.Response(422, json={"errors": {"phone_number": [{"error": "invalid"}]}}),
                AppointmentProposalError.PHONE_NUMBER_REFUSED,
                False,
                id="phone_number_refused",
            ),
            # The domain of return_url is not declared in the OAuth application
            pytest.param(
                httpx.Response(
                    422, json={"errors": {"return_url": [{"error": "n'est pas un nom de domaine autorisé"}]}}
                ),
                AppointmentProposalError.REQUEST_REFUSED,
                True,
                id="request_refused",
            ),
            pytest.param(httpx.Response(500), AppointmentProposalError.UNAVAILABLE, True, id="unavailable"),
            pytest.param(
                httpx.Response(201, json={"unknown": "format"}),
                AppointmentProposalError.UNEXPECTED,
                True,
                id="unexpected",
            ),
        ],
    )
    def test_rdv_service_public_error(self, respx_mock, caplog, proposal, api_response, error, is_logged):
        OAuthTokenFactory(user=proposal.created_by)
        respx_mock.post(RDV_PLANS_URL).mock(return_value=api_response)

        self.run_task(proposal)
        assert proposal.state == AppointmentProposalState.FAILED
        assert proposal.error == error
        assert any(record.levelname == "ERROR" for record in caplog.records) is is_logged
        assert OAuthToken.objects.filter(user=proposal.created_by).exists()

    def test_no_token(self, respx_mock, proposal):
        self.run_task(proposal)
        assert proposal.state == AppointmentProposalState.FAILED
        assert proposal.error == AppointmentProposalError.TOKEN_REFUSED

    def test_revoked_token(self, respx_mock, proposal):
        OAuthTokenFactory(user=proposal.created_by)
        respx_mock.post(RDV_PLANS_URL).respond(401)

        self.run_task(proposal)
        assert proposal.state == AppointmentProposalState.FAILED
        assert proposal.error == AppointmentProposalError.TOKEN_REFUSED
        assert not OAuthToken.objects.filter(user=proposal.created_by).exists()

    def test_token_refresh_unavailable(self, respx_mock, proposal):
        OAuthTokenFactory(user=proposal.created_by, expires_at=timezone.now())
        respx_mock.post(TOKEN_URL).respond(500)

        self.run_task(proposal)
        assert proposal.state == AppointmentProposalState.FAILED
        assert proposal.error == AppointmentProposalError.UNAVAILABLE
        assert OAuthToken.objects.filter(user=proposal.created_by).exists()

    def test_first_proposal_of_the_company(self, respx_mock):
        proposal = AppointmentProposalFactory(enqueued_at=timezone.now())
        OAuthTokenFactory(user=proposal.created_by)
        # Before, then after the creation of the organisation
        respx_mock.get(ORGANISATIONS_URL).mock(
            side_effect=[
                httpx.Response(200, json={"organisations": []}),
                httpx.Response(200, json={"organisations": [{"id": 812}]}),
            ]
        )
        respx_mock.post(ORGANISATIONS_URL).respond(200, json=RDV_SERVICE_PUBLIC_ORGANISATION_BODY)
        respx_mock.post(MOTIFS_URL).respond(200, json=RDV_SERVICE_PUBLIC_MOTIF_BODY)
        respx_mock.post(LIEUX_URL).respond(200, json=RDV_SERVICE_PUBLIC_LIEU_BODY)
        respx_mock.post(RDV_PLANS_URL).respond(201, json=RDV_SERVICE_PUBLIC_RDV_PLAN_BODY)

        self.run_task(proposal)
        assert proposal.state == AppointmentProposalState.CREATED
        assert proposal.company.rdv_service_public_organisation_id == 812

    def test_organisation_creation_unavailable(self, respx_mock):
        proposal = AppointmentProposalFactory(enqueued_at=timezone.now())
        OAuthTokenFactory(user=proposal.created_by)
        mock_get_organisation_ids(respx_mock, [])
        respx_mock.post(ORGANISATIONS_URL).respond(500)

        self.run_task(proposal)
        assert proposal.state == AppointmentProposalState.FAILED
        assert proposal.error == AppointmentProposalError.UNAVAILABLE
        assert proposal.company.rdv_service_public_organisation_id is None

    def test_employer_already_has_a_space(self, respx_mock):
        proposal = AppointmentProposalFactory(enqueued_at=timezone.now())
        OAuthTokenFactory(user=proposal.created_by)
        mock_get_organisation_ids(respx_mock, [700])

        self.run_task(proposal)
        assert proposal.state == AppointmentProposalState.FAILED
        assert proposal.error == AppointmentProposalError.CANNOT_CREATE_ORGANISATION
        assert proposal.company.rdv_service_public_organisation_id is None

    def test_employer_added_to_the_organisation(self, respx_mock, proposal):
        OAuthTokenFactory(user=proposal.created_by)
        OAuthTokenFactory(user=proposal.company.members.get())
        mock_get_organisation_ids(respx_mock, [])
        add_agent_route = respx_mock.post(AGENTS_URL).respond(200, json=RDV_SERVICE_PUBLIC_AGENT_BODY)
        respx_mock.post(RDV_PLANS_URL).respond(201, json=RDV_SERVICE_PUBLIC_RDV_PLAN_BODY)

        self.run_task(proposal)
        assert proposal.state == AppointmentProposalState.CREATED
        assert add_agent_route.called

    def test_nobody_can_add_the_employer(self, respx_mock, proposal):
        OAuthTokenFactory(user=proposal.created_by)
        mock_get_organisation_ids(respx_mock, [])

        self.run_task(proposal)
        assert proposal.state == AppointmentProposalState.FAILED
        assert proposal.error == AppointmentProposalError.CANNOT_JOIN_ORGANISATION
