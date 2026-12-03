import pytest

from itou.companies.enums import ProSupportReportRecipientSource
from itou.users.notifications import ProSupportReportCreatedNotification, ProSupportReportForwardedNotification
from tests.companies.factories import ProSupportReportFactory
from tests.prescribers.factories import PrescriberOrganizationFactory
from tests.users.factories import PrescriberFactory


def test_pro_support_report_created(settings, snapshot):
    settings.PRO_SUPPORT_REPORT_REPLY_TO_EMAIL = "bilans@example.com"
    report = ProSupportReportFactory(
        for_snapshot=True,
        contract__job_seeker__for_snapshot=True,
        notified_prescriber_source=ProSupportReportRecipientSource.SUGGESTED,
    )
    prescriber = PrescriberFactory(for_snapshot=True, membership=False)
    notification = ProSupportReportCreatedNotification(
        prescriber, PrescriberOrganizationFactory(for_snapshot=True), report=report
    )
    email = notification.build()

    assert email.to == [prescriber.email]
    assert email.reply_to == ["bilans@example.com"]
    assert email.subject == snapshot(name="subject")
    assert email.body == snapshot(name="body")

    settings.PRO_SUPPORT_REPORT_REPLY_TO_EMAIL = None
    assert notification.build().reply_to == []


@pytest.mark.parametrize("source", [ProSupportReportRecipientSource.CHOSEN, ProSupportReportRecipientSource.ADDED])
def test_pro_support_report_created_for_a_recipient_chosen_by_the_employer(source):
    report = ProSupportReportFactory(for_snapshot=True, notified_prescriber_source=source)
    prescriber = PrescriberFactory(membership=False)
    email = ProSupportReportCreatedNotification(prescriber, PrescriberOrganizationFactory(), report=report).build()

    assert (
        "La structure d’insertion ACME Inc. vous envoie un bilan de fin d’accompagnement pour "
        f"{report.job_seeker.get_full_name()}, en fin de contrat de travail. La structure a indiqué votre adresse "
        "e-mail comme celle du prescripteur habilité de cette personne."
    ) in email.body
    assert "que vous accompagnez" not in email.body


def test_pro_support_report_forwarded(snapshot):
    report = ProSupportReportFactory(for_snapshot=True, contract__job_seeker__for_snapshot=True)
    organization = PrescriberOrganizationFactory(for_snapshot=True)
    coworker = PrescriberFactory(for_snapshot=True, membership=False)
    prescriber = PrescriberFactory(
        first_name="Jane", last_name="Smith", email="jane.smith@test.local", membership=False
    )
    notification = ProSupportReportForwardedNotification(coworker, organization, report=report, prescriber=prescriber)
    email = notification.build()

    assert email.to == [coworker.email]
    assert email.cc == []
    assert email.reply_to == [prescriber.email]
    assert email.subject == snapshot(name="subject")
    assert email.body == snapshot(name="body")

    report.forwarded_to_organization_email = True
    assert notification.build().cc == [organization.email]
