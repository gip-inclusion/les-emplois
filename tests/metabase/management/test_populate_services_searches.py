import datetime

import pytest
from django.core import management
from django.db import connection
from freezegun import freeze_time
from itoutils.django.testing import assertSnapshotQueries

from itou.metabase.tables import services_searches
from itou.utils.db import dictfetchall
from tests.insertion.factories import ServiceSearchFactory
from tests.prescribers.factories import PrescriberMembershipFactory
from tests.users.factories import JobSeekerFactory


@freeze_time("2023-02-02")
@pytest.mark.django_db(transaction=True)
def test_populate_services_searches(snapshot):
    prescriber_membership = PrescriberMembershipFactory()
    job_seeker = JobSeekerFactory()

    anonymous_search = ServiceSearchFactory()
    prescriber_search = ServiceSearchFactory(
        user=prescriber_membership.user,
        prescriber_organization=prescriber_membership.organization,
        job_seeker=job_seeker,
        loc_kind="city",
        loc_code="56260",
        keyword="permis",
        categories=["mobilite"],
        thematics=["mobilite--preparer-un-permis"],
        reception="en-presentiel",
        services=["aide-financiere"],
        funding_labels=["france-travail"],
        page=2,
        num_results=12,
        result_uids=["dora--1", "dora--2"],
        no_suggestion=True,
        distance=25,
        publics=["femmes"],
        fees=["gratuit"],
        sources=["dora"],
    )

    with assertSnapshotQueries(snapshot):
        management.call_command("populate_metabase_emplois", mode="services_searches")

    with connection.cursor() as cursor:
        cursor.execute(f"SELECT * FROM {services_searches.TABLE.name} ORDER BY id")
        rows = dictfetchall(cursor)

    assert rows == [
        {
            "id": anonymous_search.pk,
            "date": anonymous_search.created_at,
            "visit_id": anonymous_search.visit_id,
            "user_kind": "emplois_anonymous",
            "user_id": None,
            "user_prescriber_organization_id": None,
            "user_company_id": None,
            "beneficiary_id": None,
            "loc_kind": "",
            "loc_code": "",
            "keyword": "",
            "categories": [],
            "thematics": [],
            "reception": "",
            "services": [],
            "funding_labels": [],
            "page": 1,
            "num_results": 0,
            "result_uids": [],
            "no_suggestion": False,
            "distance": None,
            "publics": [],
            "fees": [],
            "sources": [],
            "date_mise_à_jour_metabase": datetime.date(2023, 2, 2),
        },
        {
            "id": prescriber_search.pk,
            "date": prescriber_search.created_at,
            "visit_id": prescriber_search.visit_id,
            "user_kind": "emplois_prescriber",
            "user_id": prescriber_membership.user_id,
            "user_prescriber_organization_id": prescriber_membership.organization_id,
            "user_company_id": None,
            "beneficiary_id": job_seeker.pk,
            "loc_kind": "city",
            "loc_code": "56260",
            "keyword": "permis",
            "categories": ["mobilite"],
            "thematics": ["mobilite--preparer-un-permis"],
            "reception": "en-presentiel",
            "services": ["aide-financiere"],
            "funding_labels": ["france-travail"],
            "page": 2,
            "num_results": 12,
            "result_uids": ["dora--1", "dora--2"],
            "no_suggestion": True,
            "distance": 25,
            "publics": ["femmes"],
            "fees": ["gratuit"],
            "sources": ["dora"],
            "date_mise_à_jour_metabase": datetime.date(2023, 2, 2),
        },
    ]
