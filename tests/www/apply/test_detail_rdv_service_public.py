import pytest
from django.urls import reverse
from pytest_django.asserts import assertContains, assertNotContains

from itou.job_applications.enums import JobApplicationState
from itou.rdv_service_public.enums import AppointmentProposalError, AppointmentProposalState
from itou.www.rdv_service_public.views import APPOINTMENT_PROPOSAL_SESSION_KEY
from tests.job_applications.factories import JobApplicationFactory
from tests.rdv_service_public.factories import AppointmentProposalFactory


APPOINTMENTS_TAB_ID = ' id="appointments-tab"'
RDV_SERVICE_PUBLIC_TAB_MATOMO_OPTION = ' data-matomo-option="appointments-rdv-service-public"'
RDV_INSERTION_TAB_MATOMO_OPTION = ' data-matomo-option="appointments"'
RDV_INSERTION_INVITATIONS_ID = ' id="rdvi-invitation-requests"'
ORGANISATION_MODAL_ID = ' id="rdv_service_public_organisation_modal"'
NO_EMAIL_TOOLTIP_TITLE = (
    ' data-bs-title="Vous ne pouvez pas proposer de rendez-vous : le candidat n’a pas d’adresse e-mail."'
)


class TestProposeAppointmentButton:
    @staticmethod
    def details_url(job_application):
        return reverse("apply:details_for_company", kwargs={"job_application_id": job_application.pk})

    @staticmethod
    def propose_button(job_application):
        url = reverse("rdv_service_public:propose_appointment", kwargs={"job_application_id": job_application.pk})
        return f' hx-post="{url}"'

    @staticmethod
    def waiting_button(proposal):
        url = reverse("rdv_service_public:appointment_proposal", kwargs={"proposal_id": proposal.pk})
        return f' hx-get="{url}"'

    @staticmethod
    def save_proposal_in_session(client, proposal):
        session = client.session
        session[APPOINTMENT_PROPOSAL_SESSION_KEY] = str(proposal.pk)
        session.save()

    @pytest.mark.parametrize("state", [JobApplicationState.NEW, JobApplicationState.ACCEPTED])
    def test_buttons(self, client, state):
        job_application = JobApplicationFactory(
            to_company__allow_rdv_service_public=True,
            to_company__rdv_service_public_organisation_id=812,
            sent_by_authorized_prescriber=True,
            state=state,
        )
        client.force_login(job_application.to_company.members.get())

        response = client.get(self.details_url(job_application))
        assertContains(response, APPOINTMENTS_TAB_ID)
        assertContains(response, RDV_SERVICE_PUBLIC_TAB_MATOMO_OPTION)
        assertNotContains(response, RDV_INSERTION_TAB_MATOMO_OPTION)
        # In the actions bar and in the appointments tab
        assertContains(response, self.propose_button(job_application), count=2)
        assertContains(
            response, "Cette candidature vous intéresse ? Proposez un entretien ou une réunion d’information."
        )
        assertNotContains(response, RDV_INSERTION_INVITATIONS_ID)
        assertNotContains(response, ORGANISATION_MODAL_ID)

    def test_first_proposal_of_the_company(self, client):
        job_application = JobApplicationFactory(
            to_company__allow_rdv_service_public=True,
            sent_by_authorized_prescriber=True,
        )
        client.force_login(job_application.to_company.members.get())

        response = client.get(self.details_url(job_application))
        # Both buttons open the modal, which proposes the appointment
        assertContains(response, ' data-bs-target="#rdv_service_public_organisation_modal"', count=2)
        assertContains(response, ORGANISATION_MODAL_ID)
        assertContains(response, self.propose_button(job_application), count=1)

    @pytest.mark.parametrize("state", [JobApplicationState.NEW, JobApplicationState.ACCEPTED])
    def test_waiting_button_after_login(self, client, state):
        job_application = JobApplicationFactory(
            to_company__allow_rdv_service_public=True,
            to_company__rdv_service_public_organisation_id=812,
            sent_by_authorized_prescriber=True,
            state=state,
        )
        employer = job_application.to_company.members.get()
        proposal = AppointmentProposalFactory(
            company=job_application.to_company, job_seeker=job_application.job_seeker, created_by=employer
        )
        client.force_login(employer)
        self.save_proposal_in_session(client, proposal)

        # The button of the appointments tab doesn't change
        response = client.get(self.details_url(job_application))
        assertContains(response, self.waiting_button(proposal), count=1)
        assertContains(response, self.propose_button(job_application), count=1)

        response = client.get(self.details_url(job_application))
        assertNotContains(response, self.waiting_button(proposal))
        assertContains(response, self.propose_button(job_application), count=2)

    @pytest.mark.parametrize(
        "proposal_kwargs, trigger",
        [
            ({"state": AppointmentProposalState.CREATING_PLAN}, "load delay:1s"),
            # Finished before the page loaded: the view of the proposal redirects to RDV Service Public
            # or shows the error
            ({"state": AppointmentProposalState.CREATED}, "load"),
            ({"state": AppointmentProposalState.FAILED, "error": AppointmentProposalError.UNAVAILABLE}, "load"),
        ],
    )
    def test_waiting_button_trigger(self, client, proposal_kwargs, trigger):
        job_application = JobApplicationFactory(
            to_company__allow_rdv_service_public=True,
            sent_by_authorized_prescriber=True,
        )
        employer = job_application.to_company.members.get()
        proposal = AppointmentProposalFactory(
            company=job_application.to_company,
            job_seeker=job_application.job_seeker,
            created_by=employer,
            **proposal_kwargs,
        )
        client.force_login(employer)
        self.save_proposal_in_session(client, proposal)

        response = client.get(self.details_url(job_application))
        assertContains(response, f'hx-trigger="{trigger}"', count=1)

    def test_proposal_for_another_job_seeker(self, client):
        job_application = JobApplicationFactory(
            to_company__allow_rdv_service_public=True,
            to_company__rdv_service_public_organisation_id=812,
            sent_by_authorized_prescriber=True,
        )
        employer = job_application.to_company.members.get()
        proposal = AppointmentProposalFactory(company=job_application.to_company, created_by=employer)
        client.force_login(employer)
        self.save_proposal_in_session(client, proposal)

        response = client.get(self.details_url(job_application))
        assertNotContains(response, self.waiting_button(proposal))
        assertContains(response, self.propose_button(job_application), count=2)

    def test_job_seeker_without_email(self, client):
        job_application = JobApplicationFactory(
            to_company__allow_rdv_service_public=True,
            sent_by_authorized_prescriber=True,
            job_seeker__email=None,
        )
        client.force_login(job_application.to_company.members.get())

        response = client.get(self.details_url(job_application))
        assertNotContains(response, self.propose_button(job_application))
        assertContains(response, NO_EMAIL_TOOLTIP_TITLE, count=2)

    def test_company_not_allowed(self, client):
        job_application = JobApplicationFactory(sent_by_authorized_prescriber=True)
        client.force_login(job_application.to_company.members.get())

        response = client.get(self.details_url(job_application))
        assertNotContains(response, APPOINTMENTS_TAB_ID)
        assertNotContains(response, self.propose_button(job_application))

    def test_rdv_insertion_experiment(self, client):
        job_application = JobApplicationFactory(
            to_company__rdv_solidarites_id=1234,
            sent_by_authorized_prescriber=True,
        )
        client.force_login(job_application.to_company.members.get())

        response = client.get(self.details_url(job_application))
        assertContains(response, RDV_INSERTION_INVITATIONS_ID)
        assertContains(response, RDV_INSERTION_TAB_MATOMO_OPTION)
        assertNotContains(response, RDV_SERVICE_PUBLIC_TAB_MATOMO_OPTION)
        assertNotContains(response, self.propose_button(job_application))
