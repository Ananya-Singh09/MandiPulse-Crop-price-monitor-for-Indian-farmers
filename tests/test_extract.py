import json

import pytest

from mandipulse import extract


class FakeResponse:
    def __init__(self, status_code, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text or json.dumps(self._payload)

    def json(self):
        return self._payload


def _client():
    return extract.DataGovClient("SECRET-KEY", "https://api.data.gov.in/resource", "abc", page_size=2)


def test_fetch_follows_pagination(monkeypatch):
    pages = [
        FakeResponse(200, {"total": 3, "records": [{"market": "A"}, {"market": "B"}]}),
        FakeResponse(200, {"total": 3, "records": [{"market": "C"}]}),
    ]
    calls = []

    def fake_get(url, params, timeout):
        calls.append(params)
        return pages.pop(0)

    client = _client()
    monkeypatch.setattr(client.session, "get", fake_get)
    records = client.fetch({"commodity": "Onion"})

    assert [r["market"] for r in records] == ["A", "B", "C"]
    assert [c["offset"] for c in calls] == [0, 2]
    assert calls[0]["filters[commodity]"] == "Onion"


def test_error_message_does_not_leak_api_key(monkeypatch):
    client = _client()
    monkeypatch.setattr(client.session, "get", lambda url, params, timeout: FakeResponse(403, text="Forbidden"))
    with pytest.raises(RuntimeError) as exc:
        client.fetch({})
    assert "SECRET-KEY" not in str(exc.value)


def test_retries_then_succeeds(monkeypatch):
    responses = [FakeResponse(503), FakeResponse(200, {"total": 1, "records": [{"market": "A"}]})]
    client = _client()
    monkeypatch.setattr(client.session, "get", lambda url, params, timeout: responses.pop(0))
    monkeypatch.setattr(extract.time, "sleep", lambda s: None)
    assert len(client.fetch({})) == 1


def test_save_and_import_csv(tmp_path):
    csv_file = tmp_path / "onion_up.csv"
    csv_file.write_text("District Name,Market Name,Commodity,Modal Price (Rs./Quintal)\nAgra,Agra,Onion,1800\n")
    out = extract.import_csv(csv_file, tmp_path / "bronze", state="Uttar Pradesh")
    row = json.loads(out.read_text().splitlines()[0])
    assert row["Market Name"] == "Agra"
    assert row["_source"] == "csv"
    assert row["_request_state"] == "Uttar Pradesh"
