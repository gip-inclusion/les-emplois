from itou.analytics import directory, models
from itou.directory.models import DirectoryProfile
from tests.companies.factories import CompanyMembershipFactory
from tests.institutions.factories import InstitutionMembershipFactory
from tests.prescribers.factories import PrescriberMembershipFactory
from tests.users.factories import (
    EmployerFactory,
    JobSeekerFactory,
    LaborInspectorFactory,
    PrescriberFactory,
    ProfessionalFactory,
)


def test_collect_analytics_when_no_data_exists():
    assert directory.collect_analytics_data() == {
        models.DatumCode.DIRECTORY_PROFESSIONALS_OPTED_OUT: 0,
        models.DatumCode.DIRECTORY_PROFESSIONALS_WITH_FUNCTION: 0,
        models.DatumCode.DIRECTORY_PROFESSIONALS_WITH_PHONE: 0,
    }


def test_collect_analytics_professionals_with_function():
    CompanyMembershipFactory(function="Chargé d’insertion")
    PrescriberMembershipFactory(function="Conseiller")
    # Counted once, with at least one of their memberships having a function
    user = ProfessionalFactory()
    CompanyMembershipFactory(user=user, function="Encadrant technique")
    CompanyMembershipFactory(user=user, function="")
    PrescriberMembershipFactory(user=user, function="Conseiller")
    # Not counted
    CompanyMembershipFactory(function="")
    PrescriberMembershipFactory()
    InstitutionMembershipFactory()
    CompanyMembershipFactory(function="Directeur", is_active=False)
    CompanyMembershipFactory(function="Directeur", user__is_active=False)

    assert directory.collect_analytics_data()[models.DatumCode.DIRECTORY_PROFESSIONALS_WITH_FUNCTION] == 3


def test_collect_analytics_professionals_opted_out():
    for professional_factory in [
        EmployerFactory,
        PrescriberFactory,
        LaborInspectorFactory,
    ]:
        DirectoryProfile.objects.create(user=professional_factory(), is_opted_out=True)
        # Not counted
        professional_factory()
        DirectoryProfile.objects.create(user=professional_factory(), is_opted_out=False)
        DirectoryProfile.objects.create(user=professional_factory(is_active=False), is_opted_out=True)

    assert directory.collect_analytics_data()[models.DatumCode.DIRECTORY_PROFESSIONALS_OPTED_OUT] == 3


def test_collect_analytics_professionals_with_phone():
    for professional_factory in [
        EmployerFactory,
        PrescriberFactory,
        LaborInspectorFactory,
    ]:
        professional_factory(phone="0612345678")
        # Not counted
        professional_factory(phone="")
        professional_factory(phone="0612345678", is_active=False)
    JobSeekerFactory(phone="0612345678")

    assert directory.collect_analytics_data()[models.DatumCode.DIRECTORY_PROFESSIONALS_WITH_PHONE] == 3
