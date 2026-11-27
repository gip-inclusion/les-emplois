"""Tests for commit 6cd6fe4e2 - add new IdentityCertificationAuthorities for CNAV API."""

import pytest

from itou.users.enums import IdentityCertificationAuthorities
from itou.users.models import IdentityCertification
from tests.users.factories import JobSeekerProfileFactory


class TestAPICnavAuthority:
    def test_enum_value(self):
        assert IdentityCertificationAuthorities.API_CNAV == "api_CNAV"
        assert IdentityCertificationAuthorities.API_CNAV.label == "API CNAV"

    def test_in_choices(self):
        assert ("api_CNAV", "API CNAV") in IdentityCertificationAuthorities.choices


class TestReadonlyPiiFieldsWithCnav:
    def test_cnav_certification_blocks_fields(self):
        profile = JobSeekerProfileFactory()
        IdentityCertification.objects.create(
            jobseeker_profile=profile,
            certifier=IdentityCertificationAuthorities.API_CNAV,
        )
        blocked = profile.readonly_pii_fields()
        expected = {
            "nir",
            "last_name",
            "first_name",
            "birthdate",
            "birth_country",
            "birth_place",
            "title",
        }
        assert expected.issubset(blocked)

    def test_no_certification_no_blocked_fields(self):
        profile = JobSeekerProfileFactory()
        assert profile.readonly_pii_fields() == set()
