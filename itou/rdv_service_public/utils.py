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
    "entretien-suivi": {
        "name": "Entretien de suivi",
        "location_type": "public_office",
        "default_duration_in_min": 45,
        "color": "#E4794A",
        "bookable_by": "agents_and_prescripteurs_and_invited_users",
    },
}


class CannotCreateOrganisationError(Exception):
    """The employer already has a space in RDV Service Public."""


def set_up_organisation(company, api_client):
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
