from unittest import mock
from urllib.parse import urlencode

import pytest
from data_inclusion.schema import v1 as data_inclusion_v1
from django.conf import settings
from django.contrib.gis.geos import Point
from django.test import override_settings
from django.urls import reverse, reverse_lazy
from itoutils.django.decoupage_administratif.models import Department
from itoutils.django.testing import assertSnapshotQueries
from pytest_django.asserts import assertContains, assertNotContains, assertQuerySetEqual

from itou.insertion.models import Service, ServiceSearch
from itou.insertion.search import THEMATIC_ALIASES
from itou.www.search_views.forms import ServiceSearchForm
from tests.cities.factories import create_city_geispolsheim, create_city_vannes
from tests.insertion.factories import (
    IN_PERSON_RECEPTION_VALUE,
    REMOTE_RECEPTION_VALUE,
    ServiceFactory,
)
from tests.users.factories import (
    EmployerFactory,
    ItouStaffFactory,
    JobSeekerFactory,
    LaborInspectorFactory,
    PrescriberFactory,
    random_user_kind_factory,
)
from tests.utils.htmx.testing import assertSoupEqual, update_page_with_htmx
from tests.utils.testing import PAGINATION_PAGE_ONE_MARKUP, parse_response_to_soup, pretty_indented


KEYWORD = "véhicule"

FUNDING_LABELS_FILTER_LABEL = "Financé par"


FUNDING_LABEL_SAVOIE = "Conseil départemental de la Savoie"
FUNDING_LABEL_ESSONNE = "Conseil départemental de l'Essonne"
FUNDING_LABEL_VIENNE = "Conseil départemental de la Vienne"


