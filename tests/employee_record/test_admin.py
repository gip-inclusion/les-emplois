import pytest
from django.contrib.auth.models import Permission
from django.urls import reverse
from pytest_django.asserts import assertContains, assertNotContains, assertRedirects

from itou.approvals.models import Approval
from itou.employee_record.enums import Status
from itou.employee_record.models import EmployeeRecord, EmployeeRecordTransition
from tests.employee_record import factories
from tests.users.factories import ItouStaffFactory
from tests.utils.testing import parse_response_to_soup, pretty_indented


def test_job_seeker_profile_from_employee_record(admin_client):
    er = factories.EmployeeRecordFactory()
    job_seeker = er.job_application.job_seeker
    employee_record_view_url = reverse("admin:employee_record_employeerecord_change", args=[er.pk])
    response = admin_client.get(employee_record_view_url)
    assertContains(response, "Profil salarié")
    assertContains(response, job_seeker.jobseeker_profile.pk)


def test_related_objects_display(admin_client):
    er = factories.EmployeeRecordFactory()
    company = er.job_application.to_company
    approval_number = Approval.objects.get(number=er.approval_number)
    employee_record_view_url = reverse("admin:employee_record_employeerecord_change", args=[er.pk])
    approval_number_url = reverse("admin:approvals_approval_change", args=[approval_number.pk])
    company_url = reverse("admin:companies_company_change", args=(company.pk,))
    response = admin_client.get(employee_record_view_url)
    assertContains(response, f'<a href="{approval_number_url}">{approval_number.number}</a>')
    assertContains(
        response,
        f"""\
        <div class="flex-container">
          <label>Structure mère :</label>
          <div class="readonly">
              <a href="{company_url}">{company.display_name}</a>
              — SIRET {company.siret} ({company.kind})
              — PK: {company.pk}
          </div>
        </div>
        """,
        html=True,
        count=1,
    )


def test_employee_record_deletion(admin_client):
    er = factories.BareEmployeeRecordFactory()
    delete_url = reverse("admin:employee_record_employeerecord_delete", kwargs={"object_id": er.pk})
    # Check the delete page doesn't break
    response = admin_client.get(delete_url)
    assertContains(response, str(er))
    # Check the deletion is working
    response = admin_client.post(delete_url, {"post": "yes"})
    assertRedirects(response, reverse("admin:employee_record_employeerecord_changelist"))
    assert EmployeeRecord.objects.filter(pk=er.pk).count() == 0


def test_employee_record_deletion_with_transition_logs(admin_client):
    er = factories.BareEmployeeRecordFactory()
    factories.EmployeeRecordTransitionLogFactory(employee_record=er)
    delete_url = reverse("admin:employee_record_employeerecord_delete", kwargs={"object_id": er.pk})
    # Check the delete page doesn't break
    response = admin_client.get(delete_url)
    assertContains(response, str(er))
    # Check the deletion is working
    response = admin_client.post(delete_url, {"post": "yes"})
    assertRedirects(response, reverse("admin:employee_record_employeerecord_changelist"))
    assert EmployeeRecord.objects.filter(pk=er.pk).count() == 0


def test_employee_record_deletion_with_notification(admin_client):
    ern = factories.BareEmployeeRecordUpdateNotificationFactory()
    delete_url = reverse("admin:employee_record_employeerecord_delete", kwargs={"object_id": ern.employee_record.pk})
    # Check the delete page doesn't break
    response = admin_client.get(delete_url)
    assertContains(response, str(ern))
    assertContains(response, str(ern.employee_record))
    # Check the deletion is working
    response = admin_client.post(delete_url, {"post": "yes"})
    assertRedirects(response, reverse("admin:employee_record_employeerecord_changelist"))
    assert EmployeeRecord.objects.filter(pk=ern.employee_record.pk).count() == 0


