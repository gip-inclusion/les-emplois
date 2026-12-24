import datetime
import random
from functools import partial

import pytest
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone
from freezegun import freeze_time

from itou.companies.models import CompanyMembership
from itou.files.models import File
from itou.insertion.enums import (
    BeneficiaryContactPreference,
    OrientationRefusalReason,
    OrientationStatus,
    OrientationTransition,
)
from itou.insertion.models import Orientation, OrientationProcessLink, OrientationTransitionLog
from itou.job_applications.enums import SenderKind
from itou.prescribers.models import PrescriberMembership
from tests.companies.factories import CompanyFactory, CompanyMembershipFactory
from tests.files.factories import FileFactory
from tests.insertion.factories import OrientationFactory, OrientationProcessLinkFactory, ServiceFactory
from tests.prescribers.factories import PrescriberMembershipFactory, PrescriberOrganizationFactory
from tests.users.factories import JobSeekerFactory, ProfessionalFactory


def test_orientation_default_status():
    orientation = OrientationFactory()
    assert orientation.status == OrientationStatus.PENDING
    assert orientation.id is not None


def test_orientation_prescriber_sender_constraint():
    organization = PrescriberOrganizationFactory()
    orientation = OrientationFactory(
        sender=ProfessionalFactory(),
        sender_kind=SenderKind.PRESCRIBER,
        sender_prescriber_organization=organization,
        sender_company=None,
    )
    assert orientation.sender_organization == organization


def test_orientation_employer_sender_constraint():
    company = CompanyFactory()
    orientation = OrientationFactory(
        sender=ProfessionalFactory(),
        sender_kind=SenderKind.EMPLOYER,
        sender_company=company,
        sender_prescriber_organization=None,
    )
    assert orientation.sender_organization == company


def test_orientation_rejects_inconsistent_sender_organization():
    with pytest.raises(IntegrityError):
        Orientation.objects.create(
            beneficiary=JobSeekerFactory(),
            sender=ProfessionalFactory(),
            sender_kind=SenderKind.PRESCRIBER,
            sender_prescriber_organization=None,
            sender_company=None,
            service=ServiceFactory(),
            referent_first_name="Alice",
            referent_last_name="Martin",
            referent_email="alice@example.org",
        )


def test_delete_documents():
    orientation = OrientationFactory()
    files = [FileFactory(), FileFactory()]
    orientation.documents.set(files)
    assert orientation.documents.exists()

    orientation.delete_documents()
    assert not orientation.documents.exists()
    assert File.objects.exists()


def test_orientation_documents():
    orientation = OrientationFactory()
    files = [
        FileFactory(key="orientations/cv_2026.pdf"),
        FileFactory(key="orientations/carte_identité.pdf"),
        FileFactory(key="orientations/custom/name/by/user.pdf"),
    ]
    orientation.documents.set(files)

    assert set(orientation.documents_details) == {
        ("cv_2026.pdf", reverse("insertion_views:document_download", kwargs={"document_id": files[0].pk})),
        ("carte_identité.pdf", reverse("insertion_views:document_download", kwargs={"document_id": files[1].pk})),
        ("user.pdf", reverse("insertion_views:document_download", kwargs={"document_id": files[2].pk})),
    }


@pytest.mark.parametrize(
    "sender_email,referent_email,expected_sender_is_referent",
    [
        ("sender@email.fake", "sender@email.fake", True),
        ("Sender_email+presScripteur12@email.fake", "sender_email+presscripteur12@email.fake", True),
        ("sender@email.fake", "referent@email.fake", False),
    ],
)
def test_sender_is_referent(sender_email, referent_email, expected_sender_is_referent):
    orientation = OrientationFactory(sender__email=sender_email, referent_email=referent_email)
    assert orientation.sender_is_referent == expected_sender_is_referent


