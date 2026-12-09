import datetime

from django.core.cache import cache
from django.db import connection, transaction
from django.db.models import Exists, Max, OuterRef, Subquery
from django.utils import timezone

from itou.users.models import IdentityCertification, JobSeekerProfile, User
from itou.utils.command import BaseCommand


# FIXME (dbaty, 2026-12-14): remove this script once all users have been processed.
class Command(BaseCommand):
    ATOMIC_HANDLE = True

    def add_arguments(self, parser):
        parser.add_argument("--wet-run", action="store_true", dest="wet_run")
        parser.add_argument("--batch-size", type=int, default=10_000)

    def batch_start_cache_key(self, wet_run):
        variant = "wet-run" if wet_run else "dry-run"
        return f"cache:populate_birth_name:batch_start:{variant}"

    def handle(self, *, batch_size, **options):
        wet_run = options["wet_run"]
        cache_key = self.batch_start_cache_key(wet_run)
        # Automatically expire the key when we don't need it anymore.
        cache_timeout = (datetime.date(2027, 2, 15) - timezone.localdate()).total_seconds()

        batch_start = cache.get(cache_key, 1)
        while True:
            batch_end = batch_start + batch_size

            max_id = JobSeekerProfile.objects.aggregate(max_id=Max("pk"))["max_id"]
            if batch_start > max_id:
                self.logger.info(
                    "All birth names have been populated, "
                    "the command 'populate_birth_name' can be removed from crontab"
                )
                break

            with transaction.atomic() as txn:
                self.logger.info("Populating birth name, starting from pk %d", batch_start)

                certified_users = JobSeekerProfile.objects.filter(
                    Exists(IdentityCertification.objects.filter(jobseeker_profile_id=OuterRef("pk"))),
                    birth_name="",
                    user__id__range=[batch_start, batch_end],
                )
                updated = certified_users.update(
                    birth_name=Subquery(User.objects.filter(pk=OuterRef("user_id")).values("last_name")[:1])
                )

                self.logger.info(
                    "Populated birth name for %d certified users in batch %d to %d",
                    updated,
                    batch_start,
                    batch_end,
                )
                cache.set(cache_key, batch_end, cache_timeout)
                batch_start = batch_end

                if not wet_run:
                    with connection.cursor() as cursor:
                        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE;")
                    txn.set_rollback(True)
                    self.logger.info("Dry mode was on, rolled back changes on birth_name")
