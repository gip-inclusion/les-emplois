import logging

from django.conf import settings
from django.db.models import Exists, OuterRef, Prefetch, Q
from django_filters.filters import CharFilter, ChoiceFilter, NumberFilter, OrderingFilter
from django_filters.rest_framework import DjangoFilterBackend, FilterSet
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema
from rest_framework import viewsets
from rest_framework.authentication import TokenAuthentication
from rest_framework.exceptions import NotFound, ValidationError

from itou.api.auth import DepartmentTokenAuthentication
from itou.api.siae_api.serializers import SiaeSerializer
from itou.cities.models import City
from itou.common_apps.address.departments import DEPARTMENTS
from itou.companies.models import Company, JobDescription
from itou.utils.auth import LoginNotRequiredMixin
from itou.utils.readonly import ReadonlyViewMixin


logger = logging.getLogger("api_drf")
CODE_INSEE_PARAM_NAME = "code_insee"
DISTANCE_FROM_CODE_INSEE_PARAM_NAME = "distance_max_km"
MAX_DISTANCE_RADIUS_KM = 100

tag_description = """\
# Structures de l’insertion par l’activité économique et leurs offres

Cette API retourne la liste des structures de l’insertion par l’activité économique (SIAE)
et de leurs offres d’emploi ouvertes, pour une zone géographique donnée.

# Permissions

Cette API est publique et en lecture seule : aucun jeton d’autorisation (`token`) n’est nécessaire."""

SIAE_ORDERING_FILTER_MAPPING = {
    "block_job_applications": "bloque_candidatures",
    "kind": "type",
    "department": "departement",
    "post_code": "code_postal",
    "city": "ville",
    "siret": "siret",
    "name": "raison_sociale",
}


def noop(queryset, name, value):
    return queryset


class CompanyFilterSet(FilterSet):
    # Mapping of the model property names -> query parameter names used to order the results:
    # - keys: the name of the property in the model in order to order the results
    # - values: the name of the ordering criterion in the query parameter
    # If you want to query https://some_api?o=cree_le, it will perform queryset.order_by("created_at")
    o = OrderingFilter(
        fields=SIAE_ORDERING_FILTER_MAPPING,
        help_text="Critère de tri",
    )

    code_insee = CharFilter(
        method=noop,  # Noop filter since filtering happens in filter_queryset method
        help_text=(
            "Recherche autour d’une commune : code INSEE de la commune. "
            "Compare à l’adresse de la structure, pas le lieu des offres. Nécessite `distance_max_km`. "
        ),
    )
    distance_max_km = NumberFilter(
        method=noop,  # Noop filter since filtering happens in filter_queryset method
        min_value=0,
        max_value=MAX_DISTANCE_RADIUS_KM,
        help_text=(
            "Recherche autour d’une commune : rayon en kilomètres autour du centre de la commune, "
            f"supérieur à 0 et de {MAX_DISTANCE_RADIUS_KM} kilomètres au maximum. Nécessite `code_insee`."
        ),
    )

    departement = ChoiceFilter(
        field_name="department",
        choices=list(DEPARTMENTS.items()),
        help_text="Recherche par département de la structure : compare à l’adresse de la structure.",
    )

    postes_dans_le_departement = ChoiceFilter(
        choices=list(DEPARTMENTS.items()),
        help_text=(
            "Recherche par département des offres : renvoie les structures qui ont au moins une offre ouverte "
            "dans ce département (une offre sans lieu compte dans le département de la structure)."
        ),
        method="having_job_in_department",
    )

    def having_job_in_department(self, queryset, name, value):
        # Either a Job in one of the department cities
        # or a Job without city when the company department matches
        return queryset.filter(
            Exists(JobDescription.objects.filter(company=OuterRef("pk"), location__department=value))
            | (
                Q(department=value)
                & Exists(JobDescription.objects.filter(company=OuterRef("pk"), location__isnull=True))
            )
        )

    def filter_queryset(self, queryset):
        filtered_queryset = super().filter_queryset(queryset)
        code_insee = self.form.cleaned_data.get("code_insee")
        distance = self.form.cleaned_data.get("distance_max_km")
        department = self.form.cleaned_data.get("departement")
        jobs_in_department = self.form.cleaned_data.get("postes_dans_le_departement")

        if distance and code_insee:
            try:
                city = City.objects.get(code_insee=code_insee)
                return filtered_queryset.within_city(city, distance)
            except City.DoesNotExist:
                # Ensure the error comes from a missing city, which may not be that clear
                # with get_object_or_404
                raise NotFound(f"Pas de ville avec pour code_insee {code_insee}")
        elif not (department or jobs_in_department):
            raise ValidationError(
                f"Les paramètres `{CODE_INSEE_PARAM_NAME}` et `{DISTANCE_FROM_CODE_INSEE_PARAM_NAME}` sont "
                "obligatoires si ni `departement` ni `postes_dans_le_departement` ne sont spécifiés."
            )
        # Here the department/job_department filters have been applied
        return filtered_queryset


