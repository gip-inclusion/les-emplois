from django.contrib import messages
from django.core.exceptions import PermissionDenied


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
