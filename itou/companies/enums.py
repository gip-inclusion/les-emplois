from django.db import models


class CompanyKind(models.TextChoices):
    ACI = "ACI", "Atelier chantier d'insertion"
    AI = "AI", "Association intermédiaire"
    # EA/EATT companies support has been dropped on 11/05/2026,
    # but we keep historical data for now
    EA = "EA", "Entreprise adaptée"
    EATT = "EATT", "Entreprise adaptée de travail temporaire"
    EI = "EI", "Entreprise d'insertion"  # Regroupées au sein de la fédération des entreprises d'insertion.
    EITI = "EITI", "Entreprise d'insertion par le travail indépendant"
    ETTI = "ETTI", "Entreprise de travail temporaire d'insertion"
    GEIQ = "GEIQ", "Groupement d'employeurs pour l'insertion et la qualification"
    OPCS = "OPCS", "Organisation porteuse de la clause sociale"

    @classmethod
    def for_job_description_filter(cls):
        """EA/EATT companies support has been dropped on 11/05/2026.

        Jobs descriptions from France Travail API can be EA (marked as
        `entrepriseAdaptee` in their API), but they cannot be EATT
        (the FT API has no way to distinguish between EA and EATT).

        So as of 2026 no job description can be EATT.

        That's why we're removing it from the filter interface.
        """
        return [(k, f"{k} - {v}") for k, v in CompanyKind.choices if k != "EATT"]

    @classmethod
    def siae_choices(cls):
        """Returns a list of CompanyKinds which are SIAEs."""
        return [(k, v) for k, v in cls.choices if k in cls.siae_kinds()]

    @classmethod
    def siae_kinds(cls):
        return [
            cls.AI.value,
            cls.ACI.value,
            cls.EI.value,
            cls.EITI.value,
            cls.ETTI.value,
        ]


class CompanySource(models.TextChoices):
    ASP = "ASP", "Export ASP"
    GEIQ = "GEIQ", "Export GEIQ"
    EA_EATT = "EA_EATT", "Export EA+EATT"
    USER_CREATED = "USER_CREATED", "Utilisateur (Antenne)"
    STAFF_CREATED = "STAFF_CREATED", "Staff Itou"


class JobSourceTag(models.TextChoices):
    FT_EA_OFFER = "FT_EA_OFFER", "Priorité aux bénéficiaires de la RQTH"
    FT_EHE_OFFER = "FT_EHE_OFFER", "Employeur handi-engagé"
    FT_PEC_OFFER = "FT_PEC_OFFER", "Contrat PEC - Parcours Emploi Compétences"


class ContractType(models.TextChoices):
    """
    A list of possible work contract types for Companies.
    Not included as an intern class of JobDescription because of possible reuse cases.
    """

    PERMANENT = "PERMANENT", "CDI"
    PERMANENT_I = "PERMANENT_I", "CDI inclusion"
    FIXED_TERM = "FIXED_TERM", "CDD"
    FIXED_TERM_USAGE = "FIXED_TERM_USAGE", "CDD d'usage"
    FIXED_TERM_I = "FIXED_TERM_I", "CDD insertion"
    FIXED_TERM_I_PHC = "FIXED_TERM_I_PHC", "CDD-I PHC"
    FIXED_TERM_I_CVG = "FIXED_TERM_I_CVG", "CDD-I CVG"
    FIXED_TERM_TREMPLIN = "FIXED_TERM_TREMPLIN", "CDD Tremplin"
    APPRENTICESHIP = "APPRENTICESHIP", "Contrat d'apprentissage"
    PROFESSIONAL_TRAINING = "PROFESSIONAL_TRAINING", "Contrat de professionalisation"
    TEMPORARY = "TEMPORARY", "Contrat de mission intérimaire"
    BUSINESS_CREATION = "BUSINESS_CREATION", "Accompagnement à la création d'entreprise"
    OTHER = "OTHER", "Autre type de contrat"

    @classmethod
    def _choices_from_enums_list(cls, enums):
        # Inspired from django.db.models.eums.ChoicesMeta.choices
        empty = [(None, cls.__empty__)] if hasattr(cls, "__empty__") else []
        return empty + [(enum.value, enum.label) for enum in enums]

    @classmethod
    def choices_for_company(cls, company):
        choices = cls.choices_for_company_kind(company.kind)
        if company.is_aci_convergence:
            choices[-1:-1] = cls._choices_from_enums_list(
                [
                    cls.FIXED_TERM_I_PHC,
                    cls.FIXED_TERM_I_CVG,
                ]
            )
        return choices

    @classmethod
    def choices_for_company_kind(cls, kind):
        choices = []

        match kind:
            case CompanyKind.GEIQ:
                choices = [cls.APPRENTICESHIP, cls.PROFESSIONAL_TRAINING, cls.OTHER]
            case CompanyKind.EA | CompanyKind.EATT:
                choices = [
                    cls.PERMANENT,
                    cls.FIXED_TERM,
                    cls.TEMPORARY,
                    cls.FIXED_TERM_TREMPLIN,
                    cls.APPRENTICESHIP,
                    cls.PROFESSIONAL_TRAINING,
                    cls.OTHER,
                ]
            case CompanyKind.EITI:
                choices = [cls.BUSINESS_CREATION, cls.OTHER]
            case CompanyKind.OPCS:
                choices = [cls.PERMANENT, cls.FIXED_TERM, cls.APPRENTICESHIP, cls.PROFESSIONAL_TRAINING, cls.OTHER]
            case CompanyKind.ACI | CompanyKind.EI | CompanyKind.AI | CompanyKind.ETTI:
                # SIAEs, without EITI.
                choices = [cls.FIXED_TERM_I, cls.FIXED_TERM_USAGE, cls.TEMPORARY, cls.PROFESSIONAL_TRAINING, cls.OTHER]
            case _:
                choices = list(cls)
                # These are only for ACI from SiaeACIConvergencePHC
                choices.remove(cls.FIXED_TERM_I_PHC)
                choices.remove(cls.FIXED_TERM_I_CVG)

        return cls._choices_from_enums_list(choices)


