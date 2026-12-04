from itou.companies.enums import CompanyKind
from itou.companies.models import Contract


def can_create_antenna(request):
    """
    Only admin employers can create an antenna for their company.

    For SIAE structures (AI, ACI...) the convention has to be present to link the parent SIAE and its antenna.
    In some edge cases (e.g. SIAE created by staff and not yet officialized) the convention is absent,
    in that case we must absolutely not allow any antenna to be created.

    For non SIAE structures (EA, EATT...) the convention logic is not implemented thus no convention ever exists.
    Antennas cannot be freely created by the user as the EA system authorities do not allow any non official SIRET
    to be used (except for GEIQ).

    Finally, for OPCS it has been decided for now to disallow it; those structures are strongly attached to
    a given territory and thus would not need to join others.
    """
    return bool(
        request.from_employer
        and request.is_current_organization_admin
        and request.current_organization.kind in [CompanyKind.GEIQ, *CompanyKind.siae_kinds()]
        and request.current_organization.is_active
    )


def can_view_contracts(request):
    """
    Only authorized prescribers or IAE employers are allowed to view contracts.
    """
    return request.from_iae_actor and (request.from_authorized_prescriber or request.from_employer)


def can_view_all_contracts(request, job_seeker):
    """
    Authorized prescribers can view the contracts of a job seeker at any time.
    Employers need to have an ongoing contract with the job seeker, otherwise
    they are only allowed to view their past contracts with the job seeker.
    """
    if can_view_contracts(request):
        if request.from_authorized_prescriber:
            return True
        if request.from_employer:
            return (
                Contract.objects.ongoing().filter(job_seeker=job_seeker, company=request.current_organization).exists()
            )
    return False
