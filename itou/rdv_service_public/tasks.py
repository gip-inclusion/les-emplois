import logging

from django.utils import timezone
from huey.contrib.djhuey import on_commit_task

from itou.rdv_service_public.enums import AppointmentProposalError, AppointmentProposalState
from itou.rdv_service_public.models import AppointmentProposal, OAuthToken
from itou.utils.apis.rdv_service_public import (
    RdvServicePublicApiClient,
    RdvServicePublicApiError,
    RdvServicePublicInvalidTokenError,
    RdvServicePublicRequestRefusedError,
)


logger = logging.getLogger(__name__)


def schedule_rdv_plan_creation(proposal, *, job_application_url):
    proposal.enqueued_at = timezone.now()
    proposal.save(update_fields=["enqueued_at"])
    async_create_rdv_plan(proposal.pk, job_application_url=job_application_url)


@on_commit_task(expires=AppointmentProposal.MAX_TIME_TO_START)
def async_create_rdv_plan(proposal_pk, *, job_application_url):
    proposal = AppointmentProposal.objects.select_related("company", "job_seeker", "created_by").get(pk=proposal_pk)
    time_in_queue = timezone.now() - proposal.enqueued_at
    logger.info("Appointment proposal %s spent %.1f seconds in the queue", proposal.pk, time_in_queue.total_seconds())

    try:
        proposal.set_state(AppointmentProposalState.CHECKING_TOKEN)
        token = OAuthToken.get_fresh(proposal.created_by)
        if token is None:
            raise RdvServicePublicInvalidTokenError("The user has no valid token")

        proposal.set_state(AppointmentProposalState.CREATING_PLAN)
        rdv_plan = _create_rdv_plan(proposal, token, job_application_url=job_application_url)
        proposal.succeed(rdv_plan)
    except RdvServicePublicInvalidTokenError:
        # The user revoked the access in RDV Service Public: the next attempt links the account again
        OAuthToken.objects.filter(user=proposal.created_by).delete()
        proposal.fail(AppointmentProposalError.TOKEN_REFUSED)
    except RdvServicePublicRequestRefusedError as exc:
        # The phone number is free text in Les Emplois, RDV Service Public checks it
        if "phone_number" in exc.invalid_fields:
            proposal.fail(AppointmentProposalError.PHONE_NUMBER_REFUSED)
        else:
            logger.exception("RDV Service Public refused to create a rdv_plan")
            proposal.fail(AppointmentProposalError.REQUEST_REFUSED)
    except RdvServicePublicApiError:
        logger.exception("Error creating a rdv_plan in RDV Service Public")
        proposal.fail(AppointmentProposalError.UNAVAILABLE)
    except Exception:
        logger.exception("Unexpected error creating a rdv_plan in RDV Service Public")
        proposal.fail(AppointmentProposalError.UNEXPECTED)


def _create_rdv_plan(proposal, token, *, job_application_url):
    job_seeker = proposal.job_seeker
    return RdvServicePublicApiClient(token.access_token).create_rdv_plan(
        user={
            # A single RDV Service Public user per job seeker and company
            "external_id": f"{job_seeker.public_id}-{proposal.company.uid}",
            "first_name": job_seeker.first_name,
            "last_name": job_seeker.last_name,
            "email": job_seeker.email,
            "phone_number": job_seeker.phone,
            "address": job_seeker.address_on_one_line,
        },
        return_url=job_application_url,
        dossier_url=job_application_url,
    )
