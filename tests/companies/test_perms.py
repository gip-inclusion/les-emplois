import datetime

import pytest
from django.utils import timezone

from itou.companies.enums import CompanyKind
from itou.companies.perms import can_create_antenna, can_view_all_contracts, can_view_contracts
from tests.companies.factories import CompanyFactory, ContractFactory
from tests.users.factories import EmployerFactory, JobSeekerFactory, PrescriberFactory
from tests.utils.testing import get_request


class TestCanCreateSiaeAntenna:
    @pytest.mark.parametrize("admin", [True, False])
    def test_can_create_antenna(self, admin):
        company = CompanyFactory(with_membership=True, membership__is_admin=admin, subject_to_iae_rules=True)
        user = company.members.get()
        request = get_request(user)
        assert can_create_antenna(request) is admin

    def test_siae_admin_without_convention_cannot_create_antenna(self):
        company = CompanyFactory(
            with_membership=True, membership__is_admin=True, convention=None, subject_to_iae_rules=True
        )
        user = company.members.get()
        request = get_request(user)
        assert can_create_antenna(request) is False

    @pytest.mark.parametrize("kind", CompanyKind)
    def test_admin_ability_to_create_antenna(self, kind):
        company = CompanyFactory(kind=kind, with_membership=True, membership__is_admin=True)
        user = company.members.get()
        request = get_request(user)
        expected = company.should_have_convention or company.kind == CompanyKind.GEIQ
        assert can_create_antenna(request) is expected


def test_can_view_contracts(subtests):
    job_seeker = JobSeekerFactory()
    authorized_prescriber = PrescriberFactory(membership__organization__authorized=True)
    prescriber = PrescriberFactory()
    iae_employer = EmployerFactory(membership__company__subject_to_iae_rules=True)
    other_employer = EmployerFactory(membership__company__not_subject_to_iae_rules=True)

    specs = {
        "job_seeker": False,
        "authorized_prescriber": True,
        "prescriber": False,
        "iae_employer": True,
        "other_employer": False,
    }

    for user_kind, expected in specs.items():
        with subtests.test(user_kind):
            request = get_request(locals()[user_kind])
            assert can_view_contracts(request) is expected


def test_can_view_all_contracts(subtests):
    job_seeker = JobSeekerFactory()
    authorized_prescriber = PrescriberFactory(membership__organization__authorized=True)
    prescriber = PrescriberFactory()
    employer_without_ongoing_contract = EmployerFactory()
    employer_with_ongoing_contract = ContractFactory(
        job_seeker=job_seeker,
        end_date=timezone.localdate() + datetime.timedelta(days=1),
        company__with_membership=True,
    ).company.members.first()

    specs = {
        "job_seeker": False,
        "authorized_prescriber": True,
        "prescriber": False,
        "employer_without_ongoing_contract": False,
        "employer_with_ongoing_contract": True,
    }

    for user_kind, expected in specs.items():
        with subtests.test(user_kind):
            request = get_request(locals()[user_kind])
            assert can_view_all_contracts(request, job_seeker) is expected
