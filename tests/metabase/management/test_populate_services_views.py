import datetime

import pytest
from django.core import management
from django.db import connection
from django.test import override_settings
from freezegun import freeze_time
from itoutils.django.testing import assertSnapshotQueries

from itou.metabase.tables import services_views
from itou.utils.db import dictfetchall
from tests.insertion.factories import ServiceSearchFactory, ServiceViewFactory
from tests.prescribers.factories import PrescriberMembershipFactory


@freeze_time("2023-02-02")
@override_settings(PAGE_SIZE_SMALL=10)
@pytest.mark.django_db(transaction=True)
def test_populate_services_views(snapshot):
    prescriber_membership = PrescriberMembershipFactory()
    search = ServiceSearchFactory(page=2, result_uids=["dora--1", "dora--2"])

    anonymous_view = ServiceViewFactory(origin="external", referer_host="dora.inclusion.gouv.fr")
    prescriber_view = ServiceViewFactory(
        user=prescriber_membership.user,
        prescriber_organization=prescriber_membership.organization,
        search=search,
        service_uid="dora--2",
        origin="search",
    )

    with assertSnapshotQueries(snapshot):
        management.call_command("populate_metabase_emplois", mode="services_views")

    with connection.cursor() as cursor:
        cursor.execute(f"SELECT * FROM {services_views.TABLE.name} ORDER BY id")
        rows = dictfetchall(cursor)

    assert rows == [
        {
            "id": anonymous_view.pk,
            "date": anonymous_view.created_at,
            "visit_id": anonymous_view.visit_id,
            "user_kind": "emplois_anonymous",
            "user_id": None,
            "user_prescriber_organization_id": None,
            "user_company_id": None,
            "service_uid": anonymous_view.service_uid,
            "search_id": None,
            "search_rank": None,
            "origin": "external",
            "referer_host": "dora.inclusion.gouv.fr",
            "date_mise_à_jour_metabase": datetime.date(2023, 2, 2),
        },
        {
            "id": prescriber_view.pk,
            "date": prescriber_view.created_at,
            "visit_id": prescriber_view.visit_id,
            "user_kind": "emplois_prescriber",
            "user_id": prescriber_membership.user_id,
            "user_prescriber_organization_id": prescriber_membership.organization_id,
            "user_company_id": None,
            "service_uid": prescriber_view.service_uid,
            "search_id": search.pk,
            "search_rank": 12,
            "origin": "search",
            "referer_host": "",
            "date_mise_à_jour_metabase": datetime.date(2023, 2, 2),
        },
    ]
