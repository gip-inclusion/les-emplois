from django.db import models


class AppointmentProposalState(models.TextChoices):
    PENDING = "pending", "En attente de traitement"
    CHECKING_TOKEN = "checking_token", "Connexion à RDV Service Public"
    CREATING_PLAN = "creating_plan", "Préparation du RDV sur RDV Service Public"
    CREATED = "created", "Plan créé"
    FAILED = "failed", "Échec"


class AppointmentProposalError(models.TextChoices):
    TOKEN_REFUSED = "token_refused", "Jeton refusé"
    PHONE_NUMBER_REFUSED = "phone_number_refused", "Numéro de téléphone refusé"
    REQUEST_REFUSED = "request_refused", "Demande refusée"
    UNAVAILABLE = "unavailable", "RDV Service Public indisponible"
    UNEXPECTED = "unexpected", "Erreur inattendue"
