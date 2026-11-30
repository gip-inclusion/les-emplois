import datetime

from itou.utils.apis.cnav import (
    CNAVRelayApiClient,
    InterOpsResult,
    PersonalInfos,
    get_client,
)


class TestDataclassFromDict:
    def test_personal_infos_full(self):
        data = {
            "number": "1234567890123",
            "sex_code": 1,
            "birth_date": "1990-01-01",
            "birth_place": "75056",
            "death_date": None,
            "number_history": ["1234567890124"],
            "first_names": {"accented": ["John"], "filtered": ["John"]},
            "birth_name": {"accented": "Doe", "filtered": "Doe"},
            "common_name": {"accented": "Doe", "filtered": "Doe"},
            "marital_name": None,
        }
        infos = PersonalInfos.from_dict(data)
        assert infos.number == "1234567890123"
        assert infos.sex_code == 1
        assert infos.birth_date == "1990-01-01"
        assert infos.birth_place == "75056"
        assert infos.number_history == ["1234567890124"]
        assert infos.first_names.filtered == ["John"]
        assert infos.birth_name.filtered == "Doe"
        assert infos.marital_name is None

    def test_personal_infos_minimal(self):
        infos = PersonalInfos.from_dict({"number": "1234567890123"})
        assert infos.number == "1234567890123"
        assert infos.sex_code is None
        assert infos.birth_date is None
        assert infos.birth_place is None
        assert infos.number_history == []
        assert infos.first_names is None
        assert infos.birth_name is None

    def test_interops_result_with_infos(self):
        data = {
            "result_code": 0,
            "result_label": "OK",
            "infos": {"number": "1234567890123"},
        }
        result = InterOpsResult.from_dict(data)
        assert result.result_code == 0
        assert result.result_label == "OK"
        assert result.infos is not None
        assert result.infos.number == "1234567890123"

    def test_interops_result_without_infos(self):
        data = {"result_code": 1, "result_label": "Not found", "infos": None}
        result = InterOpsResult.from_dict(data)
        assert result.result_code == 1
        assert result.infos is None


def test_identity_KO_response(respx_mock):
    client = CNAVRelayApiClient(relay_url="https://relay.example.com/", relay_token="secret-token")
    respx_mock.post("https://relay.example.com").respond(
        200, json={"result_code": 9000, "result_label": "KO Fonctionnel", "infos": None}
    )
    result = client.identity(
        number="1234567890123",
        name="Doe",
        first_names="John",
        sex_code=1,
        birth_date=datetime.date(1990, 1, 1),
    )
    assert result.result_code == 9000
    assert result.result_label == "KO Fonctionnel"
    assert result.infos is None
    [api_call] = respx_mock.calls
    assert api_call.request.headers["Authorization"] == "Token secret-token"


def test_identity_OK_response(respx_mock):
    client = CNAVRelayApiClient(relay_url="https://relay.example.com/", relay_token="secret-token")
    respx_mock.post("https://relay.example.com").respond(
        200,
        json={
            "infos": {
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
            },
            "result_code": 1000,
            "result_label": "Résultat OK",
        },
    )

    result = client.identity(
        number="1540629232963",
        name="Millet",
        birth_date=datetime.date(1990, 1, 1),
    )
    assert result.result_code == 1000
    assert result.result_label == "Résultat OK"
    assert isinstance(result.infos, PersonalInfos)
    assert result.infos.number == "1540629232963"


def test_get_client(settings):
    settings.API_RELAY_CNAV = {"RELAY_URL": "https://relay.test/", "RELAY_TOKEN": "test-token"}
    client = get_client()
    assert isinstance(client, CNAVRelayApiClient)
    assert client.relay_url == "https://relay.test/"
    assert client.relay_token == "test-token"