@pytest.mark.parametrize(
    "contact_preferences,other_contact_method,expected",
    [
        ([], "", ""),
        (
            [
                BeneficiaryContactPreference.PHONE,
                BeneficiaryContactPreference.EMAIL,
                BeneficiaryContactPreference.REFERENT,
            ],
            "",
            "téléphone, e-mail, via le conseiller référent",
        ),
        ([BeneficiaryContactPreference.EMAIL, BeneficiaryContactPreference.PHONE], "", "e-mail, téléphone"),
        (
            [BeneficiaryContactPreference.EMAIL, BeneficiaryContactPreference.OTHER],
            "par pigeon voyageur",
            "e-mail, autre (par pigeon voyageur)",
        ),
        ([BeneficiaryContactPreference.EMAIL], "par pigeon voyageur", "e-mail"),
        ([BeneficiaryContactPreference.EMAIL, BeneficiaryContactPreference.OTHER], "", "e-mail, autre"),
    ],
)
def test_beneficiary_contact_preferences_display(contact_preferences, other_contact_method, expected):
    orientation = OrientationFactory(
        beneficiary_contact_preferences=contact_preferences, beneficiary_other_contact_method=other_contact_method
    )
    assert orientation.beneficiary_contact_preferences_display == expected


@pytest.mark.django_db(transaction=True)
def test_refusal_consistency():
    with pytest.raises(IntegrityError, match=".*orientation_refusal_status_and_reasons_consistent.*"):
        OrientationFactory(status=OrientationStatus.REFUSED, refusal_reasons=[], refusal_details="Details.")
    with pytest.raises(IntegrityError, match=".*orientation_refusal_status_and_reasons_consistent.*"):
        OrientationFactory(
            status=OrientationStatus.REFUSED,
            refusal_reasons=[OrientationRefusalReason.NOT_ELIGIBLE],
            refusal_details="",
        )
    with pytest.raises(IntegrityError, match=".*orientation_refusal_status_and_reasons_consistent.*"):
        OrientationFactory(
            status=random.choice(list(set(OrientationStatus.values) - {OrientationStatus.REFUSED.value})),
            refusal_reasons=[OrientationRefusalReason.DID_NOT_COME_TO_INTERVIEW],
        )
    with pytest.raises(IntegrityError, match=".*orientation_refusal_status_and_reasons_consistent.*"):
        OrientationFactory(
            status=random.choice(list(set(OrientationStatus.values) - {OrientationStatus.REFUSED.value})),
            refusal_reasons=[],
            refusal_details="Details.",
        )
    assert not Orientation.objects.exists()


@pytest.mark.parametrize(
    "membership_factory,expected",
    [
        (CompanyMembershipFactory, True),
        (partial(PrescriberMembershipFactory, organization__authorized=True), True),
        (partial(PrescriberMembershipFactory, organization__authorized=False), False),
    ],
)
def test_sender_can_view_personal_information(membership_factory, expected):
    membership = membership_factory()
    sender_prescriber_organization = membership.organization if isinstance(membership, PrescriberMembership) else None
    sender_company = membership.company if isinstance(membership, CompanyMembership) else None
    sender_kind = SenderKind.PRESCRIBER if sender_prescriber_organization else SenderKind.EMPLOYER
    assert (
        OrientationFactory(
            sender_kind=sender_kind,
            sender=membership.user,
            sender_prescriber_organization=sender_prescriber_organization,
            sender_company=sender_company,
        ).sender_can_view_personal_information
        is expected
    )


