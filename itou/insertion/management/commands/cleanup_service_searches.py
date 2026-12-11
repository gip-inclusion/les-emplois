from dateutil.relativedelta import relativedelta
from django.utils import timezone

from itou.insertion.models import ServiceSearch, ServiceView
from itou.utils.command import BaseCommand


class Command(BaseCommand):
    help = "Cleanup service searches and views older than one year."

    ATOMIC_HANDLE = False
    AUTO_TRIGGER_CONTEXT = False

    def handle(self, *args, **kwargs):
        one_year_ago = timezone.now() - relativedelta(years=1)
        count, _ = ServiceSearch.objects.filter(created_at__lt=one_year_ago).delete()
        self.logger.info("Deleted %d old service searches", count)
        count, _ = ServiceView.objects.filter(created_at__lt=one_year_ago).delete()
        self.logger.info("Deleted %d old service views", count)
