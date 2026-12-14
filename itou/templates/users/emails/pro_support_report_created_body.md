{% extends "layout/base_email_text_body.md" %}
{% load enums %}
{% block body %}
{% enums "companies" "ProSupportReportRecipientSource" as ProSupportReportRecipientSource %}
Bonjour {{ user.get_full_name }},

{% if report.notified_prescriber_source == ProSupportReportRecipientSource.SUGGESTED %}
La structure d’insertion {{ report.company.display_name }} vous envoie un bilan de fin d’accompagnement pour {{ report.job_seeker.get_full_name }}, en fin de contrat de travail, que vous accompagnez. Ce bilan a été rempli par {{ report.author.get_full_name }}.
{% else %}
La structure d’insertion {{ report.company.display_name }} vous envoie un bilan de fin d’accompagnement pour {{ report.job_seeker.get_full_name }}, en fin de contrat de travail. La structure a indiqué votre adresse e-mail comme celle du prescripteur habilité de cette personne. Ce bilan a été rempli par {{ report.author.get_full_name }}.
{% endif %}

Retrouvez toutes les informations sur l’usager et consultez le bilan en cliquant sur le lien ci-dessous :
{{ report_url }}

Nouveau : les structures d’insertion peuvent désormais remplir un bilan d’accompagnement lorsque le contrat d’un salarié se termine ou vient de se terminer.
{% endblock body %}
