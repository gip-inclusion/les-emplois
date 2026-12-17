from django.contrib import messages
from django.core.exceptions import PermissionDenied

from itou.invitations.models import EmployerInvitation, LaborInspectorInvitation, PrescriberWithOrgInvitation


def handle_invitation(invitation, request):
    if not invitation.guest_can_join(request):
        raise PermissionDenied()

    if invitation.can_be_accepted:
        invitation.add_invited_user()
        invitation.accept()
        messages.success(request, f"Vous êtes désormais membre de l'organisation {invitation.target.display_name}.")
        return True

    messages.error(request, "Ce lien n'est plus valide.")
    return False


def get_pending_invitations(user):
    """Invitations sent to the user that can still be accepted."""
    if not user.is_authenticated or not user.is_professional:
        return []

    invitations_querysets = [
        PrescriberWithOrgInvitation.objects.select_related("organization", "sender"),
        EmployerInvitation.objects.select_related("company", "sender"),
        LaborInspectorInvitation.objects.select_related("institution", "sender"),
    ]
    return [
        invitation
        for queryset in invitations_querysets
        for invitation in queryset.pending().filter(email__iexact=user.email)
        if invitation.can_be_accepted
    ]
