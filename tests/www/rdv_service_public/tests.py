import datetime

import httpx
import pytest
from django.contrib import messages
from django.urls import reverse
from django.utils import timezone
from pytest_django.asserts import assertContains, assertMessages, assertRedirects

from itou.rdv_service_public.enums import AppointmentProposalError, AppointmentProposalState
from itou.rdv_service_public.models import AppointmentProposal, OAuthToken
from itou.utils.apis import rdv_service_public
from itou.utils.mocks.rdv_service_public import RDV_SERVICE_PUBLIC_RDV_PLAN_BODY, RDV_SERVICE_PUBLIC_TOKEN_BODY
from itou.www.rdv_service_public.views import (
    APPOINTMENT_PROPOSAL_SESSION_KEY,
    OAUTH_SESSION_KEY,
    PROPOSAL_ERROR_MESSAGES,
    REQUEST_FAILED_MESSAGE,
    TECHNICAL_ERROR_MESSAGE,
    UNAVAILABLE_MESSAGE,
)
from tests.job_applications.factories import JobApplicationFactory
from tests.rdv_service_public.factories import AppointmentProposalFactory, OAuthTokenFactory
from tests.users.factories import EmployerFactory


BASE_URL = "https://rdv-service-public.fake"
TOKEN_URL = f"{BASE_URL}/oauth/token"
ME_URL = f"{BASE_URL}/api/v1/agents/me"
ORGANISATIONS_URL = f"{BASE_URL}/api/v1/organisations"
RDV_PLANS_URL = f"{BASE_URL}/api/v1/rdv_plans"
RDV_PLAN_URL = RDV_SERVICE_PUBLIC_RDV_PLAN_BODY["rdv_plan"]["url"]
CALLBACK_URL = "http://testserver/rdv-service-public/oauth/callback"


@pytest.fixture(autouse=True)
def rdvsp_settings(settings):
    settings.RDV_SERVICE_PUBLIC_BASE_URL = BASE_URL
    settings.RDV_SERVICE_PUBLIC_CLIENT_ID = "client-id"
    settings.RDV_SERVICE_PUBLIC_CLIENT_SECRET = "S3cr3t!"
    return settings


@pytest.fixture
def job_application():
    return JobApplicationFactory(
        to_company__allow_rdv_service_public=True,
        to_company__rdv_service_public_organisation_id=812,
        sent_by_authorized_prescriber=True,
        job_seeker__email="jacques.henry@example.com",
        job_seeker__phone="0601020304",
    )


@pytest.fixture
def employer(job_application):
    return job_application.to_company.members.get()


@pytest.fixture
def proposal(job_application, employer):
    return AppointmentProposalFactory(
        company=job_application.to_company, job_seeker=job_application.job_seeker, created_by=employer
    )


def propose_url(job_application):
    return reverse("rdv_service_public:propose_appointment", kwargs={"job_application_id": job_application.pk})


def proposal_url(proposal):
    return reverse("rdv_service_public:appointment_proposal", kwargs={"proposal_id": proposal.pk})


def job_application_path(job_application):
    return reverse("apply:details_for_company", kwargs={"job_application_id": job_application.pk})


def job_application_url(job_application):
    return f"http://localhost:8000{job_application_path(job_application)}"


def mock_create_rdv_plan(respx_mock, job_application, access_token):
    job_seeker = job_application.job_seeker
    return respx_mock.post(
        RDV_PLANS_URL,
        headers={"Authorization": f"Bearer {access_token}"},
        json={
            "user": {
                "external_id": f"{job_seeker.public_id}-{job_application.to_company.uid}",
                "first_name": job_seeker.first_name,
                "last_name": job_seeker.last_name,
                "email": "jacques.henry@example.com",
                "phone_number": "0601020304",
                "address": job_seeker.address_on_one_line,
            },
            "return_url": job_application_url(job_application),
            "dossier_url": job_application_url(job_application),
        },
    ).respond(201, json=RDV_SERVICE_PUBLIC_RDV_PLAN_BODY)


