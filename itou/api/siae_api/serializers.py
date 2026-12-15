from django.urls import reverse
from rest_framework import serializers

from itou.cities.models import City
from itou.companies.enums import CompanyKind
from itou.companies.models import Company, JobDescription
from itou.utils.urls import get_absolute_url


class CitySerializer(serializers.ModelSerializer):
    class Meta:
        model = City
        fields = [
            "nom",
            "departement",
            "code_postaux",
            "code_insee",
        ]

    nom = serializers.CharField(source="name")
    departement = serializers.CharField(source="department")
    code_postaux = serializers.ListField(child=serializers.CharField(), source="post_codes")
    code_insee = serializers.CharField()


class _JobDescriptionSerializer(serializers.ModelSerializer):
    rome = serializers.CharField(source="appellation.rome", label="Code ROME du poste")
    recrutement_ouvert = serializers.CharField(
        source="is_active",
        label="Ce poste est-il encore ouvert ?",
        help_text="Toujours `True` : l’API ne renvoie que les offres ouvertes.",
    )
    appellation_modifiee = serializers.CharField(source="custom_name", label="Nom personnalisé")
    cree_le = serializers.DateTimeField(source="created_at", label="Date de création")
    mis_a_jour_le = serializers.DateTimeField(source="updated_at", label="Date de mise à jour")
    type_contrat = serializers.CharField(
        label="Type de contrat", source="get_contract_type_display", help_text="Peut être vide."
    )
    nombre_postes_ouverts = serializers.IntegerField(source="open_positions", label="Nombre de postes ouverts")
    lieu = CitySerializer(
        source="location",
        allow_null=True,
        help_text="`null` si l’offre n’a pas de lieu : retenir alors l’adresse de la structure.",
    )
    profil_recherche = serializers.CharField(
        source="profile_description", label="Profil recherché", help_text="Peut être vide."
    )
    lien = serializers.SerializerMethodField(label="Lien de l'offre")

    class Meta:
        model = JobDescription
        fields = [
            "id",
            "rome",
            "cree_le",
            "mis_a_jour_le",
            "recrutement_ouvert",
            "description",
            "appellation_modifiee",
            "type_contrat",
            "nombre_postes_ouverts",
            "lieu",
            "profil_recherche",
            "lien",
        ]
        read_only_fields = fields
        extra_kwargs = {
            "id": {
                "help_text": "Identifiant de l’offre. Sert à construire le lien de sa page publique, d’où le candidat "
                "peut postuler : voir « Envoyer un candidat vers une offre » dans la description de l’endpoint.",
            },
            "description": {"help_text": "Peut être vide."},
        }

    def get_lien(self, obj) -> str:
        return get_absolute_url(reverse("companies_views:job_description_card", args=(obj.pk,)))


class SiaeSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="uid")
    cree_le = serializers.DateTimeField(source="created_at", label="Date de création")
    mis_a_jour_le = serializers.DateTimeField(source="updated_at", label="Date de mise à jour")
    type = serializers.ChoiceField(source="kind", label="Type de SIAE", choices=CompanyKind.choices)
    ville = serializers.CharField(source="city", label="Ville où se trouve la SIAE")
    code_postal = serializers.CharField(source="post_code", label="Code postal de la SIAE")
    telephone = serializers.CharField(source="phone")
    courriel = serializers.CharField(source="email")
    site_web = serializers.CharField(source="website", label="URL du site web de la SIAE")
    addresse_ligne_1 = serializers.CharField(source="address_line_1", label="1ère ligne d’adresse de la SIAE")
    addresse_ligne_2 = serializers.CharField(source="address_line_2", label="2nde ligne d’adresse de la SIAE")
    departement = serializers.CharField(source="department", label="Le département où se trouve la SIAE")
    raison_sociale = serializers.CharField(source="name", label="Raison sociale de la SIAE")
    enseigne = serializers.CharField(source="display_name", label="Nom de la SIAE utilisé pour affichage")
    bloque_candidatures = serializers.BooleanField(
        source="block_job_applications",
        label="Est-ce que cette SIAE bloque toute les candidatures ?",
        help_text="Si `true`, la structure n’accepte aucune candidature : ne pas rediriger vers ses offres.",
    )
    postes = _JobDescriptionSerializer(
        source="job_description_through",
        many=True,
        label="Les postes disponibles",
        help_text="Toutes les offres ouvertes de la structure, y compris celles situées hors de la zone recherchée.",
    )

    class Meta:
        model = Company
        fields = [
            "id",
            "cree_le",
            "mis_a_jour_le",
            "siret",
            "type",
            "raison_sociale",
            "enseigne",
            "telephone",
            "courriel",
            "site_web",
            "description",
            "bloque_candidatures",
            "addresse_ligne_1",
            "addresse_ligne_2",
            "code_postal",
            "ville",
            "departement",
            "postes",
        ]
        read_only_fields = fields
