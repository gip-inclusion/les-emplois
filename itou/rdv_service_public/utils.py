import logging

from django.db import transaction

from itou.companies.models import Company
from itou.utils.apis.rdv_service_public import RdvServicePublicApiError, RdvServicePublicRequestRefusedError


logger = logging.getLogger(__name__)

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
    "entretien-accompagnement": {
        "name": "Entretien d'accompagnement",
        "location_type": "public_office",
        "default_duration_in_min": 45,
        "color": "#E4794A",
        "bookable_by": "agents_and_prescripteurs_and_invited_users",
    },
}


class CannotCreateOrganisationError(Exception):
    """The employer already has a space in RDV Service Public."""


class CannotJoinOrganisationError(Exception):
    """The organisation of the company exists, but the employer isn't a member of it."""


def ensure_organisation_is_set_up(company, api_client):
    """Check that the organisation of the company is set up with the employer as a member, or create it."""
    with transaction.atomic():
        # Otherwise two employers proposing an appointment at the same time would create two organisations
        company = Company.unfiltered_objects.select_for_update().get(pk=company.pk)
        agent_organisation_ids = api_client.get_organisation_ids()
        if company.rdv_service_public_organisation_id:
            if company.rdv_service_public_organisation_id not in agent_organisation_ids:
                raise CannotJoinOrganisationError
            return
        if agent_organisation_ids:
            raise CannotCreateOrganisationError
        organisation_id = _create_organisation(company, api_client)
        company.rdv_service_public_organisation_id = organisation_id
        company.save(update_fields=["rdv_service_public_organisation_id", "updated_at"])
    _create_default_motifs_and_lieu(company, organisation_id, api_client)


def _create_organisation(company, api_client):
    kwargs = {"name": company.display_name, "email": company.email, "external_id": str(company.uid)}
    try:
        return api_client.create_organisation(phone_number=company.phone, **kwargs)
    except RdvServicePublicRequestRefusedError as exc:
        # The phone number is free text in Les Emplois, RDV Service Public checks it
        if company.phone and "phone_number" in exc.invalid_fields:
            return api_client.create_organisation(phone_number="", **kwargs)
        raise


def _create_default_motifs_and_lieu(company, organisation_id, api_client):
    try:
        for external_id_prefix, motif in DEFAULT_MOTIFS.items():
            api_client.create_motif(
                organisation_id=organisation_id,
                external_id=f"{external_id_prefix}-{company.uid}",
                motif=motif,
            )
        if company.address_on_one_line and company.coords:
            api_client.create_lieu(
                organisation_id=organisation_id,
                external_id=str(company.uid),
                lieu={
                    "name": company.display_name,
                    "address": company.address_on_one_line,
                    "latitude": company.latitude,
                    "longitude": company.longitude,
                },
            )
    except RdvServicePublicApiError:
        # Not blocking: as admins of the organisation, employers can create them in RDV Service Public
        logger.exception("Error creating the default motifs and lieu in RDV Service Public")