class TestProposeAppointment:
    @pytest.mark.parametrize("location", ["actions_bar", "appointments_tab"])
    def test_propose(
        self, client, respx_mock, django_capture_on_commit_callbacks, job_application, employer, location
    ):
        OAuthTokenFactory(user=employer, access_token="access-token")
        respx_mock.get(ORGANISATIONS_URL).respond(200, json={"organisations": [{"id": 812}]})
        mock_create_rdv_plan(respx_mock, job_application, "access-token")
        client.force_login(employer)

        with django_capture_on_commit_callbacks(execute=True):
            response = client.post(propose_url(job_application), {"location": location})
        proposal = AppointmentProposal.objects.get()
        assertContains(response, f'hx-get="{proposal_url(proposal)}"')
        assertContains(response, f"""hx-vals='{{"location": "{location}"}}'""")
        assertContains(response, "Préparation en cours")
        assert proposal.company == job_application.to_company
        assert proposal.job_seeker == job_application.job_seeker
        assert proposal.created_by == employer
        assert proposal.state == AppointmentProposalState.CREATED

    def test_link_account_first(self, client, respx_mock, job_application, employer):
        client.force_login(employer)

        response = client.post(propose_url(job_application))
        proposal = AppointmentProposal.objects.get()
        assert proposal.enqueued_at is None
        oauth_session = client.session[OAUTH_SESSION_KEY]
        assert oauth_session["proposal_id"] == str(proposal.pk)
        assert oauth_session["job_application_path"] == job_application_path(job_application)
        assert response.headers["HX-Redirect"] == rdv_service_public.RdvServicePublicOAuthClient().get_authorize_url(
            redirect_uri=CALLBACK_URL, state=oauth_session["state"]
        )

    def test_job_seeker_without_email(self, client, respx_mock):
        job_application = JobApplicationFactory(
            to_company__allow_rdv_service_public=True,
            sent_by_authorized_prescriber=True,
            job_seeker__email=None,
        )
        client.force_login(job_application.to_company.members.get())

        response = client.post(propose_url(job_application))
        assert response.headers["HX-Refresh"] == "true"
        assertMessages(
            response,
            [
                messages.Message(
                    messages.ERROR,
                    "Le candidat doit avoir une adresse e-mail pour que vous puissiez lui proposer un rendez-vous.",
                )
            ],
        )
        assert not AppointmentProposal.objects.exists()

    def test_company_not_allowed(self, client, job_application, employer):
        job_application.to_company.allow_rdv_service_public = False
        job_application.to_company.save()
        client.force_login(employer)

        assert client.post(propose_url(job_application)).status_code == 404

    def test_not_a_member_of_the_company(self, client, job_application):
        client.force_login(EmployerFactory())
        assert client.post(propose_url(job_application)).status_code == 404

    @pytest.mark.parametrize("profile", ["prescriber", "job_seeker"])
    def test_not_an_employer(self, client, profile_login, job_application, profile):
        profile_login(profile, job_application)
        assert client.post(propose_url(job_application)).status_code == 403