def siae_kind_to_ft_type_siae(siae_kind):
    # Possible values on Pole Emploi's side:
    # « 836 – IAE ITOU ACI »
    # « 837 – IAE ITOU AI »
    # « 838 – IAE ITOU EI »
    # « 839 – IAE ITOU ETT »
    # « 840 – IAE ITOU EIT »
    return {
        CompanyKind.ACI: 836,
        CompanyKind.AI: 837,
        CompanyKind.EA: 838,
        CompanyKind.EATT: 840,
        CompanyKind.EI: 838,
        CompanyKind.EITI: 840,
        CompanyKind.ETTI: 839,
        CompanyKind.GEIQ: 838,
    }.get(siae_kind)


class JobSource(models.TextChoices):
    PE_API = "PE_API", "API France Travail"


# SIRET of the POLE EMPLOI structure as of January 2023
POLE_EMPLOI_SIRET = "13000548100010"

# Not within the CompanyKind TextChoices, it is a special value reserved for special
# siaes that are managed by the software.
COMPANY_KIND_RESERVED = "RESERVED"

# not in Siae.SOURCE_XXX choices deliberately: this value can't be selected in
# the admin and must be set by software.
COMPANY_SOURCE_ADMIN_CREATED = "ADMIN_CREATED"


class JobDescriptionSource(models.TextChoices):
    MANUALLY = "MANUALLY", "Fiche de poste créée manuellement"
    HIRING = "HIRING", "Fiche de poste créée automatiquement à l'embauche"


class ProSupportReportBarrier(models.TextChoices):
    HEALTH = "HEALTH", "Santé"
    MOBILITY = "MOBILITY", "Mobilité"
    FAMILY = "FAMILY", "Situation personnelle ou familiale"
    FINANCIAL = "FINANCIAL", "Situation financière"
    DIGITAL = "DIGITAL", "Situation numérique"
    LEGAL = "LEGAL", "Situation administrative ou juridique"
    LITERACY = "LITERACY", "Situation en français ou en calcul"


class ProSupportReportAutonomy(models.IntegerChoices):
    STEP_BY_STEP = 1, "Il a besoin d’être accompagné à chaque étape (rédaction du CV, identification d’offres…)."
    REGULAR_SUPPORT = 2, "Il a besoin d’un appui régulier pour mener ses démarches à terme."
    OCCASIONAL_SUPPORT = 3, "Il mène la plupart des démarches seul, mais sollicite un accompagnement ponctuel."
    SUPPORT_IF_BLOCKED = 4, "Il est autonome et sollicite l’accompagnement seulement en cas de blocage."
    AUTONOMOUS = 5, "Il est autonome (recherche, candidature, entretien) sans besoin d’accompagnement."


class ProSupportReportSolution(models.TextChoices):
    RENEWAL = "RENEWAL", "Contrat renouvelé dans notre structure"
    LASTING_JOB = "LASTING_JOB", "Emploi durable (CDD de plus de 6 mois, CDI, création d’entreprise)"
    TRANSITIONAL_JOB = "TRANSITIONAL_JOB", "Emploi transitoire (CDD de moins de 6 mois)"
    TRAINING = "TRAINING", "Entrée en formation"
    OTHER = "OTHER", "Autre"