class TestSearchServices:
    URL = reverse_lazy("search:services_results")
    FIRST_RESULT_LINK = "#services-search-results > .c-box--results:first-child a"

    def test_home_anonymous(self, client, settings, snapshot):
        settings.PLATEFORME_ACCUEIL_BASE_URL = "https://plateforme.accueil.fr"
        response = client.get(reverse("search:services_home"))
        assertContains(
            response,
            'data-plateforme-accueil="https://plateforme.accueil.fr?host=localhost%3A8000&amp;no_forms=1"',
        )
        soup = parse_response_to_soup(response)
        [tabButton, tabContent] = soup.find_all(class_="active")
        assert list(tabButton.stripped_strings) == ["Un service d’insertion", "Service d’insertion"]
        assert tabContent.prettify() == snapshot

    def test_home_connected(self, client):
        client.force_login(EmployerFactory())
        with pytest.warns(RuntimeWarning, match="Access to 'search_home' while authenticated"):
            client.get(reverse("search:services_home"))

    @pytest.mark.parametrize("loc", ["foo-44", "department:99", "planet:1"])
    def test_invalid_query_parameters(self, client, loc):
        response = client.get(self.URL, {"loc": loc, "categories": ["foobar"]})
        assertContains(response, "Rechercher un service d'insertion")
        assertContains(response, "Sélectionnez un choix valide. Ce choix ne fait pas partie de ceux disponibles.")

    def test_results_html(self, snapshot, client):
        vannes = create_city_vannes()
        ServiceFactory(
            uid="dora-presentiel",
            name="dora-presentiel",
            structure__name="Une structure",
            source="dora",
            coordinates=vannes.coords,
            post_code="56000",
            city="Vannes",
            eligibility_zones=[],
            receptions=["en-presentiel", "a-distance"],
        )
        ServiceFactory(
            uid="autre-distanciel",
            name="autre-distanciel",
            structure__name="Une structure",
            source="soliguide",
            coordinates=vannes.coords,
            post_code="56000",
            city="Vannes",
            eligibility_zones=["france"],
            receptions=["a-distance"],
        )
        Service.include_inactive.update_search_index()

        response = client.get(
            self.URL,
            {
                "loc": vannes.slug,
                "keyword": KEYWORD,
                "use_keyword": "on",
                "reception": ServiceSearchForm.RECEPTION_ALL_VALUE,
            },
        )
        assertContains(response, "2 résultats")
        expected_title = f"Services d'insertion « {KEYWORD} » autour de {vannes} - La plateforme de l’inclusion"
        assertContains(response, f"<title>{expected_title}</title>", html=True, count=1)
        assert pretty_indented(parse_response_to_soup(response, selector="#services-search-results")) == snapshot()

    def test_results_mobilization_modes_for_dora_service_with_internal_link(self, client):
        """A DORA service linking back to our orientation form is mobilizable through the internal form."""
        vannes = create_city_vannes()
        service_uid = "dora-lien-interne"
        ServiceFactory(
            uid=service_uid,
            name=service_uid,
            internal_mobilization_link=True,
            contact_email="contact@email.fake",
            contact_phone="",
            coordinates=vannes.coords,
            post_code="56000",
            city="Vannes",
        )
        Service.include_inactive.update_search_index()

        response = client.get(self.URL, {"loc": vannes.slug, "keyword": KEYWORD, "use_keyword": "on"})

        badge = parse_response_to_soup(response, selector="#services-search-results").find("span", class_="bg-info")
        assert badge.get_text(strip=True) == "Mobilisation par\u202f: Formulaire | Email"

    def test_link_to_local_detail_page(self, client):
        vannes = create_city_vannes()
        service = ServiceFactory(coordinates=vannes.coords, city="Vannes")
        Service.include_inactive.update_search_index()

        response = client.get(
            self.URL,
            {
                "loc": vannes.slug,
                "keyword": KEYWORD,
                "use_keyword": "on",
            },
        )
        href = parse_response_to_soup(response, selector=self.FIRST_RESULT_LINK)["href"]
        assert href.startswith(reverse("insertion_views:service_detail", kwargs={"service_uid": service.uid}))
        assert "back_url=" in href
        assert "job_seeker_public_id" not in href

    def test_link_carries_job_seeker_for_authorized_prescriber(self, client):
        vannes = create_city_vannes()
        ServiceFactory(coordinates=vannes.coords, city="Vannes")
        Service.include_inactive.update_search_index()
        job_seeker = JobSeekerFactory()
        client.force_login(PrescriberFactory(membership__organization__authorized=True))

        response = client.get(
            self.URL,
            {
                "loc": vannes.slug,
                "keyword": KEYWORD,
                "use_keyword": "on",
                "job_seeker_public_id": job_seeker.public_id,
            },
        )
        href = parse_response_to_soup(response, selector=self.FIRST_RESULT_LINK)["href"]
        assert f"job_seeker_public_id={job_seeker.public_id}" in href
        assertContains(response, "Vous orientez actuellement")
        assertContains(response, "vers un service")

    def test_no_results(self, client):
        vannes = create_city_vannes()
        response = client.get(
            self.URL,
            {"loc": vannes.slug, "keyword": KEYWORD, "use_keyword": "on"},
        )
        assertContains(response, "Aucun résultat avec les filtres actuels.")

    @override_settings(PAGE_SIZE_SMALL=1)
    def test_pagination(self, client):
        vannes = create_city_vannes()
        ServiceFactory.create_batch(2, coordinates=vannes.coords, city="Vannes")
        Service.include_inactive.update_search_index()

        url = reverse("search:services_results", query={"loc": vannes.slug, "keyword": KEYWORD, "use_keyword": "on"})
        assertContains(client.get(url), PAGINATION_PAGE_ONE_MARKUP % (url + "&page=1"), html=True)

    def test_distance_filter(self, client):
        vannes = create_city_vannes()
        near = ServiceFactory(coordinates=vannes.coords, city="Vannes")
        # Auray is about 17 km away from Vannes.
        far = ServiceFactory(coordinates=Point(-2.9819, 47.6679), city="Auray")

        response = client.get(self.URL, {"loc": vannes.slug})
        assertContains(response, "Distance (10 km)")
        assertQuerySetEqual(response.context["results"], [near])

        response = client.get(self.URL, {"loc": vannes.slug, "distance": "25"})
        assertContains(response, "Distance (25 km)")
        assertQuerySetEqual(response.context["results"], [near, far])

    def test_distance_filter_only_for_city(self, client):
        vannes = create_city_vannes()

        assertContains(client.get(self.URL, {"loc": vannes.slug}), 'name="distance"')
        assertNotContains(client.get(self.URL, {"loc": "department:56"}), 'name="distance"')

    def test_reception_filter_labels(self, client):
        response = client.get(self.URL, {"loc": create_city_vannes().slug})

        for label in ["Modes d&#x27;accueil", "Sur place", "À distance", "Les deux"]:
            assertContains(response, label)

    def test_htmx_reload_for_filters(self, client, htmx_client):
        vannes = create_city_vannes()
        ServiceFactory(coordinates=vannes.coords, city="Vannes")
        ServiceFactory(
            coordinates=vannes.coords, city="Vannes", eligibility_zones=["france"], receptions=["a-distance"]
        )
        Service.include_inactive.update_search_index()

        simulated_page = parse_response_to_soup(
            client.get(
                self.URL,
                {"loc": vannes.slug, "keyword": KEYWORD, "use_keyword": "on", "reception": IN_PERSON_RECEPTION_VALUE},
            )
        )
        [checkbox] = simulated_page.find_all(
            "input", attrs={"type": "checkbox", "name": "categories", "value": data_inclusion_v1.Categorie.MOBILITE}
        )
        checkbox["checked"] = ""
        [radio_input] = simulated_page.find_all(
            "input", attrs={"type": "radio", "name": "reception", "value": REMOTE_RECEPTION_VALUE}
        )
        radio_input["checked"] = ""
        [radio_input] = simulated_page.find_all(
            "input", attrs={"type": "radio", "name": "reception", "value": IN_PERSON_RECEPTION_VALUE}
        )
        del radio_input.attrs["checked"]
        update_page_with_htmx(
            simulated_page,
            f"form[hx-get='{self.URL}']",
            htmx_client.get(
                self.URL,
                {
                    "loc": vannes.slug,
                    "keyword": KEYWORD,
                    "use_keyword": "on",
                    "categories": [data_inclusion_v1.Categorie.MOBILITE],
                    "reception": REMOTE_RECEPTION_VALUE,
                },
            ),
        )

        fresh_page = parse_response_to_soup(
            client.get(
                self.URL,
                {
                    "loc": vannes.slug,
                    "keyword": KEYWORD,
                    "use_keyword": "on",
                    "categories": [data_inclusion_v1.Categorie.MOBILITE],
                    "reception": REMOTE_RECEPTION_VALUE,
                },
            )
        )
        assertSoupEqual(simulated_page, fresh_page)

    def test_no_error_when_special_chars_in_uid(self, client):
        vannes = create_city_vannes()
        service = ServiceFactory(
            coordinates=vannes.coords, city="Vannes", uid="fredo--97416_13643-activités / ateliers"
        )  # real case
        Service.include_inactive.update_search_index()

        response = client.get(self.URL, {"loc": vannes.slug, "keyword": KEYWORD, "use_keyword": "on"})
        assertContains(response, reverse("insertion_views:service_detail", kwargs={"service_uid": service.uid}))

    def test_categories_filter(self, client):
        vannes = create_city_vannes()
        thematic_metier = "choisir-un-metier--confirmer-son-choix-de-metier"
        service_mobilite = ServiceFactory(coordinates=vannes.coords, city="Vannes")
        service_metier = ServiceFactory(
            coordinates=vannes.coords,
            city="Vannes",
            name="Explorer les métiers autour du " + KEYWORD,
            thematics=[thematic_metier],
        )
        Service.include_inactive.update_search_index()

        response = client.get(
            self.URL,
            {
                "loc": vannes.slug,
                "keyword": KEYWORD,
                "use_keyword": "on",
                "categories": [data_inclusion_v1.Categorie.MOBILITE],
            },
        )
        assertQuerySetEqual(response.context["results"], [service_mobilite])

        response = client.get(
            self.URL,
            {
                "loc": vannes.slug,
                "keyword": KEYWORD,
                "use_keyword": "on",
                "categories": [data_inclusion_v1.Categorie.MOBILITE, data_inclusion_v1.Categorie.CHOISIR_UN_METIER],
            },
        )
        assertQuerySetEqual(response.context["results"], [service_mobilite, service_metier])

        # No category means all categories
        response = client.get(self.URL, {"loc": vannes.slug, "keyword": KEYWORD, "use_keyword": "on"})
        assertQuerySetEqual(response.context["results"], [service_mobilite, service_metier], ordered=False)

    def test_funding_labels_filter(self, client, snapshot):
        FUNDING_LABEL_FILTER = "#services-funding-labels-filter"
        vannes = create_city_vannes()

        unfunded = ServiceFactory(coordinates=vannes.coords, city="Vannes", funding_labels=[])
        Service.include_inactive.update_search_index()
        params = {"loc": vannes.slug, "keyword": KEYWORD, "use_keyword": "on"}
        response = client.get(self.URL, params)
        assertContains(response, "1 résultat")
        assertNotContains(response, FUNDING_LABELS_FILTER_LABEL)

        savoie_service = ServiceFactory(
            coordinates=vannes.coords, city="Vannes", funding_labels=[FUNDING_LABEL_SAVOIE]
        )
        savoie_essonne_service = ServiceFactory(
            coordinates=vannes.coords,
            city="Vannes",
            funding_labels=[FUNDING_LABEL_SAVOIE, FUNDING_LABEL_ESSONNE],
        )
        # Must not be part of the results (remote only).
        remote = ServiceFactory(
            coordinates=vannes.coords,
            city="Vannes",
            eligibility_zones=["france"],
            funding_labels=[FUNDING_LABEL_VIENNE],
            receptions=["a-distance"],
        )
        Service.include_inactive.update_search_index()

        def available_choices(response):
            soup = parse_response_to_soup(response, selector=FUNDING_LABEL_FILTER)
            return {
                checkbox["value"]: "checked" in checkbox.attrs
                for checkbox in soup.find_all("input", attrs={"type": "checkbox", "name": "funding_labels"})
            }

        response = client.get(self.URL, params)
        assertContains(response, "3 résultats")
        assertContains(response, FUNDING_LABELS_FILTER_LABEL)
        assert available_choices(response) == {FUNDING_LABEL_ESSONNE: False, FUNDING_LABEL_SAVOIE: False}

        with assertSnapshotQueries(snapshot(name="SQL queries")):
            response = client.get(self.URL, params | {"funding_labels": [FUNDING_LABEL_ESSONNE]})
        assertContains(response, "1 résultat")
        assertContains(response, savoie_essonne_service.name)
        assertNotContains(response, unfunded.name)
        # Other labels remain available.
        assert available_choices(response) == {FUNDING_LABEL_ESSONNE: True, FUNDING_LABEL_SAVOIE: False}

        response = client.get(self.URL, params | {"funding_labels": [FUNDING_LABEL_ESSONNE, FUNDING_LABEL_SAVOIE]})
        assertContains(response, "2 résultats")
        assertContains(response, savoie_service.name)
        assertContains(response, savoie_essonne_service.name)

        response = client.get(
            self.URL,
            params | {"reception": ServiceSearchForm.RECEPTION_ALL_VALUE, "funding_labels": [FUNDING_LABEL_VIENNE]},
        )
        assertContains(response, "1 résultat")
        assertContains(response, remote.name)
        assert available_choices(response) == {
            FUNDING_LABEL_ESSONNE: False,
            FUNDING_LABEL_SAVOIE: False,
            FUNDING_LABEL_VIENNE: True,
        }

        response = client.get(self.URL, params | {"funding_labels": ["unknown"]})
        assertContains(response, "3 résultats")
        assert available_choices(response) == {FUNDING_LABEL_ESSONNE: False, FUNDING_LABEL_SAVOIE: False}

    def test_htmx_reload_funding_labels_filter(self, client, htmx_client):
        vannes = create_city_vannes()
        ServiceFactory(coordinates=vannes.coords, city="Vannes")
        ServiceFactory(
            coordinates=vannes.coords,
            city="Vannes",
            eligibility_zones=["france"],
            funding_labels=[FUNDING_LABEL_VIENNE],
            receptions=["a-distance"],
        )
        Service.include_inactive.update_search_index()

        params = {"loc": vannes.slug, "keyword": KEYWORD, "use_keyword": "on"}
        simulated_page = parse_response_to_soup(
            client.get(self.URL, params | {"reception": IN_PERSON_RECEPTION_VALUE})
        )
        assert simulated_page.find("input", attrs={"name": "funding_labels"}) is None
        [radio_input] = simulated_page.find_all(
            "input", attrs={"type": "radio", "name": "reception", "value": REMOTE_RECEPTION_VALUE}
        )
        radio_input["checked"] = ""
        [radio_input] = simulated_page.find_all(
            "input", attrs={"type": "radio", "name": "reception", "value": IN_PERSON_RECEPTION_VALUE}
        )
        del radio_input.attrs["checked"]
        update_page_with_htmx(
            simulated_page,
            f"form[hx-get='{self.URL}']",
            htmx_client.get(self.URL, params | {"reception": REMOTE_RECEPTION_VALUE}),
        )

        fresh_page = parse_response_to_soup(client.get(self.URL, params | {"reception": REMOTE_RECEPTION_VALUE}))
        assert fresh_page.find("input", attrs={"name": "funding_labels"}) is not None
        assertSoupEqual(simulated_page, fresh_page)

    def test_selected_funding_labels_absent_from_results_are_ignored(self, client):
        vannes = create_city_vannes()
        unfunded = ServiceFactory(coordinates=vannes.coords, city="Vannes")
        ServiceFactory(
            coordinates=vannes.coords,
            city="Vannes",
            eligibility_zones=["france"],
            funding_labels=[FUNDING_LABEL_VIENNE],
            receptions=["a-distance"],
        )
        Service.include_inactive.update_search_index()
        params = {"loc": vannes.slug, "keyword": KEYWORD, "use_keyword": "on", "reception": IN_PERSON_RECEPTION_VALUE}

        # The remote service is not part of (in person) results so the funding
        # label selected beforehand must not hide all the results.
        response = client.get(self.URL, params | {"funding_labels": [FUNDING_LABEL_VIENNE]})
        assertContains(response, "1 résultat")
        assertContains(response, unfunded.name)
        assertNotContains(response, FUNDING_LABELS_FILTER_LABEL)

        # Selected labels still appearing in the results remain applied.
        savoie_service = ServiceFactory(
            coordinates=vannes.coords, city="Vannes", funding_labels=[FUNDING_LABEL_SAVOIE]
        )
        Service.include_inactive.update_search_index()
        response = client.get(self.URL, params | {"funding_labels": [FUNDING_LABEL_SAVOIE, FUNDING_LABEL_VIENNE]})
        assertContains(response, "1 résultat")
        assertContains(response, FUNDING_LABELS_FILTER_LABEL)
        assertContains(response, savoie_service.name)
        assertNotContains(response, unfunded.name)
        soup = parse_response_to_soup(response, selector="#services-funding-labels-filter")
        [checkbox] = soup.find_all("input", attrs={"type": "checkbox", "name": "funding_labels"})
        assert checkbox["value"] == FUNDING_LABEL_SAVOIE
        assert "checked" in checkbox.attrs

    def test_htmx_funding_labels_filter_not_swapped_when_only_funding_labels_change(self, client, htmx_client):
        FUNDING_LABEL_FILTER = "#services-funding-labels-filter"
        vannes = create_city_vannes()
        ServiceFactory(coordinates=vannes.coords, city="Vannes", funding_labels=[FUNDING_LABEL_VIENNE])
        Service.include_inactive.update_search_index()
        params = {"loc": vannes.slug, "keyword": KEYWORD, "use_keyword": "on", "reception": IN_PERSON_RECEPTION_VALUE}

        def get(current_params, params):
            current_url = f"http://testserver{self.URL}?{urlencode(current_params, doseq=True)}"
            return htmx_client.get(self.URL, params, headers={"HX-Current-URL": current_url})

        # Otherwise, the dropdown would be closed everytime the user (un)selects something.
        response = get(params, params | {"funding_labels": [FUNDING_LABEL_VIENNE]})
        assertContains(response, "1 résultat")
        assertNotContains(response, FUNDING_LABEL_FILTER[1:])
        response = get(params | {"funding_labels": [FUNDING_LABEL_VIENNE]}, params | {"page": "1"})
        assertNotContains(response, FUNDING_LABEL_FILTER[1:])

        response = get(params, params | {"reception": REMOTE_RECEPTION_VALUE})
        assertContains(response, FUNDING_LABEL_FILTER[1:])
        response = get({"loc": vannes.slug}, params)
        assertContains(response, FUNDING_LABEL_FILTER[1:])
        response = htmx_client.get(self.URL, params)  # No HX-Current-URL header.
        assertContains(response, FUNDING_LABEL_FILTER[1:])

    def test_htmx_funding_labels_filter_not_swapped_on_first_change(self, htmx_client):
        vannes = create_city_vannes()
        ServiceFactory(coordinates=vannes.coords, city="Vannes", funding_labels=[FUNDING_LABEL_VIENNE])
        params = {
            "loc": vannes.slug,
            "distance": "10",
            "reception": IN_PERSON_RECEPTION_VALUE,
            "funding_labels": [FUNDING_LABEL_VIENNE],
            "no_suggestion": "on",
        }

        response = htmx_client.get(
            self.URL,
            params,
            headers={"HX-Current-URL": reverse("search:services_results", query={"loc": vannes.slug})},
        )

        assertContains(response, "1 résultat")
        assertNotContains(response, "services-funding-labels-filter")
        assertContains(htmx_client.get(self.URL, params), "services-funding-labels-filter")

    def test_search_city_only(self, client):
        vannes = create_city_vannes()
        in_person = ServiceFactory(coordinates=vannes.coords, city="Vannes")
        remote = ServiceFactory(coordinates=vannes.coords, city="Vannes", receptions=["a-distance"])
        ServiceFactory()
        Service.include_inactive.update_search_index()

        params = {"loc": vannes.slug}
        response = client.get(self.URL, params)
        assertQuerySetEqual(response.context["results"], [in_person])

        # Other filters work
        params = {"loc": vannes.slug, "reception": "tous"}
        response = client.get(self.URL, params)
        assertQuerySetEqual(response.context["results"], [in_person, remote])

    def test_search_area(self, client):
        Department.objects.create(code="56", name="Morbihan", region="53")
        vannes = create_city_vannes()
        far_in_area = ServiceFactory(
            coordinates=create_city_geispolsheim().coords,
            post_code="56000",
            city="Vannes",
            insee_city=vannes,
            name=KEYWORD,
        )
        ServiceFactory(coordinates=vannes.coords, city="Vannes", name=KEYWORD)
        Service.include_inactive.update_search_index()

        response = client.get(self.URL, {"loc": "department:56", "keyword": KEYWORD, "use_keyword": "on"})
        assertQuerySetEqual(response.context["results"], [far_in_area])
        assertContains(response, f"«\N{NO-BREAK SPACE}{KEYWORD}\N{NO-BREAK SPACE}» autour de Morbihan (56)")
        assertContains(response, '<option value="department:56" selected>Morbihan (département)</option>', html=True)
        assertContains(response, '<address class="m-0">56000 Vannes</address>', html=True)
        assertNotContains(response, "de votre lieu de recherche")

    def test_search_keyword_only(self, client):
        vannes = create_city_vannes()
        thematic_metier = "choisir-un-metier--confirmer-son-choix-de-metier"

        in_person = ServiceFactory(coordinates=vannes.coords, city="Vannes", name=KEYWORD)
        remote = ServiceFactory(
            coordinates=vannes.coords, city="Vannes", structure__name=KEYWORD, receptions=["a-distance"]
        )
        no_coords = ServiceFactory(city="", coordinates=None)  # thematic value contains KEYWORD
        ServiceFactory(thematics=[thematic_metier])
        Service.include_inactive.update_search_index()

        params = {"keyword": KEYWORD, "use_keyword": "on"}
        response = client.get(self.URL, params)
        assertQuerySetEqual(response.context["results"], [in_person, no_coords])

        # Other filters work
        params = {"keyword": KEYWORD, "use_keyword": "on", "reception": "tous"}
        response = client.get(self.URL, params)
        assertQuerySetEqual(response.context["results"], [in_person, remote, no_coords])

    @pytest.mark.parametrize(
        "data,expected,unexpected",
        [
            (
                {"loc": "vannes-56", "keyword": "formation", "use_keyword": "on"},
                ["1 résultat", "Service de formation de Vannes"],
                ["Veuillez renseigner une localisation et/ou un mot-clé.", "Service de mobilité"],
            ),
            (
                {"loc": "vannes-56", "keyword": "formation"},
                ["1 résultat", "Service de formation de Vannes"],
                ["Veuillez renseigner une localisation et/ou un mot-clé.", "Service de mobilité"],
            ),
            (
                {"loc": "", "keyword": "formation"},
                ["1 résultat", "Service de formation de Vannes"],
                ["Veuillez renseigner une localisation et/ou un mot-clé.", "Service de mobilité"],
            ),
            (
                {"loc": "", "keyword": "formation", "use_keyword": "on"},
                ["1 résultat", "Service de formation de Vannes"],
                ["Veuillez renseigner une localisation et/ou un mot-clé.", "Service de mobilité"],
            ),
            (
                {
                    "loc": "",
                    "keyword": "formation",
                    "thematics": ["se-former--trouver-sa-formation"],
                },
                ["1 résultat", "Service de formation de Vannes"],
                ["Veuillez renseigner une localisation et/ou un mot-clé.", "Service de mobilité"],
            ),
            (
                {
                    "loc": "",
                    "keyword": "formation",
                    "use_keyword": "on",
                    "thematics": ["se-former--trouver-sa-formation"],
                },
                ["1 résultat", "Service de formation de Vannes"],
                ["Veuillez renseigner une localisation et/ou un mot-clé.", "Service de mobilité"],
            ),
            (
                {
                    "loc": "vannes-56",
                    "keyword": "formation",
                    "thematics": ["se-former--trouver-sa-formation"],
                },
                ["1 résultat", "Service de formation de Vannes"],
                ["Veuillez renseigner une localisation et/ou un mot-clé.", "Service de mobilité"],
            ),
        ],
        ids=[
            "with_use_keyword",
            "no_use_keyword",
            "no_loc_no_use_keyword",
            "no_loc_with_use_keyword",
            "no_loc_no_use_keyword_thematics",
            "no_loc_with_use_keyword_thematics",
            "no_use_keyword_thematics",
        ],
    )
    def test_search_use_keyword_or_thematics(self, client, data, expected, unexpected):
        vannes = create_city_vannes()
        thematic_formation = "se-former--trouver-sa-formation"

        ServiceFactory(
            coordinates=vannes.coords,
            city="Vannes",
            name="Service de formation de Vannes",
            thematics=[thematic_formation],
        )
        ServiceFactory(
            coordinates=vannes.coords, city="Vannes", structure__name="Structure mobile", name="Service de mobilité"
        )
        Service.include_inactive.update_search_index()

        response = client.get(self.URL, data)
        [assertContains(response, item) for item in expected]
        [assertNotContains(response, item) for item in unexpected]

    def test_search_without_loc_nor_keyword(self, client):
        response = client.get(self.URL, {"loc": "", "keyword": ""})

        assertContains(response, "Veuillez renseigner une localisation et/ou un mot-clé.")

    def test_search_thematics_with_categories_filter(self, client):
        service = ServiceFactory()
        Service.include_inactive.update_search_index()

        # All categories are available since we do not check any of the suggested ones.
        response = client.get(self.URL, {"keyword": KEYWORD, "use_keyword": "on"})
        assertQuerySetEqual(response.context["results"], [service])
        categories_filter = parse_response_to_soup(response).find_all("input", attrs={"name": "categories"})
        assert len(categories_filter) == len(data_inclusion_v1.Categorie)

        # Only the categories matching the checked suggested thematics are available.
        response = client.get(
            self.URL, {"keyword": KEYWORD, "use_keyword": "on", "thematics": ["mobilite--acceder-a-un-vehicule"]}
        )
        assertQuerySetEqual(response.context["results"], [service])
        categories_filter = parse_response_to_soup(response).find_all("input", attrs={"name": "categories"})
        assert len(categories_filter) == 1

    def test_search_ignores_categories_filter_not_matching_thematics(self, client):
        service = ServiceFactory()
        Service.include_inactive.update_search_index()

        response = client.get(
            self.URL,
            {
                "keyword": KEYWORD,
                "use_keyword": "on",
                "thematics": ["mobilite--acceder-a-un-vehicule"],
                "categories": ["sante"],
            },
        )

        assertQuerySetEqual(response.context["results"], [service])

    def test_search_ignores_thematics_not_suggested_for_keyword(self, client):
        service = ServiceFactory(name="Logement")
        Service.include_inactive.update_search_index()

        response = client.get(
            self.URL, {"keyword": "logement", "use_keyword": "on", "thematics": ["mobilite--acceder-a-un-vehicule"]}
        )

        assertQuerySetEqual(response.context["results"], [service])

    def test_reset_filters_link_keeps_thematics(self, client):
        response = client.get(
            self.URL,
            {
                "keyword": KEYWORD,
                "thematics": ["mobilite--acceder-a-un-vehicule"],
                "categories": ["mobilite"],
                "reception": "tous",
            },
        )

        link = parse_response_to_soup(response, "a[aria-label='Réinitialiser les filtres actifs']")
        assert link["href"] == "?keyword=v%C3%A9hicule&thematics=mobilite--acceder-a-un-vehicule"

    def test_search_no_suggestion(self, client):
        ServiceFactory(name="Service de formation")
        Service.include_inactive.update_search_index()

        response = client.get(self.URL, {"keyword": "formation"})
        assertContains(response, "Service de formation")
        assertContains(response, "Recherche par mot-clé")

        response = client.get(self.URL, {"keyword": "formation", "no_suggestion": "on"})
        assertContains(response, "Service de formation")
        assertNotContains(response, "Recherche par mot-clé")

    @pytest.mark.parametrize("keyword", [KEYWORD, "fle"], ids=["keyword_long_enoug", "short_keyword_matches_synonym"])
    def test_search_keyword_dropdown_htmx(self, client, htmx_client, keyword):
        """
        Check that the dropdown is identical after HTMX and after a full load.
        The rest of the page (results, reset link…) is not necessarily equal, as only the dropdown is refreshed.
        """
        dropdown_url = reverse("search:services_dropdown")

        simulated_page = parse_response_to_soup(client.get(self.URL))
        keyword_input = simulated_page.find("input", attrs={"name": "keyword"})
        keyword_input["value"] = keyword

        update_page_with_htmx(
            simulated_page,
            f"input[hx-get='{dropdown_url}']",
            htmx_client.get(dropdown_url, {"keyword": keyword}),
        )
        fresh_page = parse_response_to_soup(client.get(self.URL, {"keyword": keyword}))

        # This is done by js
        dropown_menu = fresh_page.find("div", {"id": "keyword-dropdown"})
        dropown_menu["class"] += ["show"]

        assertSoupEqual(
            simulated_page.find("div", {"class": "dropdown w-100"}),
            fresh_page.find("div", {"class": "dropdown w-100"}),
        )


