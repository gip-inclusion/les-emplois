import datetime

from django.db.models import Exists, OuterRef
from django.utils import timezone
from itoutils.django.commands import dry_runnable

from itou.companies.constants import CONTRACT_EXIT_DETECTION_DAYS
from itou.companies.enums import ContractExitReason
from itou.companies.models import Contract, ContractExit
from itou.utils.command import BaseCommand


class Command(BaseCommand):
    ATOMIC_HANDLE = True

    def add_arguments(self, parser):
        parser.add_argument("--wet-run", dest="wet_run", action="store_true")

    @dry_runnable
    def handle(self, *, wet_run, **options):
        today = timezone.localdate()
        contracts = (
            Contract.objects.filter(
                end_date__range=(today - datetime.timedelta(days=CONTRACT_EXIT_DETECTION_DAYS), today),
            )
            .exclude(Exists(ContractExit.objects.filter(contract=OuterRef("pk"), exit_date=OuterRef("end_date"))))
            .only("end_date", "details")
        )

        reasons_by_label = {label: reason for reason, label in ContractExitReason.choices}
        exits = []
        unknown_reasons = set()
        for contract in contracts.iterator():
            exit_reason = contract.exit_reason
            if reason := reasons_by_label.get(exit_reason):
                exits.append(ContractExit(contract=contract, exit_date=contract.end_date, reason=reason))
            elif exit_reason is not None:
                unknown_reasons.add(exit_reason)

        # The ASP may update its list of exit reasons. If so, we must update `ContractExitReason` on our side.
        for exit_reason in sorted(unknown_reasons):
            self.logger.error("ASP sent unknown (new) contract exit reason: %s", exit_reason)

        ContractExit.objects.bulk_create(exits)
        self.logger.info("Detected %d new contract exits.", len(exits))
