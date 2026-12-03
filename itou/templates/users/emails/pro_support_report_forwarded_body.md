{% extends "layout/base_email_text_body.md" %}
{% block body %}
Bonjour {{ user.get_full_name }},

{{ prescriber.get_full_name }}, votre collègue, vous transmet un bilan de fin d’accompagnement rempli par {{ report.author.get_full_name }}{% if report.company %} ({{ report.company.display_name }}){% endif %} pour {{ report.job_seeker.get_full_name }}, en fin de contrat de travail, que vous accompagnez.

Consultez le bilan en cliquant sur le lien ci-dessous :
{{ report_url }}

Depuis la page du bilan, vous pouvez proposer un échange à la structure qui l’a rempli.
{% endblock body %}