class SiaeViewSet(LoginNotRequiredMixin, ReadonlyViewMixin, viewsets.mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = SiaeSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_class = CompanyFilterSet
    ordering = ["id"]

    # The authentication is mainly here to have some information on who uses our API
    authentication_classes = [DepartmentTokenAuthentication, TokenAuthentication]
    # No permission is required on this API and everybody can query anything − it’s read-only.
    permission_classes = []

    queryset = Company.objects.prefetch_related(
        Prefetch(
            "job_description_through",
            queryset=(
                JobDescription.objects.filter(is_active=True)
                .select_related("appellation__rome", "location")
                .order_by("-updated_at", "-created_at")
            ),
        )
    ).order_by("pk")

    NOT_FOUND_RESPONSE = OpenApiExample(
        "Not Found",
        description="Not Found",
        value="Pas de ville avec pour code_insee 1234",
        response_only=True,
        status_codes=["404"],
    )

    @extend_schema(
        parameters=[
            OpenApiParameter(name="format", description="Format de sortie", required=False, enum=["json", "api"]),
        ],
        responses={200: SiaeSerializer, 404: OpenApiTypes.OBJECT},
        examples=[
            NOT_FOUND_RESPONSE,
        ],
    )
    def list(self, request):
        # we need this despite the default behavior because of the documentation annotations
        return super().list(request)


SiaeViewSet.__doc__ = f"""\
# Méthodes de recherche

Chaque requête doit utiliser une des trois méthodes suivantes.

## 1- Structures situées dans un département

- Paramètre : `departement`.
- Compare l’adresse de la structure.

## 2- Structures qui ont au moins une offre ouverte dans un département

- Paramètre : `postes_dans_le_departement`.
- Compare le lieu de chaque offre ; pour une offre sans lieu, l’adresse de la structure.

## 3- Structures situées dans une commune ou autour d’elle

- Paramètres : `code_insee` **et** `distance_max_km` (supérieure à 0, {MAX_DISTANCE_RADIUS_KM} km au maximum).
- Compare l’adresse de la structure, pas le lieu des offres. Pour trouver les offres situées dans une zone,
  utilisez `postes_dans_le_departement`.
- Les coordonnées des centres-villes sont issues de [https://geo.api.gouv.fr](https://geo.api.gouv.fr/).

## Règles communes

- Sans aucune de ces méthodes, l’API renvoie une erreur 400.
- `code_insee` et `distance_max_km` vont toujours ensemble. Si l’un des deux manque, ils sont ignorés quand une
  autre méthode est fournie, et l’API renvoie une erreur 400 sinon.
- Si plusieurs méthodes sont fournies dans la même requête, leurs filtres se cumulent : seules les structures
  qui remplissent toutes les conditions sont renvoyées.

# Contenu de la réponse

Chaque structure est renvoyée avec **toutes** ses offres ouvertes (`postes`), y compris celles situées hors
de la zone recherchée. Pour ne garder que les offres d’un département, filtrez sur `postes[].lieu.departement`
(et, pour une offre dont le `lieu` est `null`, sur le `departement` de la structure).

Le détail des champs figure plus bas, dans la section Responses.

# Champs pouvant être vides

Les champs suivants peuvent valoir `""` : `type_contrat`, `description`, `profil_recherche`,
`appellation_modifiee` pour les offres ; `telephone`, `courriel`, `site_web`, `description`,
`addresse_ligne_2` pour les structures. Le `lieu` d’une offre peut valoir `null`.
Prévoyez un affichage de repli pour chacun.

# Envoyer un candidat vers une offre

Chaque offre a une page publique qui décrit le détail de l'offre (champ lien).

- Cette page est consultable sans compte. Elle affiche un bouton « Postuler » quand la structure
  ne bloque pas les candidatures.
- Pour postuler, le candidat doit se connecter ou créer un compte ; il y est invité automatiquement.
- Si `bloque_candidatures` vaut `true`, la structure n’accepte aucune candidature : ne redirigez pas
  vers ses offres.

# Exemples de requêtes

## Structures situées dans un département

```bash
curl '{settings.ITOU_PROTOCOL}://{settings.ITOU_FQDN}/api/v1/siaes/?departement=35'
```

## Structures qui ont une offre ouverte dans un département

```bash
curl '{settings.ITOU_PROTOCOL}://{settings.ITOU_FQDN}/api/v1/siaes/?postes_dans_le_departement=35'
```

## Structures situées à 10 km au plus de Rennes (code INSEE 35238)

```bash
curl '{settings.ITOU_PROTOCOL}://{settings.ITOU_FQDN}/api/v1/siaes/?code_insee=35238&distance_max_km=10'
```
"""
