import re

from django.core.management import call_command

from tests.users.factories import JobSeekerFactory


def test_populate_birth_name_command(caplog):
    profiles = [
        JobSeekerFactory(
            last_name=last_name,
            jobseeker_profile__birth_name="",
            with_certified_identity=True,
        )
        for last_name in ("Durand", "Dupont", "Martin")
    ]
    unchanged_profile1 = JobSeekerFactory(
        last_name="Durand",
        jobseeker_profile__birth_name="",
        with_certified_identity=False,
    )
    unchanged_profile2 = JobSeekerFactory(
        last_name="Durand",
        jobseeker_profile__birth_name="Naissance",
        with_certified_identity=True,
    )

    call_command("populate_birth_name", wet_run=True, batch_size=2)

    for profile in profiles:
        profile.refresh_from_db()
        assert profile.jobseeker_profile.birth_name == profile.last_name
    unchanged_profile1.refresh_from_db()
    assert unchanged_profile1.jobseeker_profile.birth_name == ""
    unchanged_profile2.refresh_from_db()
    assert unchanged_profile2.jobseeker_profile.birth_name == "Naissance"

    # Check that users were updated in 2 batches.
    for count in (1, 2):
        matches = filter(
            None,
            (
                re.match(rf"Populated birth name for {count} certified users in batch \d+ to \d+", message)
                for message in caplog.messages
            ),
        )
        assert len(list(matches)) == 1


def test_dry_run():
    pass