@pytest.mark.parametrize("sender_is_referent", [True, False], ids=["sender_is_referent", "sender_is_not_referent"])
def test_transition_accept(sender_is_referent, mailoutbox, django_capture_on_commit_callbacks):
    timestamp = datetime.datetime(2026, 8, 6, 12, 0, tzinfo=datetime.UTC)
    with freeze_time(timestamp):
        orientation = OrientationFactory(
            status=OrientationStatus.PENDING, service__contact_email="service.contact@email.fake"
        )
        if sender_is_referent:
            orientation.referent_email = orientation.sender.email
            orientation.save()
        with django_capture_on_commit_callbacks(execute=True):
            orientation.accept()

    log = OrientationTransitionLog.objects.get(
        orientation=orientation,
        transition=OrientationTransition.ACCEPT,
        from_state=OrientationStatus.PENDING,
        to_state=OrientationStatus.ACCEPTED,
        timestamp=timestamp,
    )
    assert log.orientation.status == OrientationStatus.ACCEPTED
    assert log.orientation.updated_at == timestamp
    assert log.orientation.processing_date == timestamp
    log.orientation.service.refresh_from_db()
    assert log.orientation.service.average_orientation_response_delay_days == 0

    assert OrientationProcessLink.objects.filter(created_at=timestamp).exists()

    # Notifications
    if sender_is_referent:
        [structure_email, beneficiary_email, sender_email] = mailoutbox
    else:
        [structure_email, referent_email, beneficiary_email, sender_email] = mailoutbox
        assert referent_email.to == [orientation.referent_email]
    assert structure_email.to == [orientation.service.contact_email]
    assert beneficiary_email.to == [orientation.beneficiary.email]
    assert sender_email.to == [orientation.sender.email]


def test_average_orientation_response_delay_uses_accepted_and_refused_only(django_capture_on_commit_callbacks):
    created_at = datetime.datetime(2026, 8, 1, 12, 0, tzinfo=datetime.UTC)
    service = ServiceFactory()
    OrientationFactory(
        service=service,
        status=OrientationStatus.EXPIRED,
        created_at=created_at,
        processing_date=created_at + datetime.timedelta(days=30),
    )
    accepted = OrientationFactory(service=service, status=OrientationStatus.PENDING, created_at=created_at)
    refused = OrientationFactory(service=service, status=OrientationStatus.PENDING, created_at=created_at)

    with freeze_time(created_at + datetime.timedelta(days=2)):
        with django_capture_on_commit_callbacks(execute=True):
            accepted.accept()
    with freeze_time(created_at + datetime.timedelta(days=4)):
        with django_capture_on_commit_callbacks(execute=True):
            with transaction.atomic():
                refused.refusal_reasons = [OrientationRefusalReason.NOT_ELIGIBLE]
                refused.refusal_details = "Quelques détails…"
                refused.refuse()

    service.refresh_from_db()
    assert service.average_orientation_response_delay_days == 3


def test_average_orientation_response_delay_rounds_up(django_capture_on_commit_callbacks):
    created_at = datetime.datetime(2026, 8, 1, 12, 0, tzinfo=datetime.UTC)
    service = ServiceFactory()
    orientation = OrientationFactory(service=service, status=OrientationStatus.PENDING, created_at=created_at)

    delay = datetime.timedelta(days=1, seconds=int(0.49 * 24 * 60 * 60))
    with freeze_time(created_at + delay):
        with django_capture_on_commit_callbacks(execute=True):
            orientation.accept()

    service.refresh_from_db()
    assert service.average_orientation_response_delay_days == 2