class TestAppointmentProposal:
    @pytest.fixture
    def proposal(self, proposal):
        proposal.enqueued_at = timezone.now()
        proposal.save()
        return proposal

    @pytest.mark.parametrize("location", ["actions_bar", "appointments_tab"])
    @pytest.mark.parametrize(
        "state, text",
        [
            (AppointmentProposalState.PENDING, "Préparation en cours"),
            (AppointmentProposalState.CHECKING_TOKEN, "Préparation en cours"),
            (AppointmentProposalState.CREATING_PLAN, "Ouverture de RDV Service Public"),
        ],
    )
    def test_in_progress(self, client, proposal, state, text, location):
        proposal.set_state(state)
        client.force_login(proposal.created_by)

        response = client.get(proposal_url(proposal), {"location": location})
        assertContains(response, f'hx-get="{proposal_url(proposal)}"')
        assertContains(response, f"""hx-vals='{{"location": "{location}"}}'""")
        assertContains(response, text)

    def test_created(self, client, proposal):
        proposal.state = AppointmentProposalState.CREATED
        proposal.rdv_service_public_plan_url = RDV_PLAN_URL
        proposal.save()
        client.force_login(proposal.created_by)

        response = client.get(proposal_url(proposal))
        assert response.headers["HX-Redirect"] == RDV_PLAN_URL

    @pytest.mark.parametrize("error", AppointmentProposalError)
    def test_failed(self, client, proposal, error):
        proposal.fail(error)
        client.force_login(proposal.created_by)

        response = client.get(proposal_url(proposal))
        assert response.headers["HX-Refresh"] == "true"
        assertMessages(response, [messages.Message(messages.ERROR, PROPOSAL_ERROR_MESSAGES[error])])

    def test_timed_out(self, client, caplog, proposal):
        proposal.enqueued_at -= datetime.timedelta(minutes=2)
        proposal.save()
        client.force_login(proposal.created_by)

        response = client.get(proposal_url(proposal))
        assert response.headers["HX-Refresh"] == "true"
        assertMessages(response, [messages.Message(messages.ERROR, TECHNICAL_ERROR_MESSAGE)])
        assert f"Appointment proposal {proposal.pk} timed out in state pending" in caplog.messages

    def test_not_enqueued(self, client, proposal):
        proposal.enqueued_at = None
        proposal.save()
        client.force_login(proposal.created_by)

        assert client.get(proposal_url(proposal)).status_code == 404

    def test_proposal_of_a_colleague(self, client, proposal):
        client.force_login(EmployerFactory(membership__company=proposal.company))
        assert client.get(proposal_url(proposal)).status_code == 404

    @pytest.mark.parametrize("profile", ["prescriber", "job_seeker"])
    def test_not_an_employer(self, client, profile_login, job_application, proposal, profile):
        profile_login(profile, job_application)
        assert client.get(proposal_url(proposal)).status_code == 403


