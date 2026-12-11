import contextlib
import uuid

import ua_parser
from django.core.exceptions import ValidationError
from django.urls import reverse

from itou.insertion.models import ServiceView
from itou.users.enums import UserKind
from itou.users.models import User
from itou.users.perms import can_orient_towards_insertion_service
from itou.utils.perms.utils import can_view_personal_information


def get_missing_orientation_beneficiary_field_labels(job_seeker: User) -> list[str]:
    missing = []
    if not job_seeker.first_name or not job_seeker.first_name.strip():
        missing.append("Prénom")
    if not job_seeker.last_name or not job_seeker.last_name.strip():
        missing.append("Nom")
    if not job_seeker.email or not job_seeker.email.strip():
        missing.append("Adresse e-mail")
    return missing


def get_job_seeker_from_request(request) -> User | None:
    if job_seeker_uid := request.GET.get("job_seeker_public_id"):
        with contextlib.suppress(ValidationError):
            return (
                User.objects.select_related("jobseeker_profile")
                .filter(kind=UserKind.JOB_SEEKER, public_id=job_seeker_uid)
                .first()
            )
    return None


def get_orient_for_job_seeker_context(request) -> dict:
    job_seeker = None
    exit_url = reverse("home:hp")
    can_view = False

    if can_orient_towards_insertion_service(request):
        if request.from_prescriber:
            exit_url = reverse("job_seekers_views:list")
        elif request.from_employer:
            exit_url = reverse("job_seekers_views:list_organization")

        job_seeker = get_job_seeker_from_request(request)
        if job_seeker:
            can_view = can_view_personal_information(request, job_seeker)

    return {
        "job_seeker": job_seeker,
        "exit_url": exit_url,
        "can_view_personal_information": can_view,
        "can_orient_towards_insertion_service": can_orient_towards_insertion_service(request),
    }


def is_bot(request) -> bool:
    device = ua_parser.parse_device(request.headers.get("user-agent", ""))
    return device is not None and device.family == "Spider"


def get_visit_id(request) -> str:
    return request.session.setdefault("visit_id", str(uuid.uuid4()))


def get_first_service_view(request, service_uid) -> ServiceView | None:
    return (
        ServiceView.objects.filter(visit_id=get_visit_id(request), service_uid=service_uid)
        .order_by("created_at")
        .first()
    )
