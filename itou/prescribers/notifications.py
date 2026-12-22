from itou.communications import NotificationCategory, registry as notifications_registry
from itou.communications.dispatch import EmailNotification


@notifications_registry.register
class AuthorizationRequestNotification(EmailNotification):
    """Notification sent to the users who can validate the authorization of a newly created organization"""

    name = "Nouvelle demande d’habilitation d’une organisation"
    category = NotificationCategory.REGISTRATION
    subject_template = "prescribers/email/authorization_request_email_subject.txt"
    body_template = "prescribers/email/authorization_request_email_body.md"
    can_be_disabled = False
