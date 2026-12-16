from django.db.models import Count, Exists, OuterRef, Q

from itou.analytics.models import DatumCode
from itou.companies.models import CompanyMembership
from itou.prescribers.models import PrescriberMembership
from itou.users.models import User, UserKind


def collect_analytics_data():
    counts = User.objects.filter(kind=UserKind.PROFESSIONAL, is_active=True).aggregate(
        opted_out=Count("pk", filter=Q(directory_profile__is_opted_out=True)),
        with_function=Count(
            "pk",
            filter=(
                Exists(CompanyMembership.objects.filter(user=OuterRef("pk")).exclude(function=""))
                | Exists(PrescriberMembership.objects.filter(user=OuterRef("pk")).exclude(function=""))
            ),
        ),
        with_phone=Count("pk", filter=~Q(phone="")),
    )
    return {
        DatumCode.DIRECTORY_PROFESSIONALS_OPTED_OUT: counts["opted_out"],
        DatumCode.DIRECTORY_PROFESSIONALS_WITH_FUNCTION: counts["with_function"],
        DatumCode.DIRECTORY_PROFESSIONALS_WITH_PHONE: counts["with_phone"],
    }
