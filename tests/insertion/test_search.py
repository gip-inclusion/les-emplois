import re

import pytest
from django.contrib.gis.geos import Point
from itoutils.django.decoupage_administratif.models import EPCI, Department, Region
from pytest_django.asserts import assertQuerySetEqual

from itou.insertion.models import Service, WordFrequency
from tests.cities.factories import create_city_geispolsheim, create_city_vannes
from tests.insertion.factories import (
    IN_PERSON_RECEPTION_VALUE,
    REMOTE_RECEPTION_VALUE,
    THEMATIC_VALUE,
    ServiceFactory,
)


class TestServiceFilterSearch:
    def _search(self, *, loc, reception, thematics=None, radius_km=50):
        return Service.objects.filter_search(
            loc=loc,
            thematics=thematics or [THEMATIC_VALUE],
            reception=reception,
            service_types=[],
            radius_km=radius_km,
        )

    def test_in_person_within_radius(self):
        vannes = create_city_vannes()
        near = ServiceFactory(coordinates=vannes.coords, city="Vannes")
        ServiceFactory(coordinates=create_city_geispolsheim().coords, city="Geispolsheim")

        results = self._search(loc=vannes, reception=IN_PERSON_RECEPTION_VALUE)
        assert list(results) == [near]

    @pytest.mark.parametrize("reception", [IN_PERSON_RECEPTION_VALUE, ""])
    def test_in_person_in_city_beyond_radius(self, reception):
        vannes = create_city_vannes()
        # Both are beyond the radius: Vannes train station is 4.8 km away from the city center, Séné town hall 7.4 km.
        gare_de_vannes = ServiceFactory(coordinates=Point(-2.755624, 47.664036), city="Vannes", insee_city=vannes)
        ServiceFactory(coordinates=Point(-2.737512, 47.619581), city="Séné")

        results = self._search(loc=vannes, reception=reception, radius_km=1)
        assert [(service, service.is_local) for service in results] == [(gare_de_vannes, True)]

    @pytest.mark.parametrize(
        "area",
        [Region(code="53"), Department(code="56"), EPCI(code="200067932")],
        ids=["region", "department", "epci"],
    )
    @pytest.mark.parametrize(
        "reception,expected",
        [
            (IN_PERSON_RECEPTION_VALUE, {"in_person": True}),
            ("", {"in_person": True, "remote": False}),
        ],
    )
    def test_area_returns_services_located_inside_regardless_of_distance(self, area, reception, expected):
        Department.objects.create(code="56", name="Morbihan", region="53")
        vannes = create_city_vannes()
        vannes.siren_epci = "200067932"
        vannes.save()
        geispolsheim = create_city_geispolsheim()
        ServiceFactory(uid="in_person", coordinates=geispolsheim.coords, insee_city=vannes, eligibility_zones=["67"])
        ServiceFactory(uid="remote", insee_city=vannes, receptions=["a-distance"])
        ServiceFactory(uid="outside", coordinates=vannes.coords, insee_city=geispolsheim)
        ServiceFactory(uid="no_insee_city", coordinates=vannes.coords)

        results = self._search(loc=area, reception=reception)
        assert {service.uid: service.is_local for service in results} == expected

    def test_in_person_excludes_neighbour_commune_not_covering_city(self):
        vannes = create_city_vannes()
        unspecified = ServiceFactory(coordinates=Point(-2.75, 47.70), city="Theix", eligibility_zones=[])
        covering = ServiceFactory(coordinates=Point(-2.75, 47.70), city="Theix", eligibility_zones=["56"])
        ServiceFactory(coordinates=Point(-2.75, 47.70), city="Theix", eligibility_zones=["56251"])

        results = self._search(loc=vannes, reception=IN_PERSON_RECEPTION_VALUE)
        assert set(results) == {unspecified, covering}

    def test_remote_matched_on_eligibility_zones(self):
        vannes = create_city_vannes()
        nationwide = ServiceFactory(
            coordinates=vannes.coords, city="Vannes", eligibility_zones=["france"], receptions=["a-distance"]
        )
        department = ServiceFactory(
            coordinates=vannes.coords, city="Vannes", eligibility_zones=["56"], receptions=["a-distance"]
        )
        commune = ServiceFactory(
            coordinates=vannes.coords, city="Vannes", eligibility_zones=["56260"], receptions=["a-distance"]
        )
        # An unspecified zone means national availability (aligned on data·inclusion).
        unspecified = ServiceFactory(
            coordinates=vannes.coords, city="Vannes", eligibility_zones=[], receptions=["a-distance"]
        )
        ServiceFactory(coordinates=vannes.coords, city="Vannes", eligibility_zones=["67"], receptions=["a-distance"])

        results = self._search(loc=vannes, reception=REMOTE_RECEPTION_VALUE)
        assert set(results) == {nationwide, department, commune, unspecified}

    def test_remote_matched_on_epci(self):
        vannes = create_city_vannes()
        vannes.siren_epci = "200000172"
        epci = ServiceFactory(
            coordinates=vannes.coords, city="Vannes", eligibility_zones=["200000172"], receptions=["a-distance"]
        )
        ServiceFactory(
            coordinates=vannes.coords, city="Vannes", eligibility_zones=["200000999"], receptions=["a-distance"]
        )

        results = self._search(loc=vannes, reception=REMOTE_RECEPTION_VALUE)
        assert set(results) == {epci}

    @pytest.mark.parametrize(
        "reception,expected",
        [
            (IN_PERSON_RECEPTION_VALUE, {"presentiel", "mixte"}),
            (REMOTE_RECEPTION_VALUE, {"distanciel", "mixte"}),
            ("", {"presentiel", "distanciel", "mixte"}),
        ],
    )
    def test_filter_on_reception(self, reception, expected):
        vannes = create_city_vannes()
        ServiceFactory(uid="presentiel", coordinates=vannes.coords, city="Vannes")
        ServiceFactory(
            uid="distanciel",
            coordinates=vannes.coords,
            city="Vannes",
            eligibility_zones=["56"],
            receptions=["a-distance"],
        )
        ServiceFactory(
            uid="mixte",
            coordinates=vannes.coords,
            city="Vannes",
            eligibility_zones=["56"],
            receptions=["en-presentiel", "a-distance"],
        )

        results = self._search(loc=vannes, reception=reception)
        assert {service.uid for service in results} == expected

    def test_filter_on_thematic(self):
        vannes = create_city_vannes()
        match = ServiceFactory(coordinates=vannes.coords, city="Vannes")
        ServiceFactory(coordinates=vannes.coords, city="Vannes", thematics=["sante--acces-aux-soins"])

        results = self._search(loc=vannes, reception=IN_PERSON_RECEPTION_VALUE)
        assert list(results) == [match]

    def test_filter_on_service_type(self):
        vannes = create_city_vannes()
        match = ServiceFactory(kind="accompagnement", coordinates=vannes.coords, city="Vannes")
        ServiceFactory(kind="formation", coordinates=vannes.coords, city="Vannes")

        results = Service.objects.search(
            loc=vannes,
            thematics=[THEMATIC_VALUE],
            reception=IN_PERSON_RECEPTION_VALUE,
            service_types=["accompagnement"],
            keyword=None,
            radius_km=50,
        )
        assert list(results) == [match]

    def test_filter_on_public_keeps_services_for_all_publics(self):
        vannes = create_city_vannes()
        for_women = ServiceFactory(publics=["femmes"], coordinates=vannes.coords, city="Vannes")
        for_everyone = ServiceFactory(publics=["tous-publics"], coordinates=vannes.coords, city="Vannes")
        ServiceFactory(publics=["jeunes"], coordinates=vannes.coords, city="Vannes")
        ServiceFactory(coordinates=vannes.coords, city="Vannes")

        results = Service.objects.search(
            loc=vannes,
            thematics=[THEMATIC_VALUE],
            reception=IN_PERSON_RECEPTION_VALUE,
            service_types=[],
            keyword=None,
            radius_km=50,
            publics=["femmes"],
        )
        assertQuerySetEqual(results, [for_women, for_everyone], ordered=False)

    def test_filter_on_fee(self):
        vannes = create_city_vannes()
        match = ServiceFactory(fee="gratuit", coordinates=vannes.coords, city="Vannes")
        ServiceFactory(fee="payant", coordinates=vannes.coords, city="Vannes")

        results = Service.objects.search(
            loc=vannes,
            thematics=[THEMATIC_VALUE],
            reception=IN_PERSON_RECEPTION_VALUE,
            service_types=[],
            keyword=None,
            radius_km=50,
            fees=["gratuit"],
        )
        assert list(results) == [match]

    def test_filter_on_source(self):
        vannes = create_city_vannes()
        match = ServiceFactory(source="dora", coordinates=vannes.coords, city="Vannes")
        ServiceFactory(source="soliguide", coordinates=vannes.coords, city="Vannes")

        results = Service.objects.search(
            loc=vannes,
            thematics=[THEMATIC_VALUE],
            reception=IN_PERSON_RECEPTION_VALUE,
            service_types=[],
            keyword=None,
            radius_km=50,
            sources=["dora"],
        )
        assert list(results) == [match]

    def test_excludes_services_without_location(self):
        vannes = create_city_vannes()
        located = ServiceFactory(coordinates=vannes.coords, city="Vannes")
        ServiceFactory(coordinates=None, city="Vannes")
        ServiceFactory(coordinates=vannes.coords, city="")

        results = self._search(loc=vannes, reception=IN_PERSON_RECEPTION_VALUE)
        assert list(results) == [located]


