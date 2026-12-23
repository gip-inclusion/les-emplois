import datetime

import httpx
import pytest
from django.db import IntegrityError
from django.utils import timezone
from freezegun import freeze_time

from itou.rdv_service_public.enums import AppointmentProposalError, AppointmentProposalState
from itou.rdv_service_public.models import AppointmentProposal, OAuthToken
from itou.rdv_service_public.tasks import async_create_rdv_plan, schedule_rdv_plan_creation
from itou.utils.apis.rdv_service_public import RdvServicePublicApiError, TokenData
from itou.utils.mocks.rdv_service_public import RDV_SERVICE_PUBLIC_RDV_PLAN_BODY, RDV_SERVICE_PUBLIC_TOKEN_BODY
from tests.rdv_service_public.factories import AppointmentProposalFactory, OAuthTokenFactory
from tests.users.factories import EmployerFactory


TOKEN_URL = "https://rdv-service-public.fake/oauth/token"
RDV_PLANS_URL = "https://rdv-service-public.fake/api/v1/rdv_plans"
JOB_APPLICATION_URL = "http://localhost:8000/job-application"


@pytest.fixture(autouse=True)
def rdvsp_settings(settings):
    settings.RDV_SERVICE_PUBLIC_BASE_URL = "https://rdv-service-public.fake"
    settings.RDV_SERVICE_PUBLIC_CLIENT_ID = "client-id"
    settings.RDV_SERVICE_PUBLIC_CLIENT_SECRET = "S3cr3t!"
    return settings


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


class TestScheduleRdvPlanCreation:
    @freeze_time("2026-12-23 10:00")
    def test_schedule(self, respx_mock, django_capture_on_commit_callbacks):
        proposal = AppointmentProposalFactory()
        OAuthTokenFactory(user=proposal.created_by)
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
    def proposal(self):
        return AppointmentProposalFactory(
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