class TestSearchServicesDropdown:
    def get_url(self, data=None):
        return reverse("search:services_dropdown", query=data or {})

    @pytest.mark.parametrize("is_htmx", [True, False])
    @pytest.mark.parametrize("is_logged_in", [True, False])
    def test_access(self, client, is_htmx, is_logged_in):
        headers = {"HX-Request": "true"} if is_htmx else {}
        if is_logged_in:
            client.force_login(random_user_kind_factory())

        response = client.get(self.get_url(), headers=headers)
        assert response.status_code == 200 if is_htmx else 403

    @pytest.mark.parametrize(
        "keyword",
        ["", "a", "abc", "abcd", "fle"],
        ids=["0 char hidden", "1 char hidden", "3 chars hidden", "4 chars displayed", "3 chars match displayed"],
    )
    def test_display(self, client, keyword, snapshot):
        headers = {"HX-Request": "true"}
        response = client.get(self.get_url(data={"keyword": keyword}), headers=headers)

        content = parse_response_to_soup(response, "#keyword-dropdown")
        assert pretty_indented(content) == snapshot

    @pytest.mark.parametrize(
        "keyword,expected",
        [
            ('<a href="https://evil.com">evil</a>', "&lt;a href=&quot;https://evil.com&quot;&gt;"),
            ("<h1>Titre</h1>", "&lt;h1&gt;Titre&lt;/h1&gt;"),
        ],
    )
    def test_prevent_html_injection(self, client, keyword, expected):
        headers = {"HX-Request": "true"}
        response = client.get(self.get_url(data={"keyword": keyword}), headers=headers)

        assertContains(response, expected)
        assertNotContains(response, keyword)

    def test_no_suggestion(self, client):
        headers = {"HX-Request": "true"}
        hidden_input = '<input type="hidden" name="no_suggestion" value="on">'

        response = client.get(self.get_url(data={"keyword": "abcd"}), headers=headers)
        assertContains(response, "Recherche par mot-clé")
        assertNotContains(response, hidden_input)

        response = client.get(self.get_url(data={"keyword": "abcd", "no_suggestion": "on"}), headers=headers)
        assertNotContains(response, "Recherche par mot-clé")
        assertContains(response, hidden_input)
        assertContains(response, 'class="dropdown-menu d-none"')

    def test_display_5_categories_at_most(self, client):
        headers = {"HX-Request": "true"}
        aliases = {f"aide{i}--sous-aide{i}": ("aide",) for i in range(1, 7)}
        thematics_by_category = [(f"Aide {i}", [(f"aide{i}--sous-aide{i}", f"Sous-aide {i}")]) for i in range(1, 7)]

        with (
            mock.patch.dict(THEMATIC_ALIASES, aliases, clear=True),
            mock.patch.object(ServiceSearchForm, "THEMATICS_BY_CATEGORY", thematics_by_category),
        ):
            response = client.get(self.get_url(data={"keyword": "aide"}), headers=headers)

        for i in range(1, 6):
            assertContains(response, f"aide{i}--")
        assertNotContains(response, "aide6--")


