"""Tests for commit 6aa64c062 - cnav: add matcher."""

import datetime

import pytest

from itou.asp.models import Commune, Country
from itou.cnav.matcher import (
    _extract_known_case_folded_first_names,
    _extract_known_case_folded_last_names,
    _matching_infos_for_profile,
    _matching_infos_for_record,
    match,
    record_to_profile_values,
)
from itou.users.enums import Title
from itou.utils.apis.cnav import FirstNames, Name, PersonalInfos
from tests.cnav.factories import CNAVRecordFactory
from tests.users.factories import JobSeekerFactory


def _make_personal_infos(**overrides):
    defaults = {
        "number": "1234567890123",
        "sex_code": 1,
        "birth_date": "1990-01-15",
        "birth_place": "75056",
        "death_date": None,
        "number_history": [],
        "birth_name": Name(accented="Doe", filtered="Doe"),
        "common_name": Name(accented="Doe", filtered="Doe"),
        "marital_name": None,
        "first_names": FirstNames(accented=["John"], filtered=["John"]),
    }
    defaults.update(overrides)
    return PersonalInfos(**defaults)


def _make_result_infos(**overrides):
    """Build a dict suitable for PersonalInfos.from_dict() and CNAVRecord.result_infos."""
    defaults = {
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
    }
    defaults.update(overrides)
    return defaults


class TestExtractFirstNames:
    def test_with_first_names(self):
        infos = _make_personal_infos(
            first_names=FirstNames(accented=["Éléonore"], filtered=["Eleonore"])
        )
        result = _extract_known_case_folded_first_names(infos)
        assert "éléonore" in result
        assert "eleonore" in result

    def test_no_first_names(self):
        infos = _make_personal_infos(first_names=None)
        assert _extract_known_case_folded_first_names(infos) == set()


class TestExtractLastNames:
    def test_multiple_name_fields(self):
        infos = _make_personal_infos(
            birth_name=Name(accented="Müller", filtered="Muller"),
            common_name=Name(accented="Smith", filtered="Smith"),
            marital_name=Name(accented="Johnson", filtered="Johnson"),
        )
        result = _extract_known_case_folded_last_names(infos)
        assert "müller" in result
        assert "muller" in result
        assert "smith" in result
        assert "johnson" in result

    def test_none_names(self):
        infos = _make_personal_infos(birth_name=None, common_name=None, marital_name=None)
        assert _extract_known_case_folded_last_names(infos) == set()


class TestMatchingInfosForProfile:
    def test_basic(self):
        user = JobSeekerFactory(
            first_name="John",
            last_name="Doe",
            title=Title.M,
            jobseeker_profile__nir="123456789012345",
            jobseeker_profile__birthdate=datetime.date(1990, 1, 15),
        )
        profile = user.jobseeker_profile

        infos = _matching_infos_for_profile(profile)
        assert infos["nir"] == "1234567890123"
        assert infos["last_name"] == "doe"
        assert infos["first_name"] == "john"
        assert infos["birthdate"] == datetime.date(1990, 1, 15)
        assert infos["title"] == Title.M


class TestMatchingInfosForRecord:
    def test_with_personal_infos(self):
        record = CNAVRecordFactory(
            result_infos=_make_result_infos(number_history=["1111111111111"])
        )
        infos = _matching_infos_for_record(record)
        assert "1234567890123" in infos["nir"]
        assert "1111111111111" in infos["nir"]
        assert "doe" in infos["last_name"]
        assert "john" in infos["first_name"]
        assert infos["birthdate"] == datetime.date(1990, 1, 15)
        assert infos["birth_insee_code"] == "75056"

    def test_empty_result_infos(self):
        """Empty dict result_infos still produces a PersonalInfos with None fields."""
        record = CNAVRecordFactory(result_infos={})
        infos = _matching_infos_for_record(record)
        assert infos["nir"] == {None}
        assert infos["last_name"] == set()
        assert infos["first_name"] == set()
        assert infos["birthdate"] is None
        assert infos["birth_insee_code"] is None


