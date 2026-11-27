"""Tests for commit e3bb355ff - stub for next step (can_see_cnav_certification_infos)."""

import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory

from itou.users.perms import can_see_cnav_certification_infos
from tests.companies.factories import CompanyMembershipFactory
from tests.prescribers.factories import PrescriberMembershipFactory
from tests.users.factories import ItouStaffFactory, JobSeekerFactory


def _make_request(user, from_employer=False, from_prescriber=False):
    request = RequestFactory().get("/")
    request.user = user
    request.from_employer = from_employer
    request.from_prescriber = from_prescriber
    return request


class TestCanSeeCnavCertificationInfos:
    def test_anonymous_user(self):
        request = _make_request(AnonymousUser())
        assert can_see_cnav_certification_infos(request) is False

    def test_job_seeker(self):
        request = _make_request(JobSeekerFactory())
        assert can_see_cnav_certification_infos(request) is False

    def test_employer(self):
        membership = CompanyMembershipFactory()
        request = _make_request(membership.user, from_employer=True)
        assert can_see_cnav_certification_infos(request) is True

    def test_prescriber(self):
        membership = PrescriberMembershipFactory()
        request = _make_request(membership.user, from_prescriber=True)
        assert can_see_cnav_certification_infos(request) is True

    def test_authenticated_no_employer_no_prescriber(self):
        request = _make_request(ItouStaffFactory())
        assert can_see_cnav_certification_infos(request) is False
