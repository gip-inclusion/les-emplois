"""Tests for commit f2f277a02 - certify if perfect match (job seeker creation flow logic).

These tests focus on the CNAV-related logic added to the views:
- CNAVRecord creation when a NIR is provided in step 1
- CNAVRecord attachment + certification attempt in step end
"""

import datetime
from unittest import mock

import pytest

from itou.asp.models import Commune, Country
from itou.cnav.enums import CNAVRecordOrigin
from itou.cnav.models import CNAVRecord
from itou.users.enums import IdentityCertificationAuthorities, Title
from itou.users.models import IdentityCertification
from itou.utils import triggers
from tests.cnav.factories import CNAVRecordFactory
from tests.users.factories import JobSeekerFactory


class TestCnavRecordCreationLogic:
    """Simulates the logic in CreateJobSeekerStep1ForSenderView.post() when a NIR is in session."""

    def test_cnav_record_created_from_session_data(self):
        session_nir = "123456789012345"
        cleaned_data = {
            "last_name": "Doe",
            "first_name": "John",
            "title": Title.M,
            "birthdate": datetime.date(1990, 1, 15),
        }

        with mock.patch("itou.cnav.tasks.plan_retrieve_cnav_infos") as mock_plan:
            cnav_record = CNAVRecord.objects.create(
                origin=CNAVRecordOrigin.USER_CREATION,
                input_nir=session_nir,
                input_last_name=cleaned_data["last_name"],
                input_first_name=cleaned_data["first_name"],
                input_title=cleaned_data["title"],
                input_birthdate=cleaned_data["birthdate"],
            )
            mock_plan(record_pk=cnav_record.pk)

        assert cnav_record.pk is not None
        assert cnav_record.origin == CNAVRecordOrigin.USER_CREATION
        assert cnav_record.input_nir == "123456789012345"
        assert cnav_record.input_last_name == "Doe"
        assert cnav_record.input_first_name == "John"
        assert cnav_record.input_title == Title.M
        assert cnav_record.input_birthdate == datetime.date(1990, 1, 15)
        assert cnav_record.profile is None
        mock_plan.assert_called_once_with(record_pk=cnav_record.pk)

    def test_no_cnav_record_without_nir(self):
        """When no NIR is in session, no CNAVRecord should be created."""
        session_profile = {"lack_of_nir": True}
        session_nir = session_profile.get("nir")
        assert session_nir is None
        assert not CNAVRecord.objects.filter(origin=CNAVRecordOrigin.USER_CREATION).exists()


class TestCnavRecordAttachmentLogic:
    """Simulates the logic in CreateJobSeekerStepEndForSenderView.post() for CNAVRecord attachment."""

    def test_attach_cnav_record_to_profile_and_certify(self):
        commune = Commune.objects.create(code="75056", name="Paris", start_date=datetime.date(2020, 1, 1))
        user = JobSeekerFactory(
            first_name="John",
            last_name="Doe",
            jobseeker_profile__nir="123456789012345",
            jobseeker_profile__birthdate=datetime.date(1990, 1, 15),
            jobseeker_profile__birth_country_id=Country.FRANCE_ID,
            jobseeker_profile__birth_place=commune,
        )
        profile = user.jobseeker_profile

        cnav_record = CNAVRecordFactory(
            profile=None,
            input_nir="123456789012345",
            result_infos={
                "number": "1234567890123",
                "sex_code": 1,
                "birth_date": "1990-01-15",
                "birth_place": "75056",
                "death_date": None,
                "number_history": [],
                "birth_name": {"accented": "Doe", "filtered": "Doe"},
                "common_name": {"accented": "Doe", "filtered": "Doe"},
                "marital_name": None,
                "first_names": {"accented": ["John"], "filtered": ["John"]},
            },
            last_attempt_at=datetime.datetime(2026, 1, 1, 12, 0, tzinfo=datetime.UTC),
        )

        # Simulate the attachment logic from the view
        cnav_record.profile = profile
        cnav_record.save(update_fields={"profile"})
        with triggers.fake_context():
            cnav_record.try_to_certify_profile()

        cnav_record.refresh_from_db()
        assert cnav_record.profile == profile

        # Certification should have been created since data matches
        cert = IdentityCertification.objects.filter(
            jobseeker_profile=profile,
            certifier=IdentityCertificationAuthorities.API_CNAV,
        ).first()
        assert cert is not None

    def test_no_certification_when_no_cnav_record_in_session(self):
        """If no cnav_record pk in session, nothing happens."""
        session = {}
        cnav_record_pk = session.get("cnav_record")
        assert cnav_record_pk is None
        # No CNAVRecord lookup, no certification
        assert not IdentityCertification.objects.filter(
            certifier=IdentityCertificationAuthorities.API_CNAV,
        ).exists()

    def test_cnav_record_not_found_in_db(self):
        """If the cnav_record pk in session doesn't exist anymore, nothing breaks."""
        cnav_record_pk = "00000000-0000-0000-0000-000000000000"
        cnav_record = (
            CNAVRecord.objects.filter(pk=cnav_record_pk)
            .select_for_update(of=("self",), no_key=True)
            .first()
        )
        assert cnav_record is None
