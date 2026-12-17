from django.contrib.auth.models import AnonymousUser

from itou.www.invitations_views.helpers import get_pending_invitations
from tests.companies.factories import CompanyFactory
from tests.invitations.factories import (
    EmployerInvitationFactory,
    LaborInspectorInvitationFactory,
    PrescriberWithOrgInvitationFactory,
)
from tests.users.factories import JobSeekerFactory, ProfessionalFactory


def test_anonymous_user():
    assert get_pending_invitations(AnonymousUser()) == []


def test_job_seeker():
    user = JobSeekerFactory()
    PrescriberWithOrgInvitationFactory(email=user.email)  # This should not happen
    assert get_pending_invitations(user) == []


def test_pending_invitations():
    user = ProfessionalFactory()

    valid_invitation_1 = PrescriberWithOrgInvitationFactory(email=user.email)
    valid_invitation_2 = EmployerInvitationFactory(email=user.email.upper())
    valid_invitation_3 = LaborInspectorInvitationFactory(email=user.email)

    # non pending invitations
    PrescriberWithOrgInvitationFactory(email=user.email, expired=True)
    PrescriberWithOrgInvitationFactory(email=user.email, accepted=True)
    EmployerInvitationFactory(email=user.email, expired=True)
    EmployerInvitationFactory(email=user.email, accepted=True)
    LaborInspectorInvitationFactory(email=user.email, expired=True)
    LaborInspectorInvitationFactory(email=user.email, accepted=True)
    # invitation to an inactive company cannot be accepted
    EmployerInvitationFactory(
        email=user.email,
        company=CompanyFactory(convention__is_active=False, subject_to_iae_rules=True, with_membership=True),
    )
    # invitation for someone else
    PrescriberWithOrgInvitationFactory()

    assert get_pending_invitations(user) == [valid_invitation_1, valid_invitation_2, valid_invitation_3]
