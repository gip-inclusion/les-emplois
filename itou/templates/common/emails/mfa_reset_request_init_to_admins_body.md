{% extends "layout/base_email_text_body.md" %}
{% block body %}

Bonjour,

Une personne s’est connectée avec l’adresse e-mail et le mot de passe associés au compte de {{ caller.get_full_name }}, mais n’a pas été en mesure de fournir sa clé OTP ni son code de récupération liés à la double authentification.

Elle demande la réinitialisation de ses paramètres d’authentification.

Cette demande étant particulièrement sensible, nous vous invitons à la traiter avec la plus grande vigilance afin de vous assurer qu’elle émane bien de {{ caller.get_full_name }}.

Lorsque cela est possible, privilégiez une vérification de vive voix et, idéalement, en face à face. Ne vous fiez pas à une demande reçue uniquement par e-mail.
{% if organizations|length > 1 %}
Pour accepter ou refuser cette demande, connectez-vous à l’un des espaces de travail concernés, puis cliquez sur « Demandes de réinitialisation de double authentification », dans l’encart « Structure » de votre tableau de bord.

**Espaces de travail concernés :**
{% for organization in organizations %}
- {{ organization.display_name }}
{% endfor %}
Vous pouvez traiter cette demande depuis n’importe lequel des espaces de travail listés ci-dessus. Votre décision sera appliquée à l’ensemble de ces espaces de travail.
{% else %}
Pour accepter ou refuser cette demande, connectez-vous à l’espace de travail de votre organisation sur {% brand %}, puis cliquez sur « Demandes de réinitialisation de double authentification », dans l’encart « Structure » de votre tableau de bord.

Espace de travail concerné :
{{ organizations.0.display_name }}

Vous pourrez alors consulter les informations relatives à la demande et décider de l’accepter ou de la refuser.
{% endif %}
Merci de votre vigilance.

Cordialement,

L’équipe {% brand "de" %}

{% endblock body %}
