import logging

from django.contrib import messages
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils.crypto import constant_time_compare, get_random_string
from django.views.decorators.http import require_GET, require_POST
from django_htmx.http import HttpResponseClientRedirect, HttpResponseClientRefresh

from itou.job_applications.models import JobApplication
from itou.rdv_service_public.enums import AppointmentProposalError, AppointmentProposalState
from itou.rdv_service_public.models import AppointmentProposal, OAuthToken
from itou.rdv_service_public.tasks import schedule_rdv_plan_creation
from itou.utils.apis.rdv_service_public import (
    RdvServicePublicApiClient,
    RdvServicePublicApiError,
    RdvServicePublicOAuthClient,
    RdvServicePublicRequestRefusedError,
)
from itou.utils.auth import check_request
from itou.utils.brand import product_name
from itou.utils.readonly import readonly_view
from itou.utils.urls import get_absolute_url


logger = logging.getLogger(__name__)

OAUTH_SESSION_KEY = "rdv_service_public_oauth"
APPOINTMENT_PROPOSAL_SESSION_KEY = "rdv_service_public_appointment_proposal"
TECHNICAL_ERROR_MESSAGE = "Une erreur technique est survenue. Merci de recommencer."
UNAVAILABLE_MESSAGE = "RDV Service Public est momentanément indisponible. Merci de réessayer plus tard."
REQUEST_FAILED_MESSAGE = "Votre demande n’a pas pu aboutir."
PROPOSAL_ERROR_MESSAGES = {
    AppointmentProposalError.TOKEN_REFUSED: (
        "Votre connexion à RDV Service Public n’est plus valide. Merci de recommencer."
    ),
    AppointmentProposalError.CANNOT_CREATE_ORGANISATION: (
        "Vous utilisez déjà RDV Service Public pour une autre structure. "
        "Pour ouvrir l’espace de votre structure, un collègue qui n’a pas encore de compte RDV Service Public "
        "doit proposer le premier rendez-vous."
    ),
    AppointmentProposalError.CANNOT_JOIN_ORGANISATION: (
        "Nous ne pouvons pas vous ajouter à l’espace RDV Service Public de votre structure. "
        "Demandez à un collègue qui l’utilise de vous y ajouter depuis RDV Service Public, "
        "ou contactez le support."
    ),
    AppointmentProposalError.PHONE_NUMBER_REFUSED: (
        "RDV Service Public n’accepte pas le numéro de téléphone du candidat. Corrigez-le, puis recommencez."
    ),
    AppointmentProposalError.REQUEST_REFUSED: REQUEST_FAILED_MESSAGE,
    AppointmentProposalError.UNAVAILABLE: UNAVAILABLE_MESSAGE,
    AppointmentProposalError.UNEXPECTED: TECHNICAL_ERROR_MESSAGE,
}


def _get_job_application(request, job_application_id):
    return get_object_or_404(
        JobApplication.objects.is_active_company_member(request.user)
        .filter(to_company__allow_rdv_service_public=True)
        .select_related("job_seeker", "to_company"),
        pk=job_application_id,
    )


def _get_redirect_uri(request):
    return get_absolute_url(reverse("rdv_service_public:oauth_callback"), host=request.get_host())


def _redirect_with_error(request, job_application_path, message):
    messages.error(request, message)
    return HttpResponseRedirect(job_application_path)


def _redirect_to_rdv_service_public_login(request, proposal, job_application_path):
    state = get_random_string(32)
    request.session[OAUTH_SESSION_KEY] = {
        "state": state,
        "proposal_id": str(proposal.pk),
        "job_application_path": job_application_path,
    }
    authorize_url = RdvServicePublicOAuthClient().get_authorize_url(
        redirect_uri=_get_redirect_uri(request), state=state
    )
    return HttpResponseClientRedirect(authorize_url)


