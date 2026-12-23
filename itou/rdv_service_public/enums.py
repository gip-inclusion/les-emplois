from django.db import models


class AppointmentProposalState(models.TextChoices):
    PENDING = "pending", "Préparation en cours"
    CHECKING_TOKEN = "checking_token", "Préparation en cours"
    CREATING_ORGANISATION = "creating_organisation", "Création de votre espace"
    JOINING_ORGANISATION = "joining_organisation", "Ajout à l'espace de votre structure"
    CREATING_PLAN = "creating_plan", "Ouverture de RDV Service Public"
    CREATED = "created", "Plan créé"
    FAILED = "failed", "Échec"


class AppointmentProposalError(models.TextChoices):
    TOKEN_REFUSED = "token_refused", "Jeton refusé"
    CANNOT_CREATE_ORGANISATION = "cannot_create_organisation", "Création de l'organisation impossible"
    CANNOT_JOIN_ORGANISATION = "cannot_join_organisation", "Ajout à l'organisation impossible"
    PHONE_NUMBER_REFUSED = "phone_number_refused", "Numéro de téléphone refusé"
    REQUEST_REFUSED = "request_refused", "Demande refusée"
    UNAVAILABLE = "unavailable", "RDV Service Public indisponible"
    UNEXPECTED = "unexpected", "Erreur inattendue"
