import django.contrib.postgres.fields
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("insertion", "0034_delete_direct_service_views"),
    ]

    operations = [
        migrations.AddField(
            model_name="structure",
            name="new_source",
            field=models.CharField(default=""),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="structure",
            name="new_reseaux_porteurs",
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.CharField(),
                blank=True,
                default=list,
                size=None,
                verbose_name="réseaux porteurs",
            ),
        ),
        migrations.RunSQL(
            """
            UPDATE insertion_structure
            SET
                new_source = (
                    SELECT value FROM insertion_genericreferenceitem
                    WHERE insertion_genericreferenceitem.id = insertion_structure.source_id
                ),
                new_reseaux_porteurs = ARRAY(
                    SELECT insertion_genericreferenceitem.value
                    FROM insertion_structure_reseaux_porteurs
                    INNER JOIN insertion_genericreferenceitem
                        ON insertion_genericreferenceitem.id
                        = insertion_structure_reseaux_porteurs.genericreferenceitem_id
                    WHERE insertion_structure_reseaux_porteurs.structure_id = insertion_structure.id
                    ORDER BY insertion_genericreferenceitem.value
                )
            """,
            migrations.RunSQL.noop,
            elidable=True,
        ),
        migrations.RemoveField(model_name="structure", name="source"),
        migrations.RemoveField(model_name="structure", name="reseaux_porteurs"),
        migrations.RenameField(model_name="structure", old_name="new_source", new_name="source"),
        migrations.RenameField(model_name="structure", old_name="new_reseaux_porteurs", new_name="reseaux_porteurs"),
        migrations.AddConstraint(
            model_name="structure",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "source__in",
                        [
                            "action-logement",
                            "agefiph",
                            "carif-oref",
                            "cd35",
                            "dora",
                            "emplois-de-linclusion",
                            "finess",
                            "france-travail",
                            "fredo",
                            "ma-boussole-aidants",
                            "mediation-numerique",
                            "mes-aides",
                            "mission-locale",
                            "monenfant",
                            "reseau-alpha",
                            "soliguide",
                        ],
                    )
                ),
                name="structure_valid_source",
            ),
        ),
        migrations.AddConstraint(
            model_name="structure",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "reseaux_porteurs__contained_by",
                        [
                            "60000-rebonds",
                            "action-logement",
                            "adie",
                            "afpa",
                            "agefiph",
                            "ai",
                            "aidants-connect",
                            "alliance-villes-emploi",
                            "anlci",
                            "apprentis-dauteuil",
                            "ase",
                            "banques-alimentaires",
                            "caarud",
                            "cada",
                            "caf",
                            "campus-connecte",
                            "cap-emploi-reseau-cheops",
                            "cava",
                            "ccas-cias",
                            "chambres-consulaires",
                            "chantier-ecole",
                            "chrs",
                            "chu",
                            "cidff",
                            "cmp",
                            "cms",
                            "cnam",
                            "collectif-emploi",
                            "communes",
                            "coorace",
                            "conseillers-numeriques",
                            "cpam",
                            "cph",
                            "creches-avip",
                            "crepi",
                            "cresus",
                            "croix-rouge",
                            "csapa",
                            "delegataire-conseil-departemental",
                            "departements",
                            "duo-for-a-job",
                            "ecoles-de-la-deuxieme-chance",
                            "ea",
                            "eatt",
                            "egee",
                            "emmaus",
                            "epide",
                            "esat",
                            "espaces-publics-numeriques",
                            "etcld",
                            "fabrique-de-territoire",
                            "face",
                            "fcsf",
                            "federation-professionnelle-femmes",
                            "federation-des-acteurs-de-la-solidarite",
                            "france-active",
                            "france-service",
                            "france-travail",
                            "french-tech",
                            "geiq",
                            "grandes-ecoles-du-numerique",
                            "huda",
                            "hup",
                            "inae",
                            "initiative-france",
                            "konexio",
                            "la-cravate-solidaire",
                            "la-poste",
                            "les-premieres",
                            "maisons-de-l-emploi",
                            "maison-departementale-de-lautonomie",
                            "maisons-des-solidarites",
                            "mdph",
                            "mission-locale",
                            "mjc",
                            "mobin",
                            "msap",
                            "mutualite-sociale-agricole",
                            "nqt",
                            "pimms-mediation",
                            "pjj",
                            "plie",
                            "points-conseil-budget",
                            "points-justice",
                            "positive-planet",
                            "regions",
                            "reseau-app",
                            "reseau-bge",
                            "reseau-entreprendre",
                            "reseau-information-jeunesse",
                            "residences-fjt",
                            "ressourceries",
                            "restos-du-coeur",
                            "secours-populaire",
                            "ei",
                            "aci",
                            "etti",
                            "eiti",
                            "siao",
                            "simplon",
                            "singa",
                            "snc",
                            "spip",
                            "tous-tes-possibles",
                            "unaf",
                            "unea",
                            "unis-cite",
                            "wimoov",
                        ],
                    )
                ),
                name="structure_valid_reseaux_porteurs",
            ),
        ),
    ]