@pytest.mark.parametrize("sender_is_referent", [True, False], ids=["sender_is_referent", "sender_is_not_referent"])
def test_transition_refuse(sender_is_referent, mailoutbox, django_capture_on_commit_callbacks):
    timestamp = datetime.datetime(2026, 8, 6, 12, 0, tzinfo=datetime.UTC)
    with freeze_time(timestamp):
        orientation = OrientationFactory(
            status=OrientationStatus.PENDING, service__contact_email="service.contact@email.fake"
        )
        orientation.documents.set([FileFactory()])
        if sender_is_referent:
            orientation.referent_email = orientation.sender.email
            orientation.save()
        with django_capture_on_commit_callbacks(execute=True):
            with transaction.atomic():
                orientation.refusal_reasons = [OrientationRefusalReason.NOT_ELIGIBLE]
                orientation.refusal_details = "Quelques détails…"
                orientation.refuse()

    log = OrientationTransitionLog.objects.get(
        orientation=orientation,
        transition=OrientationTransition.REFUSE,
        from_state=OrientationStatus.PENDING,
        to_state=OrientationStatus.REFUSED,
        timestamp=timestamp,
    )
    assert log.orientation.status == OrientationStatus.REFUSED
    assert log.orientation.updated_at == timestamp
    assert log.orientation.processing_date == timestamp
    log.orientation.service.refresh_from_db()
    assert log.orientation.service.average_orientation_response_delay_days == 0

    assert OrientationProcessLink.objects.filter(created_at=timestamp).exists()

    assert not orientation.documents.exists()

    # Notifications
    if sender_is_referent:
        [structure_email, beneficiary_email, sender_email] = mailoutbox
    else:
        [structure_email, referent_email, beneficiary_email, sender_email] = mailoutbox
        assert referent_email.to == [orientation.referent_email]
    assert structure_email.to == [orientation.service.contact_email]
    assert beneficiary_email.to == [orientation.beneficiary.email]
    assert sender_email.to == [orientation.sender.email]


@pytest.mark.parametrize("sender_is_referent", [True, False], ids=["sender_is_referent", "sender_is_not_referent"])
def test_transition_expire(sender_is_referent, mailoutbox, django_capture_on_commit_callbacks):
    orientation = OrientationFactory(
        status=OrientationStatus.PENDING, service__contact_email="service.contact@email.fake"
    )
    orientation.documents.set([FileFactory()])
    if sender_is_referent:
        orientation.referent_email = orientation.sender.email
        orientation.save()
    timestamp = datetime.datetime(2026, 8, 6, 12, 0, tzinfo=datetime.UTC)
    with freeze_time(timestamp):
        with django_capture_on_commit_callbacks(execute=True):
            orientation.expire()

    log = OrientationTransitionLog.objects.get(
        orientation=orientation,
        transition=OrientationTransition.EXPIRE,
        from_state=OrientationStatus.PENDING,
        to_state=OrientationStatus.EXPIRED,
        timestamp=timestamp,
    )
    assert log.orientation.status == OrientationStatus.EXPIRED
    assert log.orientation.updated_at == timestamp
    assert log.orientation.processing_date is None

    assert OrientationProcessLink.objects.filter(created_at=timestamp).exists()

    assert not orientation.documents.exists()

    # Notifications
    if sender_is_referent:
        [structure_email, beneficiary_email, sender_email] = mailoutbox
    else:
        [structure_email, referent_email, beneficiary_email, sender_email] = mailoutbox
        assert referent_email.to == [orientation.referent_email]
    assert structure_email.to == [orientation.service.contact_email]
    assert beneficiary_email.to == [orientation.beneficiary.email]
    assert sender_email.to == [orientation.sender.email]


def test_beneficiary_data_masked_for_service_provider():
    now = timezone.now()
    masking_delay = datetime.timedelta(days=Orientation.BENEFICIARY_DATA_MASKING_DELAY_DAYS)

    with freeze_time(now):
        orientation = OrientationFactory()
    assert not orientation.beneficiary_data_masked_for_service_provider

    with freeze_time(now + masking_delay - datetime.timedelta(seconds=1)):
        assert not orientation.beneficiary_data_masked_for_service_provider

    with freeze_time(now + masking_delay):
        assert orientation.beneficiary_data_masked_for_service_provider


def test_orientation_process_link_expiration():
    now = timezone.now()

    with freeze_time(now):
        process_link = OrientationProcessLinkFactory()
    assert process_link.is_valid

    with freeze_time(now + datetime.timedelta(seconds=OrientationProcessLink.MAX_VALIDITY_SECONDS)):
        assert process_link.is_valid

    with freeze_time(now + datetime.timedelta(seconds=OrientationProcessLink.MAX_VALIDITY_SECONDS + 1)):
        assert not process_link.is_valid
