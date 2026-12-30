import enum

from django.db import models


class Source(models.TextChoices):
    ACTION_LOGEMENT = "action-logement", "Action Logement"
    AGEFIPH = "agefiph", "AGEFIPH"
    CARIF_OREF = "carif-oref", "Réseau des CARIF OREF"
    CD35 = "cd35", "Annuaire social d’Ille-et-Vilaine"
    DORA = "dora", "DORA"
    EMPLOIS_DE_LINCLUSION = "emplois-de-linclusion", "Emplois de l’inclusion"
    FINESS = "finess", "FINESS"
    FRANCE_TRAVAIL = "france-travail", "Offre nationale de services de France Travail"
    FREDO = "fredo", "Fredo"
    MA_BOUSSOLE_AIDANTS = "ma-boussole-aidants", "Ma Boussole Aidants"
    MEDIATION_NUMERIQUE = "mediation-numerique", "Cartographie Nationale des lieux de médiation numérique"
    MES_AIDES = "mes-aides", "Mes Aides France Travail"
    MISSION_LOCALE = "mission-locale", "Mission Locale"
    MONENFANT = "monenfant", "Monenfant.fr"
    RESEAU_ALPHA = "reseau-alpha", "Réseau Alpha"
    SOLIGUIDE = "soliguide", "Soliguide"


class GenericReferenceItemSource(models.TextChoices):
    DATA_INCLUSION = "DATA_INCLUSION", "data·inclusion"
    DORA = "DORA", "DORA"


class GenericReferenceItemKind(models.TextChoices):
    FEE = "FEE", "Frais"
    MOBILIZATION = "MOBILIZATION", "Mode de mobilisation"
    MOBILIZATION_PUBLIC = "MOBILIZATION_PUBLIC", "Personne mobilisatrices"
    NETWORK = "NETWORK", "Réseau porteur"
    PUBLIC = "PUBLIC", "Public"
    RECEPTION = "RECEPTION", "Mode d'accueil"
    SERVICE_KIND = "SERVICE_KIND", "Type de service"
    SOURCE = "SOURCE", "Source"
    THEMATIC = "THEMATIC", "Thématique"


class MobilizationEventKind(models.TextChoices):
    SERVICE_ORIENTATION = "service_orientation", "Orientation vers un service"
    SERVICE_EXT_LINK = "service_ext_link", "Orientation via un lien externe ou clic sur un lien de démarche à réaliser"
    SERVICE_CONTACT = "service_contact", "Affichage des informations de contact du service"
    STRUCTURE_CONTACT = "structure_contact", "Affichage des informations de contact de la structure"


class ServiceViewOrigin(models.TextChoices):
    SEARCH = "search", "Recherche de services"
    INTERNAL = "internal", "Autre page des emplois"
    EXTERNAL = "external", "Site externe"
    DIRECT = "direct", "Accès direct"


class BeneficiaryContactPreference(models.TextChoices):
    PHONE = "TELEPHONE", "téléphone"
    EMAIL = "EMAIL", "e-mail"
    REFERENT = "REFERENT", "via le conseiller référent"
    OTHER = "AUTRE", "autre"


class OrientationStatus(models.TextChoices):
    PENDING = "OUVERTE", "En cours de traitement"
    ACCEPTED = "VALIDÉE", "Validée"
    EXPIRED = "EXPIRÉE", "Expirée"
    REFUSED = "REFUSÉE", "Déclinée"


class OrientationTransition(enum.StrEnum):
    ACCEPT = "accept"
    REFUSE = "refuse"
    EXPIRE = "expire"


class OrientationRefusalReason(models.TextChoices):
    NOT_REACHABLE = "not_reachable", "Usager non joignable"
    DID_NOT_COME_TO_INTERVIEW = "did_not_come_to_interview", "Usager ne s’étant pas présenté à l’entretien"
    HIRED_ELSEWHERE = "hired_elsewhere", "Usager indisponible : en emploi"
    TRAINING = "training", "Usager indisponible : en formation"
    NOT_ELIGIBLE = "not_eligible", "Usager non éligible (ne répond pas aux pré-requis)"
    NOT_MOBILE = "not_mobile", "Usager non mobile"
    NOT_INTERESTED = "not_interested", "Usager non intéressé"
    INCOMPATIBLE = "incompatible", "Un ou plusieurs freins périphériques empêchent l’usager de poursuivre"
    SESSION_FULL = "session_full", "Session complète"
    DUPLICATE = "duplicate", "Orientation en doublon"
    OTHER = "other", "Autre (détails dans le message ci-dessous)"