class ProSupportReportOrientation(models.TextChoices):
    SOCIAL = "SOCIAL", "Sociale"
    SOCIO_PROFESSIONAL = "SOCIO_PROFESSIONAL", "Socio-professionnelle"
    PROFESSIONAL = "PROFESSIONAL", "Professionnelle"
    TO_BE_DEFINED = "TO_BE_DEFINED", "À définir avec le prescripteur"


class ProSupportReportRecipientSource(models.TextChoices):
    SUGGESTED = "SUGGESTED", "Proposé par la plateforme"
    CHOSEN = "CHOSEN", "Choisi par la structure à la place de la proposition"
    ADDED = "ADDED", "Indiqué par la structure faute de proposition"


# Exit reasons declared by the SIAE to the ASP, as received in `Contract.details`.
# They are identified by their label, which the data team guarantees stable, and not by their ASP code:
# several labels share a code.
class ContractExitReason(models.TextChoices):
    OTHER_POSITIVE_EXIT = "OTHER_POSITIVE_EXIT", "Autre sortie reconnue comme positive"
    UNEMPLOYED = "UNEMPLOYED", "Au chômage"
    GENERAL_SERVICE = "GENERAL_SERVICE", "Classement au service général"
    PRISON_CONCESSIONAIRE = (
        "PRISON_CONCESSIONAIRE",
        "Classement auprès d'un concessionnaire de l'établissement pénitentiaire",
    )
    LONG_TERM_LEAVE = "LONG_TERM_LEAVE", "Congés de longue durée (maternité, maladie)"
    BUSINESS_CREATION_OUTSIDE_PRISON = (
        "BUSINESS_CREATION_OUTSIDE_PRISON",
        "Création et reprise d'entreprise à son compte hors détention",
    )
    BUSINESS_CREATION = "BUSINESS_CREATION", "Création ou reprise d'entreprise à son compte"
    BUSINESS_CREATION_EXCLUDING_EITI = (
        "BUSINESS_CREATION_EXCLUDING_EITI",
        "Création ou reprise d'entreprise à son compte (hors EITI)",
    )
    ADMINISTRATIVE_OR_COURT_DECISION = (
        "ADMINISTRATIVE_OR_COURT_DECISION",
        "Décision administrative / Décision de justice",
    )
    DOWNGRADING = "DOWNGRADING", "Décision de déclassement du chef d'établissement"
    DEATH = "DEATH", "Décès"
    RESIGNATION = "RESIGNATION", "Démission du bénéficiaire"
    FIXED_TERM_6_MONTHS_OR_MORE = (
        "FIXED_TERM_6_MONTHS_OR_MORE",
        "Embauche en CDD (sans aide publique à l'emploi) d'une durée de 6 mois et plus",
    )
    FIXED_TERM_6_MONTHS_OR_MORE_OUTSIDE_PRISON = (
        "FIXED_TERM_6_MONTHS_OR_MORE_OUTSIDE_PRISON",
        "Embauche en CDD (sans aide publique à l'emploi) d'une durée de 6 mois et plus hors détention",
    )
    FIXED_TERM_UNDER_6_MONTHS_EXCLUDING_IAE = (
        "FIXED_TERM_UNDER_6_MONTHS_EXCLUDING_IAE",
        "Embauche en CDD (sans aide publique à l'emploi) de moins de 6 mois (hors IAE)",
    )
    FIXED_TERM_UNDER_6_MONTHS_OTHER_EMPLOYER = (
        "FIXED_TERM_UNDER_6_MONTHS_OTHER_EMPLOYER",
        "Embauche en CDD (sans aide publique à l'emploi) de moins de 6 mois par un autre employeur",
    )
    FIXED_TERM_UNDER_6_MONTHS_OTHER_EMPLOYER_OUTSIDE_PRISON = (
        "FIXED_TERM_UNDER_6_MONTHS_OTHER_EMPLOYER_OUTSIDE_PRISON",
        (
            "Embauche en CDD (sans aide publique à l'emploi) de moins de 6 mois par un autre employeur "
            "hors détention ou contrat de travail temporaire"
        ),
    )
    SUBSIDIZED_PERMANENT = "SUBSIDIZED_PERMANENT", "Embauche en CDI aidé"
    SUBSIDIZED_PERMANENT_OTHER_EMPLOYER = (
        "SUBSIDIZED_PERMANENT_OTHER_EMPLOYER",
        "Embauche en CDI aidé par un autre employeur",
    )
    PERMANENT_IN_COMPANY = "PERMANENT_IN_COMPANY", "Embauche en CDI dans la structure ou filiale"
    PERMANENT_I = "PERMANENT_I", "Embauche en CDI Inclusion"
    UNSUBSIDIZED_PERMANENT = "UNSUBSIDIZED_PERMANENT", "Embauche en CDI non aidé"
    UNSUBSIDIZED_PERMANENT_OTHER_EMPLOYER = (
        "UNSUBSIDIZED_PERMANENT_OTHER_EMPLOYER",
        "Embauche en CDI non aidé par un autre employeur",
    )
    UNSUBSIDIZED_PERMANENT_OTHER_EMPLOYER_OUTSIDE_PRISON = (
        "UNSUBSIDIZED_PERMANENT_OTHER_EMPLOYER_OUTSIDE_PRISON",
        "Embauche en CDI non aidé par un autre employeur hors détention",
    )
    SUBSIDIZED_FIXED_TERM_EXCLUDING_IAE = (
        "SUBSIDIZED_FIXED_TERM_EXCLUDING_IAE",
        "Embauche en contrat aidé pour une durée déterminée (hors IAE)",
    )
    SUBSIDIZED_FIXED_TERM_OTHER_EMPLOYER_EXCLUDING_IAE = (
        "SUBSIDIZED_FIXED_TERM_OTHER_EMPLOYER_EXCLUDING_IAE",
        "Embauche en contrat aidé pour une durée déterminée par un autre employeur (hors IAE)",
    )
    BRIDGE_CONTRACT = "BRIDGE_CONTRACT", "Embauche en contrat passerelle"
    FIXED_TERM_OTHER_IAE_COMPANY = (
        "FIXED_TERM_OTHER_IAE_COMPANY",
        "Embauche pour une durée déterminée dans une autre structure IAE",
    )
    QUALIFYING_TRAINING = (
        "QUALIFYING_TRAINING",
        "Entrée en formation qualifiante ou poursuite de formation qualifiante",
    )
    QUALIFYING_TRAINING_IN_PRISON = (
        "QUALIFYING_TRAINING_IN_PRISON",
        "Entrée en formation qualifiante ou poursuite de formation qualifiante en détention",
    )
    QUALIFYING_TRAINING_OUTSIDE_PRISON = (
        "QUALIFYING_TRAINING_OUTSIDE_PRISON",
        "Entrée en formation qualifiante ou poursuite de formation qualifiante hors détention",
    )
    INACTIVE = "INACTIVE", "Inactif"
    CIVIL_SERVICE = "CIVIL_SERVICE", "Intégration dans la fonction publique"
    RELEASE = "RELEASE", "Libération"
    FIXED_TERM_OTHER_IAE_COMPANY_OUTSIDE_PRISON = (
        "FIXED_TERM_OTHER_IAE_COMPANY_OUTSIDE_PRISON",
        "Pour une durée déterminée dans une autre structure IAE hors détention",
    )
    EITI_ABOVE_POVERTY_LINE = (
        "EITI_ABOVE_POVERTY_LINE",
        "Poursuite au sein de l'EITI sans aide au poste avec un CA supérieur au seuil de pauvreté",
    )
    EITI_ABOVE_70_PERCENT_OF_MEDIAN_SALARY = (
        "EITI_ABOVE_70_PERCENT_OF_MEDIAN_SALARY",
        "Poursuite au sein de l'EITI sans aide au poste avec un CA supérieur à 70% du salaire médian mensuel",
    )
    RETIREMENT = "RETIREMENT", "Prise des droits à la retraite"
    DISMISSAL_FOR_SERIOUS_MISCONDUCT = (
        "DISMISSAL_FOR_SERIOUS_MISCONDUCT",
        "Rupture employeur pour faute grave du salarié",
    )
    TRIAL_PERIOD_TERMINATION_BY_EMPLOYER = (
        "TRIAL_PERIOD_TERMINATION_BY_EMPLOYER",
        "Rupture pendant la période d'essai à l'initiative de l'employeur",
    )
    TRIAL_PERIOD_TERMINATION_BY_EMPLOYEE = (
        "TRIAL_PERIOD_TERMINATION_BY_EMPLOYEE",
        "Rupture pendant la période d'essai à l'initiative du salarié",
    )
    NO_NEWS = "NO_NEWS", "Sans nouvelle"
    AUTOMATIC_EXIT = "AUTOMATIC_EXIT", "Sortie automatique"
    FIXED_TERM_I_CVG = "FIXED_TERM_I_CVG", "Sortie en CDDI CVG"
    FIXED_TERM_I = "FIXED_TERM_I", "Sortie en CDDI Classique"
    EMPLOYER_TRANSFER = "EMPLOYER_TRANSFER", "Transfert d'employeur"