class TestServiceKeywordSearch:
    def test_update_search_index(self):
        service = ServiceFactory(
            name="Garage solidaire",
            description="Réparation de véhicules",
            publics_details="Personnes sans emploi",
            structure__name="Agefiph",
            structure__description="Insertion des personnes handicapées",
            structure__reseaux_porteurs=["france-travail"],
            thematics=["choisir-un-metier--decouvrir-un-metier-ou-un-secteur-dactivite"],
            publics=["jeunes"],
        )

        Service.include_inactive.update_search_index()

        service.refresh_from_db()
        assert service.search_vector == (
            "'activit':8A 'agefiph':18B 'decouvr':1A 'emploi':29C 'franc':16B 'garag':11A 'handicape':25B "
            "'insert':22B 'jeun':26C 'meti':3A,10A 'person':24B,27C 'reconvers':9A 'repar':19B 'san':28C "
            "'secteur':6A 'solidair':12A 'travail':17B 'vehicul':21B 'zzdecouvertemetier':13A "
            "'zzforummetiers':14A 'zzorientationprofessionnelle':15A"
        )

    def test_update_search_index_without_thematics_nor_publics(self):
        service = ServiceFactory(name="Garage solidaire", thematics=[])

        Service.include_inactive.update_search_index()

        service.refresh_from_db()
        assert "'garag':1A" in service.search_vector

    def test_update_search_index_refreshes_word_frequencies(self):
        WordFrequency.objects.create(stem="obsolete", service_count=1)
        ServiceFactory(
            name="Garage solidaire", description="", structure__name="Garage", structure__description="", thematics=[]
        )
        ServiceFactory(
            name="Garage", description="", structure__name="Mobilité", structure__description="", thematics=[]
        )
        ServiceFactory(name="Inactif", is_active=False, thematics=[])

        Service.include_inactive.update_search_index()

        assert dict(WordFrequency.objects.values_list("stem", "service_count")) == {
            "garag": 2,
            "mobilit": 1,
            "solidair": 1,
        }

    @pytest.mark.parametrize(
        "field,value",
        [
            ("name", "Agefiph"),
            ("description", "Agefiph"),
            ("publics_details", "Agefiph"),
            ("structure__name", "L'Agefiph Hauts-de-France"),
            ("structure__description", "Agefiph"),
        ],
    )
    def test_keyword_search_by_field(self, field, value):
        service = ServiceFactory(**{field: value})
        ServiceFactory()
        Service.include_inactive.update_search_index()

        assert list(Service.objects.keyword_search("agefiph")) == [service]

    @pytest.mark.parametrize(
        "references,keyword",
        [
            ({"thematics": ["sante--acces-aux-soins"]}, "soins"),
            ({"publics": ["seniors"]}, "séniors"),
            ({"structure__reseaux_porteurs": ["agefiph"]}, "agefiph"),
        ],
    )
    def test_keyword_search_by_reference_label(self, references, keyword):
        service = ServiceFactory(**references)
        ServiceFactory()
        Service.include_inactive.update_search_index()

        assert list(Service.objects.keyword_search(keyword)) == [service]

    def test_keyword_search_ignores_receptions(self):
        ServiceFactory(receptions=["a-distance"])
        Service.include_inactive.update_search_index()

        assert not Service.objects.keyword_search("distance").exists()

    def test_keyword_search_requires_every_word(self):
        ServiceFactory(name="Garage solidaire")
        Service.include_inactive.update_search_index()

        assert Service.objects.keyword_search("garage solidaire").exists()
        assert not Service.objects.keyword_search("garage associatif").exists()

    @pytest.mark.parametrize("name,q", [("Mobilité", "mobilite"), ("Mobilite", "mobilité")])
    def test_keyword_search_ignores_accents(self, name, q):
        service = ServiceFactory(name=name)
        Service.include_inactive.update_search_index()

        assert list(Service.objects.keyword_search(q)) == [service]

    def test_keyword_search_hyphenated_word(self):
        service = ServiceFactory(name="Location de deux-roues", thematics=[])
        Service.include_inactive.update_search_index()

        assert list(Service.objects.keyword_search("deux-roues")) == [service]

    @pytest.mark.parametrize("q", ["", "   ", "le", "de la"])
    def test_keyword_search_without_any_word(self, q):
        ServiceFactory(name="Le garage de la ville")
        Service.include_inactive.update_search_index()

        assert not Service.objects.keyword_search(q).exists()

    @pytest.mark.parametrize(
        "q,expected",
        [
            ("naturalisation", True),
            ("titre de séjour", True),
            ("Titre de Séjour", True),
            ("titre", False),
        ],
    )
    def test_keyword_search_thematic_aliases(self, q, expected):
        ServiceFactory(
            thematics=["difficultes-administratives-ou-juridiques--accompagnement-pour-lacces-a-la-citoyennete"],
        )
        Service.include_inactive.update_search_index()

        assert Service.objects.keyword_search(q).exists() is expected

    @pytest.mark.parametrize("q,expected", [("mobilité", True), ("santé", False)])
    def test_keyword_search_category_aliases(self, q, expected):
        ServiceFactory(
            thematics=["mobilite--preparer-un-permis"],
        )
        Service.include_inactive.update_search_index()

        assert Service.objects.keyword_search(q).exists() is expected

    def test_update_search_index_category_aliases_once_per_service(self):
        service = ServiceFactory(
            thematics=[
                "mobilite--preparer-un-permis",
                "mobilite--entretenir-reparer-son-vehicule",
            ],
        )
        Service.include_inactive.update_search_index()

        service.refresh_from_db()
        positions_by_lexeme = dict(re.findall(r"'(\S+)':(\S+)", service.search_vector))
        assert len(positions_by_lexeme["mobilit"].split(",")) == 1
        assert len(positions_by_lexeme["zzcartedetransport"].split(",")) == 1

    @pytest.mark.parametrize(
        "name,q",
        [
            ("Lutte contre l'illettrisme", "illetrisme"),
            ("Garage solidaire", "garage solidiare"),
        ],
    )
    def test_keyword_search_tolerates_typos(self, name, q):
        service = ServiceFactory(name=name)
        Service.include_inactive.update_search_index()

        assert list(Service.objects.keyword_search(q)) == [service]

    def test_keyword_search_with_typo_also_matches_the_typo(self):
        correct = ServiceFactory(name="Illettrisme")
        misspelled = ServiceFactory(name="Illetrisme")
        Service.include_inactive.update_search_index()

        assert set(Service.objects.keyword_search("illetrisme")) == {correct, misspelled}

    def test_keyword_search_with_typo_still_requires_every_word(self):
        ServiceFactory(name="Garage solidaire")
        Service.include_inactive.update_search_index()

        assert not Service.objects.keyword_search("garage tracteur").exists()


