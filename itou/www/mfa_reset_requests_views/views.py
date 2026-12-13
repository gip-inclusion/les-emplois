import logging

from django.contrib import messages
from django.core.exceptions import BadRequest
from django.http import Http404, HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from itou.otp.enums import ResetRequestState
from itou.otp.utils import get_reset_requests_managed_by
from itou.utils.readonly import http_methods
from itou.utils.urls import get_safe_url
from itou.www.mfa_reset_requests_views.forms import ResetRequestAcceptForm


logger = logging.getLogger(__name__)

PROCESSED_BY_ADMIN_MSG = "Traitée par un administrateur de la structure."


def _get_managed_reset_requests_or_404(request):
    reset_requests, members_organizations = get_reset_requests_managed_by(request)
    if reset_requests is None:
        raise Http404
    return reset_requests, members_organizations


@http_methods(db_readonly=["GET", "HEAD"], db_write=["POST"])
def reset_request_details(request, reset_request_pk, template_name="mfa_reset_requests_views/details.html"):
    reset_requests, members_organizations = _get_managed_reset_requests_or_404(request)
    if request.method == "POST":
        reset_requests = reset_requests.select_for_update(of=("self",), no_key=True)
    reset_request = get_object_or_404(reset_requests, pk=reset_request_pk)
    is_pending = reset_request.state == ResetRequestState.PENDING
    # Costly (it loads the user's login history) and only relevant for pending requests
    is_suspicious = is_pending and reset_request.is_suspicious
    back_url = get_safe_url(request, "back_url", fallback_url=reverse("dashboard:index"))
    form = ResetRequestAcceptForm(is_suspicious=is_suspicious)

    if request.method == "POST":
        if not is_pending:
            messages.warning(request, "Cette demande a déjà été traitée.", extra_tags="toast")
            return HttpResponseRedirect(back_url)
        action = request.POST.get("action")
        if action not in ("accept", "deny"):
            raise BadRequest(f"Unknown action: {action!r}")
        user_name = reset_request.user.get_full_name()
        if action == "deny":
            reset_request.deny(user=request.user, msg=PROCESSED_BY_ADMIN_MSG)
            logger.info("User %s denied 2FA reset request %s", request.user.pk, reset_request.pk)
            messages.success(
                request, f"La demande de réinitialisation de {user_name} a été refusée.", extra_tags="toast"
            )
            return HttpResponseRedirect(back_url)
        if action == "accept":
            form = ResetRequestAcceptForm(data=request.POST, is_suspicious=is_suspicious)
            if form.is_valid():
                reset_request.accept(user=request.user, msg=PROCESSED_BY_ADMIN_MSG)
                logger.info("User %s accepted 2FA reset request %s", request.user.pk, reset_request.pk)
                messages.success(
                    request,
                    f"La demande de réinitialisation de {user_name} a été acceptée. "
                    "Un lien pour configurer une nouvelle double authentification lui a été envoyé.",
                    extra_tags="toast",
                )
                return HttpResponseRedirect(back_url)

    context = {
        "reset_request": reset_request,
        "matomo_custom_title": "Demande de réinitialisation 2FA",
        "organizations": members_organizations[reset_request.user_id],
        "is_suspicious": is_suspicious,
        "is_pending": is_pending,
        "form": form,
        "back_url": back_url,
    }
    return render(request, template_name, context)