class TestMatch:
    def test_perfect_match(self):
        commune = Commune.objects.create(code="75056", name="Paris", start_date=datetime.date(2020, 1, 1))
        user = JobSeekerFactory(
            first_name="John",
            last_name="Doe",
            title=Title.M,
            jobseeker_profile__nir="123456789012345",
            jobseeker_profile__birthdate=datetime.date(1990, 1, 15),
            jobseeker_profile__birth_country_id=Country.FRANCE_ID,
            jobseeker_profile__birth_place=commune,
        )
        profile = user.jobseeker_profile

        record = CNAVRecordFactory(profile=profile, result_infos=_make_result_infos())

        assert match(profile=profile, cnav_record=record) is True

    def test_mismatch_nir(self):
        user = JobSeekerFactory(
            first_name="John",
            last_name="Doe",
            jobseeker_profile__nir="999999999999999",
            jobseeker_profile__birthdate=datetime.date(1990, 1, 15),
        )
        profile = user.jobseeker_profile

        record = CNAVRecordFactory(profile=profile, result_infos=_make_result_infos())

        assert match(profile=profile, cnav_record=record) is False

    def test_mismatch_birthdate(self):
        user = JobSeekerFactory(
            first_name="John",
            last_name="Doe",
            jobseeker_profile__nir="123456789012345",
            jobseeker_profile__birthdate=datetime.date(2000, 6, 6),
        )
        profile = user.jobseeker_profile

        record = CNAVRecordFactory(profile=profile, result_infos=_make_result_infos())

        assert match(profile=profile, cnav_record=record) is False

    def test_mismatch_last_name(self):
        user = JobSeekerFactory(
            first_name="John",
            last_name="Smith",
            jobseeker_profile__nir="123456789012345",
            jobseeker_profile__birthdate=datetime.date(1990, 1, 15),
        )
        profile = user.jobseeker_profile

        record = CNAVRecordFactory(profile=profile, result_infos=_make_result_infos())

        assert match(profile=profile, cnav_record=record) is False

    def test_empty_record_infos_no_match(self):
        """With empty result_infos, NIR won't match (None not in profile NIR set)."""
        user = JobSeekerFactory(
            jobseeker_profile__nir="123456789012345",
        )
        profile = user.jobseeker_profile
        record = CNAVRecordFactory(profile=profile, result_infos={})
        assert match(profile=profile, cnav_record=record) is False

    def test_nir_history_match(self):
        """Profile NIR should match if it's in the record's number_history."""
        user = JobSeekerFactory(
            first_name="John",
            last_name="Doe",
            jobseeker_profile__nir="111111111111199",
            jobseeker_profile__birthdate=datetime.date(1990, 1, 15),
        )
        profile = user.jobseeker_profile

        record = CNAVRecordFactory(
            profile=profile,
            result_infos=_make_result_infos(
                number="1234567890123",
                number_history=["1111111111111"],
                birth_place=None,
            ),
        )

        assert match(profile=profile, cnav_record=record) is True


class TestRecordToProfileValues:
    def test_empty_result_infos(self):
        """Empty dict result_infos produces values with None number."""
        record = CNAVRecordFactory(result_infos={})
        values = record_to_profile_values(record)
        assert values["nir"] is None

    def test_full_values(self):
        commune = Commune.objects.create(code="75056", name="Paris", start_date=datetime.date(2020, 1, 1))
        record = CNAVRecordFactory(
            result_infos=_make_result_infos(sex_code=2)
        )
        values = record_to_profile_values(record)
        assert values["nir"] == "1234567890123"
        assert values["title"] == Title.MME
        assert values["birthdate"] == datetime.date(1990, 1, 15)
        assert values["birth_place"] == commune
        assert values["birth_country_id"] == Country.FRANCE_ID

    def test_abroad_birth_place(self):
        Country.objects.create(code="DE", name="Allemagne", group=Country.Group.OUTSIDE_CEE)
        record = CNAVRecordFactory(
            result_infos=_make_result_infos(
                sex_code=None,
                birth_date=None,
                birth_place="99DE",
            )
        )
        values = record_to_profile_values(record)
        assert values["birth_country"].code == "DE"
        assert values["birth_place"] is None