@check_request(lambda request: request.from_employer)
@require_POST
def propose_appointment(request, job_application_id):
    job_application = _get_job_application(request, job_application_id)
    if not job_application.job_seeker.email:
        messages.error(
            request, "Le candidat doit avoir une adresse e-mail pour que vous puissiez lui proposer un rendez-vous."
        )
        return HttpResponseClientRefresh()

    proposal = AppointmentProposal.objects.create(
        company=job_application.to_company, job_seeker=job_application.job_seeker, created_by=request.user
    )
    job_application_path = reverse("apply:details_for_company", kwargs={"job_application_id": job_application.pk})
    if not OAuthToken.objects.filter(user=request.user).exists():
        return _redirect_to_rdv_service_public_login(request, proposal, job_application_path)

    schedule_rdv_plan_creation(proposal, job_application_url=get_absolute_url(job_application_path))
    return render(
        request,
        "rdv_service_public/includes/appointment_proposal.html",
        {"proposal": proposal, "location": request.POST.get("location")},
    )


@readonly_view
@check_request(lambda request: request.from_employer)
def appointment_proposal(request, proposal_id):
    proposal = get_object_or_404(
        AppointmentProposal, pk=proposal_id, created_by=request.user, enqueued_at__isnull=False
    )
    if proposal.state == AppointmentProposalState.CREATED:
        return HttpResponseClientRedirect(proposal.rdv_service_public_plan_url)
    if proposal.state == AppointmentProposalState.FAILED:
        messages.error(request, PROPOSAL_ERROR_MESSAGES[proposal.error])
        return HttpResponseClientRefresh()
    if proposal.has_timed_out:
        logger.error("Appointment proposal %s timed out in state %s", proposal.pk, proposal.state)
        messages.error(request, TECHNICAL_ERROR_MESSAGE)
        return HttpResponseClientRefresh()
    return render(
        request,
        "rdv_service_public/includes/appointment_proposal.html",
        {"proposal": proposal, "location": request.GET.get("location")},
    )


@check_request(lambda request: request.from_employer)
@require_GET
def oauth_callback(request):
    oauth_session = request.session.pop(OAUTH_SESSION_KEY, None)
    if not oauth_session or not constant_time_compare(request.GET.get("state", ""), oauth_session["state"]):
        messages.error(request, TECHNICAL_ERROR_MESSAGE)
        return HttpResponseRedirect(reverse("dashboard:index"))
    proposal = get_object_or_404(AppointmentProposal, pk=oauth_session["proposal_id"], created_by=request.user)
    job_application_path = oauth_session["job_application_path"]

    if error := request.GET.get("error"):
        if error == "access_denied":
            return _redirect_with_error(
                request,
                job_application_path,
                f"Vous devez autoriser {product_name()} à accéder à RDV Service Public pour proposer un rendez-vous.",
            )
        logger.error("RDV Service Public authorization failed: %s", error)
        return _redirect_with_error(request, job_application_path, UNAVAILABLE_MESSAGE)

    try:
        code = request.GET["code"]
    except KeyError:
        logger.error("RDV Service Public authorization returned no code")
        return _redirect_with_error(request, job_application_path, TECHNICAL_ERROR_MESSAGE)

    try:
        token_data = RdvServicePublicOAuthClient().get_token(code=code, redirect_uri=_get_redirect_uri(request))
        agent = RdvServicePublicApiClient(token_data.access_token).get_me()
    except RdvServicePublicRequestRefusedError:
        logger.exception("RDV Service Public refused to link an account")
        return _redirect_with_error(request, job_application_path, REQUEST_FAILED_MESSAGE)
    except RdvServicePublicApiError:
        logger.exception("Error linking a RDV Service Public account")
        return _redirect_with_error(request, job_application_path, UNAVAILABLE_MESSAGE)

    # The token is for the account logged in to RDV Service Public in this browser, which may not be the user's
    if agent.email.lower() != request.user.email.lower():
        return _redirect_with_error(
            request,
            job_application_path,
            f"Vous êtes connecté à RDV Service Public avec le compte {agent.email}. "
            "Déconnectez-vous de RDV Service Public, puis recommencez.",
        )

    OAuthToken.save_for_user(request.user, token_data, agent_id=agent.id)
    schedule_rdv_plan_creation(proposal, job_application_url=get_absolute_url(job_application_path))
    request.session[APPOINTMENT_PROPOSAL_SESSION_KEY] = str(proposal.pk)
    return HttpResponseRedirect(job_application_path)
