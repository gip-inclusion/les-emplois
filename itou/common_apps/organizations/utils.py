def get_admin_organizations(organizations, user):
    """Return the organizations (taken from `request.organizations`) the given user is an admin of."""
    return [organization for organization in organizations or [] if organization.has_admin(user)]


def get_members_organizations(organizations, exclude_user=None):
    """Return a dict of user_id: [organizations] for the active members of the given organizations."""
    members_organizations = {}
    for organization in organizations or []:
        for user_id in organization.memberships.values_list("user_id", flat=True):
            if exclude_user is None or user_id != exclude_user.pk:
                members_organizations.setdefault(user_id, []).append(organization)
    return members_organizations
