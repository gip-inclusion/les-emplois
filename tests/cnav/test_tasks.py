import datetime

from django.utils import timezone

from itou.cnav.tasks import _record_to_payload, retrieve_cnav_infos
from itou.users.enums import Title
from tests.cnav.factories import CNAVRecordFactory


class TestRecordToPayload:
    def test_full_payload(self):
        record = CNAVRecordFactory(
            input_nir="123456789012345",
            input_last_name="Doe",
            input_first_name="John",
            input_title=Title.M,
            input_birthdate=datetime.date(1990, 1, 1),
        )
        payload = _record_to_payload(record)
        assert payload["number"] == "1234567890123"  # truncated to 13 chars
        assert payload["name"] == "Doe"
        assert payload["first_names"] == "John"
        assert payload["sex_code"] == 1
        assert payload["birth_date"] == datetime.date(1990, 1, 1)

    def test_mme_sex_code(self):
        record = CNAVRecordFactory(input_title=Title.MME)
        payload = _record_to_payload(record)
        assert payload["sex_code"] == 2


class TestRetrieveCnavInfos:
    def test_record_not_found(self):
        # Should not raise
        retrieve_cnav_infos(record_pk="00000000-0000-0000-0000-000000000000")

    def test_already_processed(self, respx_mock):
        record = CNAVRecordFactory(result_code=9000, result_label="KO Fonctionnel")
        retrieve_cnav_infos(record_pk=record.pk)
        assert respx_mock.calls == []

    def test_successful_retrieval(self, settings, respx_mock):
        settings.API_RELAY_CNAV = {"RELAY_URL": "https://relay.test/", "RELAY_TOKEN": "test-token"}
        personal_infos = {
            "birth_date": "1954-06-27",
            "birth_name": {"accented": "MILLET", "filtered": "MILLET"},
            "birth_place": "29232",
            "common_name": {"accented": None, "filtered": "DUVAL"},
            "death_date": "2022-03-10",
            "first_names": {
                "accented": ["Emmanuel", "Imile", "Pierre"],
                "filtered": ["EMMANUEL", "IMILE", "PIERRE"],
            },
            "marital_name": None,
            "number": "1540629232963",
            "number_history": ["1540629232963"],
            "sex_code": 1,
        }
        respx_mock.post("https://relay.test").respond(
            200,
            json={
                "infos": personal_infos,
                "result_code": 1000,
                "result_label": "Résultat OK",
            },
        )
        record = CNAVRecordFactory(result_code=None, result_label="")
        retrieve_cnav_infos(record_pk=record.pk)
        record.refresh_from_db()
        assert record.result_code == 1000
        assert record.result_label == "Résultat OK"
        assert record.result_infos == personal_infos
        assert record.last_attempt_at is not None

    def test_rate_limit_429(self, settings, respx_mock):
        settings.API_RELAY_CNAV = {"RELAY_URL": "https://relay.test/", "RELAY_TOKEN": "test-token"}
        respx_mock.post("https://relay.test").respond(429, headers={"Retry-After": "120"})
        record = CNAVRecordFactory(result_code=None, result_label="")

        retrieve_cnav_infos(record_pk=record.pk)
        record.refresh_from_db()
        assert record.last_attempt_at is not None
        assert record.next_attempt_at is not None
        assert record.next_attempt_at > timezone.now()
        assert (
            datetime.timedelta(seconds=120)
            < record.next_attempt_at - record.last_attempt_at
            < datetime.timedelta(seconds=3600)  # Default back off
        )
        assert record.result_code is None
