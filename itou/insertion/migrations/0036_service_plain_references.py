import django.contrib.postgres.fields
import django.contrib.postgres.indexes
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("insertion", "0035_structure_plain_source_and_reseaux_porteurs"),
    ]

    operations = [
        migrations.AddField(
            model_name="service",
            name="new_source",
            field=models.CharField(default=""),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="service",
            name="new_kind",
            field=models.CharField(blank=True, default="", verbose_name="type de service"),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="service",
            name="new_fee",
            field=models.CharField(blank=True, default="", verbose_name="frais"),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="service",
            name="new_thematics",
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.CharField(),
                blank=True,
                default=list,
                size=None,
                verbose_name="thématiques",
            ),
        ),
        migrations.AddField(
            model_name="service",
            name="new_publics",
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.CharField(),
                blank=True,
                default=list,
                size=None,
                verbose_name="publics visés",
            ),
        ),
        migrations.AddField(
            model_name="service",
            name="new_receptions",
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.CharField(),
                blank=True,
                default=list,
                size=None,
                verbose_name="modes d'accueil",
            ),
        ),
        migrations.AddField(
            model_name="service",
            name="new_mobilizations",
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.CharField(),
                blank=True,
                default=list,
                size=None,
                verbose_name="modes de mobilisation",
            ),
        ),
        migrations.AddField(
            model_name="service",
            name="new_mobilization_publics",
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.CharField(),
                blank=True,
                default=list,
                size=None,
                verbose_name="personne mobilisatrices",
            ),
        ),
        migrations.RunSQL(
            """
            UPDATE insertion_service
            SET
                new_source = (
                    SELECT value FROM insertion_genericreferenceitem
                    WHERE insertion_genericreferenceitem.id = insertion_service.source_id
                ),
                new_kind = COALESCE(
                    (
                        SELECT value FROM insertion_genericreferenceitem
                        WHERE insertion_genericreferenceitem.id = insertion_service.kind_id
                    ),
                    ''
                ),
                new_fee = COALESCE(
                    (
                        SELECT value FROM insertion_genericreferenceitem
                        WHERE insertion_genericreferenceitem.id = insertion_service.fee_id
                    ),
                    ''
                ),
                new_thematics = ARRAY(
                    SELECT insertion_genericreferenceitem.value
                    FROM insertion_service_thematics
                    INNER JOIN insertion_genericreferenceitem
                        ON insertion_genericreferenceitem.id = insertion_service_thematics.genericreferenceitem_id
                    WHERE insertion_service_thematics.service_id = insertion_service.id
                    ORDER BY insertion_genericreferenceitem.value
                ),
                new_publics = ARRAY(
                    SELECT insertion_genericreferenceitem.value
                    FROM insertion_service_publics
                    INNER JOIN insertion_genericreferenceitem
                        ON insertion_genericreferenceitem.id = insertion_service_publics.genericreferenceitem_id
                    WHERE insertion_service_publics.service_id = insertion_service.id
                    ORDER BY insertion_genericreferenceitem.value
                ),
                new_receptions = ARRAY(
                    SELECT insertion_genericreferenceitem.value
                    FROM insertion_service_receptions
                    INNER JOIN insertion_genericreferenceitem
                        ON insertion_genericreferenceitem.id = insertion_service_receptions.genericreferenceitem_id
                    WHERE insertion_service_receptions.service_id = insertion_service.id
                    ORDER BY insertion_genericreferenceitem.value
                ),
                new_mobilizations = ARRAY(
                    SELECT insertion_genericreferenceitem.value
                    FROM insertion_service_mobilizations
                    INNER JOIN insertion_genericreferenceitem
                        ON insertion_genericreferenceitem.id = insertion_service_mobilizations.genericreferenceitem_id
                    WHERE insertion_service_mobilizations.service_id = insertion_service.id
                    ORDER BY insertion_genericreferenceitem.value
                ),
                new_mobilization_publics = ARRAY(
                    SELECT insertion_genericreferenceitem.value
                    FROM insertion_service_mobilization_publics
                    INNER JOIN insertion_genericreferenceitem
                        ON insertion_genericreferenceitem.id
                        = insertion_service_mobilization_publics.genericreferenceitem_id
                    WHERE insertion_service_mobilization_publics.service_id = insertion_service.id
                    ORDER BY insertion_genericreferenceitem.value
                )
            """,
            migrations.RunSQL.noop,
            elidable=True,
        ),
        migrations.RemoveField(model_name="service", name="source"),
        migrations.RemoveField(model_name="service", name="kind"),
        migrations.RemoveField(model_name="service", name="fee"),
        migrations.RemoveField(model_name="service", name="thematics"),
        migrations.RemoveField(model_name="service", name="publics"),
        migrations.RemoveField(model_name="service", name="receptions"),
        migrations.RemoveField(model_name="service", name="mobilizations"),
        migrations.RemoveField(model_name="service", name="mobilization_publics"),
        migrations.RenameField(model_name="service", old_name="new_source", new_name="source"),
        migrations.RenameField(model_name="service", old_name="new_kind", new_name="kind"),
        migrations.RenameField(model_name="service", old_name="new_fee", new_name="fee"),
        migrations.RenameField(model_name="service", old_name="new_thematics", new_name="thematics"),
        migrations.RenameField(model_name="service", old_name="new_publics", new_name="publics"),
        migrations.RenameField(model_name="service", old_name="new_receptions", new_name="receptions"),
        migrations.RenameField(model_name="service", old_name="new_mobilizations", new_name="mobilizations"),
        migrations.RenameField(
            model_name="service", old_name="new_mobilization_publics", new_name="mobilization_publics"
        ),
        migrations.AddIndex(
            model_name="service",
            index=django.contrib.postgres.indexes.GinIndex(
                fields=["thematics"], name="insertion_s_themati_a2db70_gin"
            ),
        ),
        migrations.AddConstraint(
            model_name="service",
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
                name="service_valid_source",
            ),
        ),
        migrations.AddConstraint(
            model_name="service",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "kind__in",
                        [
                            "",
                            "accompagnement",
                            "aide-financiere",
                            "aide-materielle",
                            "atelier",
                            "formation",
                            "information",
                        ],
                    )
                ),
                name="service_valid_kind",
            ),
        ),
        migrations.AddConstraint(
            model_name="service",
            constraint=models.CheckConstraint(
                condition=models.Q(("fee__in", ["", "gratuit", "payant"])), name="service_valid_fee"
            ),
        ),
        migrations.AddConstraint(
            model_name="service",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "thematics__contained_by",
                        [
                            "choisir-un-metier--confirmer-son-choix-de-metier",
                            "choisir-un-metier--connaitre-les-opportunites-demploi",
                            "choisir-un-metier--decouvrir-un-metier-ou-un-secteur-dactivite",
                            "choisir-un-metier--identifier-ses-points-forts-et-ses-competences",
                            "creer-une-entreprise--definir-son-projet-de-creation-dentreprise",
                            "creer-une-entreprise--developper-son-entreprise",
                            "creer-une-entreprise--structurer-son-projet-de-creation-dentreprise",
                            "difficultes-administratives-ou-juridiques--accompagnement-aux-demarches-administratives",
                            "difficultes-administratives-ou-juridiques--accompagnement-pour-lacces-a-la-citoyennete",
                            "difficultes-administratives-ou-juridiques--accompagnement-pour-lacces-aux-droits",
                            "difficultes-administratives-ou-juridiques--beneficier-dune-mesure-daccompagnement-adapte",
                            "difficultes-administratives-ou-juridiques--connaitre-ses-droits-face-a-une-discrimination",
                            "difficultes-administratives-ou-juridiques--prendre-en-compte-une-problematique-judiciaire",
                            "difficultes-financieres--acquerir-une-autonomie-budgetaire",
                            "difficultes-financieres--ameliorer-sa-gestion-budgetaire",
                            "difficultes-financieres--mettre-en-place-une-mesure-de-protection-financiere",
                            "difficultes-financieres--prevenir-une-degradation-de-la-situation-financiere",
                            "difficultes-financieres--situation-dendettement-surendettement",
                            "equipement-et-alimentation--aide-menagere",
                            "equipement-et-alimentation--alimentation",
                            "equipement-et-alimentation--electromenager",
                            "equipement-et-alimentation--habillement",
                            "famille--garde-denfants",
                            "famille--prise-en-charge-personne-dependante",
                            "famille--soutien-a-la-parentalite-et-a-leducation",
                            "famille--soutien-aidants",
                            "famille--surmonter-conflits-separation-violence",
                            "lecture-ecriture-calcul--maitriser-le-calcul",
                            "lecture-ecriture-calcul--maitriser-le-francais",
                            "logement-hebergement--acheter-un-logement",
                            "logement-hebergement--changer-de-logement",
                            "logement-hebergement--louer-un-logement",
                            "logement-hebergement--rechercher-une-solution-dhebergement-temporaire",
                            "logement-hebergement--reduire-les-impayes-de-loyer",
                            "logement-hebergement--se-maintenir-dans-le-logement",
                            "logement-hebergement--sinformer-sur-les-demarches-liees-a-lacces-au-logement",
                            "mobilite--acceder-a-un-vehicule",
                            "mobilite--entretenir-reparer-son-vehicule",
                            "mobilite--etre-accompagne-dans-son-parcours-mobilite",
                            "mobilite--financer-ma-mobilite",
                            "mobilite--preparer-un-permis",
                            "mobilite--mobilite-douce-partagee-collective",
                            "numerique--acceder-a-des-services-en-ligne",
                            "numerique--acceder-a-une-connexion-internet",
                            "numerique--acquerir-un-equipement",
                            "numerique--maitriser-les-fondamentaux-du-numerique",
                            "preparer-sa-candidature--developper-son-reseau",
                            "preparer-sa-candidature--organiser-ses-demarches-de-recherche-demploi",
                            "preparer-sa-candidature--realiser-un-cv-et-ou-une-lettre-de-motivation",
                            "preparer-sa-candidature--valoriser-ses-competences",
                            "remobilisation--activites-sportives-et-culturelles",
                            "remobilisation--benevolat-action-citoyenne",
                            "remobilisation--bien-etre-confiance-en-soi",
                            "remobilisation--lien-social",
                            "sante--acces-aux-soins",
                            "sante--addictions",
                            "sante--constituer-un-dossier-mdph-invalidite",
                            "sante--sante-mentale",
                            "sante--sante-sexuelle",
                            "se-former--monter-son-dossier-de-formation",
                            "se-former--trouver-sa-formation",
                            "souvrir-a-linternational--connaitre-les-opportunites-demploi-a-letranger",
                            "souvrir-a-linternational--sinformer-sur-les-aides-pour-travailler-a-letranger",
                            "souvrir-a-linternational--sorganiser-suite-a-son-retour-en-france",
                            "trouver-un-emploi--convaincre-un-recruteur-en-entretien",
                            "trouver-un-emploi--faire-des-candidatures-spontanees",
                            "trouver-un-emploi--maintien-dans-lemploi",
                            "trouver-un-emploi--repondre-a-des-offres-demploi",
                            "trouver-un-emploi--suivre-ses-candidatures-et-relancer-les-employeurs",
                        ],
                    )
                ),
                name="service_valid_thematics",
            ),
        ),
        migrations.AddConstraint(
            model_name="service",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "publics__contained_by",
                        [
                            "tous-publics",
                            "actifs",
                            "beneficiaires-des-minimas-sociaux",
                            "demandeurs-emploi",
                            "etudiants",
                            "familles",
                            "femmes",
                            "jeunes",
                            "personnes-en-situation-de-handicap",
                            "personnes-en-situation-durgence",
                            "personnes-en-situation-juridique-specifique",
                            "personnes-exilees",
                            "residents-qpv-frr",
                            "seniors",
                        ],
                    )
                ),
                name="service_valid_publics",
            ),
        ),
        migrations.AddConstraint(
            model_name="service",
            constraint=models.CheckConstraint(
                condition=models.Q(("receptions__contained_by", ["a-distance", "en-presentiel"])),
                name="service_valid_receptions",
            ),
        ),
        migrations.AddConstraint(
            model_name="service",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "mobilizations__contained_by",
                        ["envoyer-un-courriel", "se-presenter", "telephoner", "utiliser-lien-mobilisation"],
                    )
                ),
                name="service_valid_mobilizations",
            ),
        ),
        migrations.AddConstraint(
            model_name="service",
            constraint=models.CheckConstraint(
                condition=models.Q(("mobilization_publics__contained_by", ["usagers", "professionnels"])),
                name="service_valid_mobilization_publics",
            ),
        ),
    ]
