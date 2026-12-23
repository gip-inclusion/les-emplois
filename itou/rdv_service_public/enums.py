from django.db import models


class AppointmentProposalState(models.TextChoices):
    # The labels of the first states are displayed in the button while the employer waits
    PENDING = "pending", "Préparation en cours"
    CHECKING_TOKEN = "checking_token", "Préparation en cours"
    CREATING_PLAN = "creating_plan", "Ouverture de RDV Service Public"
    CREATED = "created", "Plan créé"
    FAILED = "failed", "Échec"


class AppointmentProposalError(models.TextChoices):
    TOKEN_REFUSED = "token_refused", "Jeton refusé"
    PHONE_NUMBER_REFUSED = "phone_number_refused", "Numéro de téléphone refusé"
    REQUEST_REFUSED = "request_refused", "Demande refusée"
    UNAVAILABLE = "unavailable", "RDV Service Public indisponible"
    UNEXPECTED = "unexpected", "Erreur inattendue"