class TestServiceSearchTracking:
    URL = reverse_lazy("search:services_results")

    @override_settings(PAGE_SIZE_SMALL=1)
    @pytest.mark.parametrize(
        "loc,loc_kind,loc_code",
        [
            pytest.param("department:56", "department", "56", id="department"),
            pytest.param("vannes-56", "city", "56260", id="city"),
        ],
    )
    def test_records_search(self, client, mocker, loc, loc_kind, loc_code):
        Department.objects.create(code="56", name="Morbihan", region="53")
        vannes = create_city_vannes()
        ServiceFactory.create_batch(
            2,
            coordinates=vannes.coords,
            city="Vannes",
            insee_city=vannes,
            name=KEYWORD,
            funding_labels=[FUNDING_LABEL_SAVOIE],
        )
        Service.include_inactive.update_search_index()

        response = client.get(
            self.URL,
            {
                "loc": loc,
                "keyword": KEYWORD,
                "use_keyword": "on",
                "thematics": ["mobilite--acceder-a-un-vehicule"],
                "categories": ["mobilite"],
                "reception": "tous",
                "funding_labels": [FUNDING_LABEL_SAVOIE, FUNDING_LABEL_VIENNE],
                "page": 2,
            },
        )

        assert ServiceSearch.objects.values().get() == {
            "id": mocker.ANY,
            "visit_id": mocker.ANY,
            "user_id": None,
            "prescriber_organization_id": None,
            "company_id": None,
            "job_seeker_id": None,
            "loc_kind": loc_kind,
            "loc_code": loc_code,
            "keyword": KEYWORD,
            "categories": ["mobilite"],
            "thematics": ["mobilite--acceder-a-un-vehicule"],
            "reception": "tous",
            "services": [],
            "funding_labels": [FUNDING_LABEL_SAVOIE],
            "page": 2,
            "num_results": 2,
            "result_uids": [response.context["results"][0].uid],
            "query_string": response.request["QUERY_STRING"],
            "no_suggestion": False,
            "created_at": mocker.ANY,
        }

    @pytest.mark.parametrize(
        "user_factory",
        [pytest.param(PrescriberFactory, id="prescriber"), pytest.param(EmployerFactory, id="employer")],
    )
    def test_records_user_context(self, client, user_factory):
        user = user_factory()
        job_seeker = JobSeekerFactory()
        client.force_login(user)

        client.get(self.URL, {"keyword": KEYWORD, "job_seeker_public_id": job_seeker.public_id})

        search = ServiceSearch.objects.get()
        assert search.user == user
        assert search.prescriber_organization == user.prescriberorganization_set.first()
        assert search.company == user.company_set.first()
        assert search.job_seeker == job_seeker

    @pytest.mark.parametrize(
        "params,loc_kind,loc_code,keyword",
        [
            pytest.param({"loc": "vannes-56"}, "city", "56260", "", id="without_keyword"),
            pytest.param({"keyword": KEYWORD}, "", "", KEYWORD, id="without_loc"),
        ],
    )
    def test_records_search_without_results(self, client, params, loc_kind, loc_code, keyword):
        create_city_vannes()

        client.get(self.URL, params)

        search = ServiceSearch.objects.get()
        assert search.loc_kind == loc_kind
        assert search.loc_code == loc_code
        assert search.keyword == keyword
        assert search.num_results == 0
        assert search.result_uids == []

    def test_records_no_suggestion(self, client):
        client.get(self.URL, {"keyword": KEYWORD, "no_suggestion": "on"})

        assert ServiceSearch.objects.get().no_suggestion is True

    def test_visit_id_is_kept_across_searches_and_login(self, client):
        client.get(self.URL, {"keyword": KEYWORD})
        client.force_login(PrescriberFactory())
        client.get(self.URL, {"keyword": "autre"})

        first, second = ServiceSearch.objects.order_by("pk")
        assert first.visit_id == second.visit_id
        assert first.user is None
        assert second.user is not None

    @pytest.mark.parametrize("params", [{}, {"loc": "department:99"}])
    def test_invalid_search_is_not_recorded(self, client, params):
        client.get(self.URL, params)

        assert not ServiceSearch.objects.exists()

    def test_robot_search_is_not_recorded(self, client):
        client.get(
            self.URL,
            {"keyword": KEYWORD},
            headers={"user-agent": "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"},
        )

        assert not ServiceSearch.objects.exists()
        assert settings.SESSION_COOKIE_NAME not in client.cookies

    def test_head_search_is_not_recorded(self, client):
        client.head(self.URL, {"keyword": KEYWORD})

        assert not ServiceSearch.objects.exists()

    @pytest.mark.parametrize("user_factory", [ItouStaffFactory, LaborInspectorFactory])
    def test_staff_and_labor_inspector_search_is_not_recorded(self, client, user_factory):
        client.force_login(user_factory())

        client.get(self.URL, {"keyword": KEYWORD})

        assert not ServiceSearch.objects.exists()
