def get_latest_contract(request, job_seeker):
    """
    Return the latest contract of a job seeker for authorized prescribers,
    and the latest contract of a job seeker with their company for employers.
    """
    contracts_qs = job_seeker.contracts.select_related("company").order_by("-start_date")
    latest_contract = contracts_qs.first()
    if request.from_authorized_prescriber:
        return latest_contract
    if request.from_employer:
        return contracts_qs.filter(company=request.current_organization).first()
    return None
