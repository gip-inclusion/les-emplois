{% extends "layout/base_email_text_body.md" %}
{% block body %}
Bonjour,

La structure **{{ organization.display_name }}** vient de s’inscrire sur {% brand %} en tant que **{{ organization.get_kind_display }}** et demande à être reconnue par votre organisation.

Vous pouvez désormais valider ou refuser cette demande directement depuis votre espace, **sans avoir à nous la confirmer par email**.

**Pour traiter la demande :**

1. Connectez-vous à votre espace sur {% brand %}.
2. Allez dans **Territoire > Gestion des habilitations**.
3. Validez ou refusez la demande.

👉 Besoin d’aide ? [Consultez le tutoriel pas à pas](https://aide.emplois.inclusion.beta.gouv.fr/hc/fr/categories/54187411524881--Gestion-des-habilitations-des-prescripteurs)

**Récapitulatif de la demande**

- Structure : {{ organization.display_name }}
- Type d’organisation : {{ organization.get_kind_display }}
- SIRET : {{ organization.siret|default:"non renseigné" }}
{% if organization.created_by %}- Contact : {{ organization.created_by.get_full_name }} – {{ organization.created_by.email }}
{% endif %}

La rubrique *Gestion des habilitations* vous permet aussi de consulter et tenir à jour, à tout moment, la liste des structures que vous habilitez.

Cordialement,
{% endblock body %}
