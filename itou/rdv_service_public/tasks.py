import logging
from http import HTTPStatus

from django.db import transaction
from django.utils import timezone
from huey.contrib.djhuey import on_commit_task

from itou.companies.models import Company
from itou.rdv_service_public.enums import AppointmentProposalError, AppointmentProposalState
from itou.rdv_service_public.models import AppointmentProposal, OAuthToken
from itou.utils.apis.rdv_service_public import (
    RdvServicePublicApiClient,
    RdvServicePublicApiError,
    RdvServicePublicInvalidTokenError,
    RdvServicePublicRequestRefusedError,
)


logger = logging.getLogger(__name__)


class CannotCreateOrganisationError(Exception):
    """The employer already has a space in RDV Service Public."""


class CannotJoinOrganisationError(Exception):
    """No member of the company can add the employer to its organisation."""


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
        api_client = RdvServicePublicApiClient(token.access_token)

        if not proposal.company.has_rdv_service_public_organisation:
            proposal.set_state(AppointmentProposalState.CREATING_ORGANISATION)
            _set_up_organisation(proposal.company, api_client)

        if proposal.company.rdv_service_public_organisation_id not in api_client.get_organisation_ids():
            proposal.set_state(AppointmentProposalState.JOINING_ORGANISATION)
            _add_employer_to_organisation(proposal.company, proposal.created_by)

        proposal.set_state(AppointmentProposalState.CREATING_PLAN)
        rdv_plan = _create_rdv_plan(proposal, api_client, job_application_url=job_application_url)
        proposal.succeed(rdv_plan)
    except RdvServicePublicInvalidTokenError:
        # The user revoked the access in RDV Service Public: the next attempt links the account again
        OAuthToken.objects.filter(user=proposal.created_by).delete()
        proposal.fail(AppointmentProposalError.TOKEN_REFUSED)
    except CannotCreateOrganisationError:
        proposal.fail(AppointmentProposalError.CANNOT_CREATE_ORGANISATION)
    except CannotJoinOrganisationError:
        proposal.fail(AppointmentProposalError.CANNOT_JOIN_ORGANISATION)
    except RdvServicePublicRequestRefusedError as exc:
        # The phone number is free text in Les Emplois, RDV Service Public checks it
        if "phone_number" in exc.invalid_fields:
            proposal.fail(AppointmentProposalError.PHONE_NUMBER_REFUSED)
        else:
            logger.exception("RDV Service Public refused a request")
            proposal.fail(AppointmentProposalError.REQUEST_REFUSED)
    except RdvServicePublicApiError:
        logger.exception("Error creating a rdv_plan in RDV Service Public")
        proposal.fail(AppointmentProposalError.UNAVAILABLE)
    except Exception:
        logger.exception("Unexpected error creating a rdv_plan in RDV Service Public")
        proposal.fail(AppointmentProposalError.UNEXPECTED)


def _set_up_organisation(company, api_client):
    """Create the organisation of the company, with default motifs and lieu."""
    # durable=True forbids a surrounding transaction: the organisation must be recorded even if the next steps fail.
    with transaction.atomic(durable=True):
        # Otherwise two employers proposing an appointment at the same time would create two organisations
        Company.unfiltered_objects.select_for_update(no_key=True).get(pk=company.pk)
        company.refresh_from_db()
        if company.has_rdv_service_public_organisation:
            return
        if api_client.get_organisation_ids():
            raise CannotCreateOrganisationError
        organisation = _create_organisation(company, api_client)
        company.rdv_service_public_organisation_id = organisation["id"]
        company.save(update_fields=["rdv_service_public_organisation_id", "updated_at"])
    _create_default_motifs_and_lieu(company, api_client)


def _create_organisation(company, api_client):
    organisation_attributes = {"name": company.display_name, "phone_number": company.phone, "email": company.email}
    try:
        return api_client.create_organisation(
            external_id=str(company.uid), organisation_attributes=organisation_attributes
        )
    except RdvServicePublicRequestRefusedError as exc:
        # The phone number is free text in Les Emplois, RDV Service Public checks it
        if company.phone and "phone_number" in exc.invalid_fields:
            return api_client.create_organisation(
                external_id=str(company.uid), organisation_attributes={**organisation_attributes, "phone_number": ""}
            )
        raise


DEFAULT_MOTIFS = {
    "entretien-embauche": {
        "name": "Entretien d'embauche",
        "location_type": "public_office",
        "default_duration_in_min": 45,
        "color": "#99CC99",
        "bookable_by": "agents_and_prescripteurs_and_invited_users",
    },
    "information-collective": {
        "name": "Information collective",
        "location_type": "public_office",
        "collectif": True,
        "default_duration_in_min": 45,
        "color": "#6A6AF4",
        "bookable_by": "agents_and_prescripteurs_and_invited_users",
    },
    "entretien-suivi": {
        "name": "Entretien de suivi",
        "location_type": "public_office",
        "default_duration_in_min": 45,
        "color": "#E4794A",
        "bookable_by": "agents_and_prescripteurs_and_invited_users",
    },
}


def _create_default_motifs_and_lieu(company, api_client):
    organisation_id = company.rdv_service_public_organisation_id
    try:
        for external_id_prefix, motif_attributes in DEFAULT_MOTIFS.items():
            api_client.create_motif(
                external_id=f"{external_id_prefix}-{company.uid}",
                motif_attributes={**motif_attributes, "organisation_id": organisation_id},
            )
        if company.address_on_one_line and company.coords:
            api_client.create_lieu(
                external_id=str(company.uid),
                lieu_attributes={
                    "organisation_id": organisation_id,
                    "name": company.display_name,
                    "address": company.address_on_one_line,
                    "latitude": company.latitude,
                    "longitude": company.longitude,
                },
            )
    except RdvServicePublicApiError:
        # Not blocking: as admins of the organisation, employers can create them in RDV Service Public
        logger.exception("Error creating the default motifs and lieu in RDV Service Public")


def _add_employer_to_organisation(company, employer):
    """With the token of another active member of the company, if they are an admin of the organisation."""
    tokens = (
        OAuthToken.objects.filter(user__in=company.active_members)
        .exclude(user=employer)
        .select_related("user")
        .order_by("-updated_at")
    )
    for token in tokens:
        try:
            if token.needs_refresh:
                token = OAuthToken.get_fresh(token.user)
                if token is None:
                    continue  # Refresh refused: get_fresh() deleted the token
            RdvServicePublicApiClient(token.access_token).add_agent_to_organisation(
                email=employer.email, organisation_id=company.rdv_service_public_organisation_id
            )
            return
        except RdvServicePublicInvalidTokenError:
            token.delete()
        except RdvServicePublicRequestRefusedError as exc:
            # 403: this colleague isn't an admin of the organisation, or not even a member, so try the next one.
            # Otherwise raise.
            if exc.response_code != HTTPStatus.FORBIDDEN:
                raise
    logger.error("No member of the company %s can add an employer to its organisation", company.pk)
    raise CannotJoinOrganisationError


def _create_rdv_plan(proposal, api_client, *, job_application_url):
    job_seeker = proposal.job_seeker
    return api_client.create_rdv_plan(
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
