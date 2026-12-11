from dateutil.relativedelta import relativedelta
from django.core.management import call_command
from django.utils import timezone
from freezegun import freeze_time

from itou.insertion.models import ServiceSearch, ServiceView
from tests.insertion.factories import ServiceSearchFactory, ServiceViewFactory


def test_cleanup_service_searches():
    with freeze_time(timezone.now() - relativedelta(years=1, days=1)):
        ServiceSearchFactory()
        ServiceViewFactory()
    with freeze_time(timezone.now() - relativedelta(years=1) + relativedelta(days=1)):
        kept_search = ServiceSearchFactory()
        kept_view = ServiceViewFactory()

    call_command("cleanup_service_searches")

    assert list(ServiceSearch.objects.all()) == [kept_search]
    assert list(ServiceView.objects.all()) == [kept_view]