class TestMixedSearchAndOrder:
    def _search(self, *, loc=None, keyword=None, thematics=[THEMATIC_VALUE], reception=""):
        return Service.objects.search(
            loc=loc, thematics=thematics, reception=reception, service_types=[], keyword=keyword, radius_km=50
        )

    def test_area_search_orders_by_quality(self):
        vannes = create_city_vannes()
        low = ServiceFactory(insee_city=vannes, score_qualite=0.2)
        high = ServiceFactory(insee_city=vannes, score_qualite=0.9)

        assert list(self._search(loc=Department(code="56"))) == [high, low]

    def test_filter_search_orders_in_person_first_then_by_distance(self):
        vannes = create_city_vannes()
        remote = ServiceFactory(
            coordinates=vannes.coords, city="Vannes", eligibility_zones=["france"], receptions=["a-distance"]
        )
        mid = ServiceFactory(coordinates=Point(-2.75, 47.70), city="Vannes")
        close = ServiceFactory(coordinates=vannes.coords, city="Vannes")

        results = self._search(loc=vannes, reception="")
        assert list(results) == [close, mid, remote]

    @pytest.mark.parametrize(
        "best_field,other_field",
        [
            ("name", "structure__name"),
            ("structure__name", "publics_details"),
        ],
    )
    def test_keyword_search_ranks_by_field_weight(self, best_field, other_field):
        other = ServiceFactory(**{other_field: "Agefiph"})
        best = ServiceFactory(**{best_field: "Agefiph"})
        Service.include_inactive.update_search_index()

        assert list(self._search(keyword="agefiph")) == [best, other]

    def test_keyword_search_ranks_thematics_first(self):
        second_thematic_value = "famille--soutien-aidants"
        in_structure_name = ServiceFactory(structure__name="Soutien aux aidants")
        in_thematics = ServiceFactory(
            thematics=[second_thematic_value],
        )
        Service.include_inactive.update_search_index()

        assert list(
            self._search(keyword="soutien aux aidants", thematics=[THEMATIC_VALUE, second_thematic_value])
        ) == [in_thematics, in_structure_name]

    def test_keyword_search_ranks_multi_word_aliases_as_thematics(self):
        second_thematic_value = (
            "difficultes-administratives-ou-juridiques--accompagnement-pour-lacces-a-la-citoyennete"
        )
        in_publics_details = ServiceFactory(publics_details="Titre de séjour")
        in_thematic_aliases = ServiceFactory(
            thematics=[second_thematic_value],
        )
        Service.include_inactive.update_search_index()

        assert list(self._search(keyword="titre de séjour", thematics=[THEMATIC_VALUE, second_thematic_value])) == [
            in_thematic_aliases,
            in_publics_details,
        ]

    def test_keyword_search_also_ranks_by_quality(self):
        slightly_more_relevant = ServiceFactory(
            name="Atelier solidaire", description="Atelier", structure__name="Nom", score_qualite=0.2
        )
        better_quality = ServiceFactory(
            name="Atelier solidaire", description="", structure__name="Nom", score_qualite=0.9
        )
        far_less_relevant = ServiceFactory(
            publics_details="Atelier solidaire", description="", structure__name="Nom", score_qualite=1
        )
        Service.include_inactive.update_search_index()

        assert list(self._search(keyword="atelier solidaire")) == [
            better_quality,
            slightly_more_relevant,
            far_less_relevant,
        ]

    def test_mixed_search_orders_distance_and_match(self):
        thematic = "famille--soutien-aidants"
        vannes = create_city_vannes()

        third_match = ServiceFactory(
            thematics=[thematic],
            description="Super-aidants",
            coordinates=vannes.coords,
            city="Vannes",
        )
        second_match = ServiceFactory(
            thematics=[thematic],
            name="Super-aidants",
            coordinates=Point(-2.75, 47.70),  # within SERVICE_SEARCH_RADIUS_KM
            city="Theix",
            eligibility_zones=["56"],
        )
        first_match_remote = ServiceFactory(
            thematics=[thematic],
            name="Super-aidants",
            coordinates=vannes.coords,
            city="Vannes",
            receptions=["a-distance"],
        )
        # no match
        ServiceFactory(
            thematics=["choisir-un-metier--confirmer-son-choix-de-metier"],
            name="Super-aidants",
            coordinates=vannes.coords,
            city="Vannes",
        )
        ServiceFactory(
            thematics=[thematic],
            name="Super-aidants",
            coordinates=create_city_geispolsheim().coords,
            city="Geispolsheim",
        )
        Service.include_inactive.update_search_index()

        # No keyword search -- order: distance then pk, remote at the end
        assert list(
            self._search(
                loc=vannes,
                thematics=[thematic],
                reception="",
                keyword=None,
            )
        ) == [third_match, second_match, first_match_remote]

        # Keyword search -- order: distance + text search score (more weight on name than description) then pk
        assert list(
            self._search(
                loc=vannes,
                thematics=[thematic],
                reception="",
                keyword="Super-aidants",
            )
        ) == [first_match_remote, second_match, third_match]

    def test_mixed_search_city_only_returns_all_services(self):
        vannes = create_city_vannes()

        in_person = ServiceFactory(coordinates=vannes.coords, city="Vannes")
        remote = ServiceFactory(coordinates=vannes.coords, city="Vannes", receptions=["a-distance"])

        # Won’t be in the results
        ServiceFactory(coordinates=vannes.coords, city="Vannes", is_active=False)
        ServiceFactory(coordinates=create_city_geispolsheim().coords, city="Geispolsheim")
        ServiceFactory(coordinates=vannes.coords, city="")

        assert list(self._search(loc=vannes)) == [in_person, remote]

    def test_mixed_search_keyword_only_returns_all_services(self):
        vannes = create_city_vannes()

        service_vannes = ServiceFactory(coordinates=vannes.coords, city="Vannes", name="véhicule")
        service_geispolsheim = ServiceFactory(
            coordinates=create_city_geispolsheim().coords, city="Geispolsheim", structure__name="véhicule"
        )
        service_remote = ServiceFactory(
            coordinates=vannes.coords, city="Vannes", name="véhicule", receptions=["a-distance"]
        )
        service_no_coords = ServiceFactory()  # thematic value contains 'véhicule'

        # Won’t be in the results
        ServiceFactory(name="véhicule", is_active=False)

        Service.include_inactive.update_search_index()

        assert set(self._search(keyword="véhicule")) == {
            service_vannes,
            service_geispolsheim,
            service_remote,
            service_no_coords,
        }

    def test_filter_search_ranks_by_quality(self):
        lower_quality = ServiceFactory(score_qualite=0.2)
        better_quality = ServiceFactory(score_qualite=0.9)
        Service.include_inactive.update_search_index()

        assert list(self._search(thematics=[THEMATIC_VALUE])) == [better_quality, lower_quality]