@pytest.mark.parametrize("status", Status)
def test_available_transitions(snapshot, client, status):
    superuser = ItouStaffFactory(is_superuser=True)
    rw_user = ItouStaffFactory(is_superuser=False)
    rw_user.user_permissions.add(Permission.objects.get(codename="change_employeerecord"))
    ro_user = ItouStaffFactory(is_superuser=False)
    ro_user.user_permissions.add(Permission.objects.get(codename="view_employeerecord"))

    employee_record = factories.EmployeeRecordFactory(status=status)
    url = reverse("admin:employee_record_employeerecord_change", args=[employee_record.pk])

    for user in [superuser, rw_user]:
        client.force_login(user)
        response = client.get(url)
        if status not in {Status.READY, Status.SENT, Status.MODIFICATION_PENDING, Status.MODIFICATION_SENT}:
            assert pretty_indented(parse_response_to_soup(response, "#employee-record-transitions")) == snapshot(
                name="actions"
            )
        else:
            assertNotContains(response, '<div class="submit-row" id="employee-record-transitions">')

    client.force_login(ro_user)
    response = client.get(url)
    assertNotContains(response, '<div class="submit-row" id="employee-record-transitions">')


@pytest.mark.parametrize(
    "code,previous_state",
    [("", None), ("0000", None), ("32##", Status.REJECTED), ("32##", Status.MODIFICATION_REJECTED), ("3436", None)],
)
def test_available_transitions_for_unarchive(faker, snapshot, admin_client, code, previous_state):
    employee_record = factories.EmployeeRecordFactory(status=Status.ARCHIVED, asp_processing_code=faker.numerify(code))
    if previous_state is not None:
        employee_record.logs.create(
            from_state=previous_state,
            to_state=Status.ARCHIVED,
            transition=EmployeeRecordTransition.ARCHIVE,
        )

    response = admin_client.get(reverse("admin:employee_record_employeerecord_change", args=[employee_record.pk]))
    assert pretty_indented(parse_response_to_soup(response, "#employee-record-transitions")) == snapshot()


@pytest.mark.parametrize(
    "err_code, err_message, expected",
    (
        (
            "3308",
            "error message",
            "3308/Le champ Commune de Naissance doit être en cohérence avec le code commune indiqué sur le NIR",
        ),
        (
            "3436",
            "error message",
            "3436/error message",
        ),
    ),
)
def test_asp_processing_display(admin_client, err_code, err_message, expected):
    employee_record = factories.EmployeeRecordWithProfileFactory(status=Status.SENT)
    employee_record_view_url = reverse("admin:employee_record_employeerecord_change", args=[employee_record.pk])
    employee_record.reject(code=err_code, label=err_message, archive={})
    response = admin_client.get(employee_record_view_url)
    assertContains(response, expected)


def test_asp_stats(admin_client):
    factories.EmployeeRecordWithProfileFactory(status=Status.SENT)
    factories.EmployeeRecordWithProfileFactory(status=Status.REJECTED, asp_processing_code="3441")
    factories.EmployeeRecordWithProfileFactory(status=Status.MODIFICATION_REJECTED, asp_processing_code="3442")

    record_stats_url = reverse("admin:employee_record_employeerecord_stats")
    response = admin_client.get(reverse("admin:employee_record_employeerecord_changelist"))
    assertContains(response, record_stats_url)
    response = admin_client.get(record_stats_url)
    assertContains(response, "<h2>Total : 3</h2>")
    assertContains(
        response,
        '<li><a href="/admin/employee_record/employeerecord/?status=SENT">Envoyée</a> : 1 (33.33 %)</li>',
        html=True,
    )
    assertContains(
        response,
        """\
            <li>
                <a href="/admin/employee_record/employeerecord/?status=REJECTED">En erreur</a> : 1 (33.33 %)
                    <ul>
                        <li>
                            <a href="/admin/employee_record/employeerecord/?status=REJECTED&amp;asp_processing_code=3441">3441</a> : 1 (100.00 %)
                        </li>
                    </ul>

            </li>""",  # noqa:E501
        html=True,
    )
    assertContains(
        response,
        """\
            <li>
                <a href="/admin/employee_record/employeerecord/?status=MODIFICATION_REJECTED">Mise à jour en erreur</a> : 1 (33.33 %)
                    <ul>
                        <li>
                            <a href="/admin/employee_record/employeerecord/?status=MODIFICATION_REJECTED&amp;asp_processing_code=3442">3442</a> : 1 (100.00 %)
                        </li>
                    </ul>

            </li>""",  # noqa:E501
        html=True,
    )