class TestOAuthCallback:
    url = reverse("rdv_service_public:oauth_callback")

    def start_oauth(self, client, job_application, proposal):
        session = client.session
        session[OAUTH_SESSION_KEY] = {
            "state": "the-state",
            "proposal_id": str(proposal.pk),
            "job_application_path": job_application_path(job_application),
        }
        session.save()

    def mock_get_token(self, respx_mock):
        respx_mock.post(
            TOKEN_URL,
            data={
                "client_id": "client-id",
                "client_secret": "S3cr3t!",
                "grant_type": "authorization_code",
                "code": "the-code",
                "redirect_uri": CALLBACK_URL,
            },
        ).respond(200, json=RDV_SERVICE_PUBLIC_TOKEN_BODY)

    def mock_get_me(self, respx_mock, email):
        respx_mock.get(ME_URL, headers={"Authorization": "Bearer access-token"}).respond(
            200, json={"agent": {"id": 42, "first_name": "Alice", "last_name": "Martin", "email": email}}
        )

    def test_callback(
        self, client, respx_mock, django_capture_on_commit_callbacks, job_application, employer, proposal
    ):
        client.force_login(employer)
        self.start_oauth(client, job_application, proposal)
        self.mock_get_token(respx_mock)
        # The case of the email doesn't matter
        self.mock_get_me(respx_mock, email=employer.email.upper())
        respx_mock.get(ORGANISATIONS_URL).respond(200, json={"organisations": [{"id": 812}]})
        mock_create_rdv_plan(respx_mock, job_application, "access-token")

        with django_capture_on_commit_callbacks(execute=True):
            response = client.get(self.url, {"code": "the-code", "state": "the-state"})
        assertRedirects(response, job_application_path(job_application), fetch_redirect_response=False)
        token = OAuthToken.objects.get(user=employer)
        assert token.access_token == "access-token"
        assert token.refresh_token == "refresh-token"
        assert token.rdv_service_public_agent_id == 42
        proposal.refresh_from_db()
        assert proposal.state == AppointmentProposalState.CREATED
        assert client.session[APPOINTMENT_PROPOSAL_SESSION_KEY] == str(proposal.pk)
        assert OAUTH_SESSION_KEY not in client.session

    @pytest.mark.parametrize(
        "with_oauth_session",
        [pytest.param(False, id="no_session"), pytest.param(True, id="wrong_state")],
    )
    def test_invalid_oauth_state(self, client, respx_mock, job_application, employer, proposal, with_oauth_session):
        client.force_login(employer)
        if with_oauth_session:
            self.start_oauth(client, job_application, proposal)

        response = client.get(self.url, {"code": "the-code", "state": "another-state"})
        assertRedirects(response, reverse("dashboard:index"), fetch_redirect_response=False)
        assertMessages(response, [messages.Message(messages.ERROR, TECHNICAL_ERROR_MESSAGE)])
        assert OAUTH_SESSION_KEY not in client.session

    def test_proposal_of_a_colleague(self, client, respx_mock, job_application, proposal):
        client.force_login(EmployerFactory(membership__company=proposal.company))
        self.start_oauth(client, job_application, proposal)

        response = client.get(self.url, {"code": "the-code", "state": "the-state"})
        assert response.status_code == 404
        assert not respx_mock.calls.called

    def test_access_denied(self, client, respx_mock, job_application, employer, proposal):
        client.force_login(employer)
        self.start_oauth(client, job_application, proposal)

        response = client.get(self.url, {"error": "access_denied", "state": "the-state"})
        assertRedirects(response, job_application_path(job_application), fetch_redirect_response=False)
        assertMessages(
            response,
            [
                messages.Message(
                    messages.ERROR,
                    "Vous devez autoriser La plateforme de l’inclusion à accéder à RDV Service Public "
                    "pour proposer un rendez-vous.",
                )
            ],
        )
        assert not OAuthToken.objects.exists()

    def test_authorization_error(self, client, respx_mock, job_application, employer, proposal):
        client.force_login(employer)
        self.start_oauth(client, job_application, proposal)

        response = client.get(self.url, {"error": "invalid_scope", "state": "the-state"})
        assertRedirects(response, job_application_path(job_application), fetch_redirect_response=False)
        assertMessages(response, [messages.Message(messages.ERROR, UNAVAILABLE_MESSAGE)])

    def test_missing_code(self, client, respx_mock, job_application, employer, proposal):
        client.force_login(employer)
        self.start_oauth(client, job_application, proposal)

        response = client.get(self.url, {"state": "the-state"})
        assertRedirects(response, job_application_path(job_application), fetch_redirect_response=False)
        assertMessages(response, [messages.Message(messages.ERROR, TECHNICAL_ERROR_MESSAGE)])
        assert not respx_mock.calls.called
        assert not OAuthToken.objects.exists()

    @pytest.mark.parametrize(
        "api_response, message",
        [
            pytest.param(httpx.Response(500), UNAVAILABLE_MESSAGE, id="unavailable"),
            pytest.param(httpx.Response(401, json={"error": "invalid_client"}), REQUEST_FAILED_MESSAGE, id="refused"),
        ],
    )
    def test_rdv_service_public_error(
        self, client, respx_mock, job_application, employer, proposal, api_response, message
    ):
        client.force_login(employer)
        self.start_oauth(client, job_application, proposal)
        respx_mock.post(TOKEN_URL).mock(return_value=api_response)

        response = client.get(self.url, {"code": "the-code", "state": "the-state"})
        assertRedirects(response, job_application_path(job_application), fetch_redirect_response=False)
        assertMessages(response, [messages.Message(messages.ERROR, message)])
        assert not OAuthToken.objects.exists()

    def test_agent_of_a_colleague(self, client, respx_mock, job_application, employer, proposal):
        client.force_login(employer)
        self.start_oauth(client, job_application, proposal)
        self.mock_get_token(respx_mock)
        # A colleague is logged in RDV Service Public in this browser
        self.mock_get_me(respx_mock, email="bob@example.com")

        response = client.get(self.url, {"code": "the-code", "state": "the-state"})
        assertRedirects(response, job_application_path(job_application), fetch_redirect_response=False)
        assertMessages(
            response,
            [
                messages.Message(
                    messages.ERROR,
                    "Vous êtes connecté à RDV Service Public avec le compte bob@example.com. "
                    "Déconnectez-vous de RDV Service Public, puis recommencez.",
                )
            ],
        )
        assert not OAuthToken.objects.exists()
        proposal.refresh_from_db()
        assert proposal.enqueued_at is None
