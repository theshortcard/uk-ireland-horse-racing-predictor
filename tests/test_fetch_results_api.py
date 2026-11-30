from __future__ import annotations

import hashlib
import json

import pytest

import src.fetch_results_api as fetcher


class FakeResponse:
    status = 200

    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit=-1):
        return self.body[:limit]


def test_saves_raw_response_and_key_free_metadata(tmp_path, monkeypatch):
    body = b'{"meta":{"plan":"free"},"data":[{"race_id":"abc"}]}'
    seen = {}

    def fake_urlopen(request, timeout):
        seen["key"] = request.get_header("X-api-key")
        seen["timeout"] = timeout
        return FakeResponse(body)

    monkeypatch.setattr(fetcher, "urlopen", fake_urlopen)
    raw_path, meta_path = fetcher.fetch_snapshot("secret-token", tmp_path)

    assert raw_path.read_bytes() == body
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    assert metadata["sha256"] == hashlib.sha256(body).hexdigest()
    assert "secret-token" not in meta_path.read_text(encoding="utf-8")
    assert seen == {"key": "secret-token", "timeout": 30}


def test_rejects_api_error_payload(tmp_path, monkeypatch):
    monkeypatch.setattr(fetcher, "urlopen", lambda *a, **k: FakeResponse(b'{"error":{"code":"bad_key"}}'))
    with pytest.raises(RuntimeError, match="API returned an error"):
        fetcher.fetch_snapshot("key", tmp_path)


def test_rejects_missing_data_field(tmp_path, monkeypatch):
    monkeypatch.setattr(fetcher, "urlopen", lambda *a, **k: FakeResponse(b'{"meta":{}}'))
    with pytest.raises(RuntimeError, match="documented 'data' field"):
        fetcher.fetch_snapshot("key", tmp_path)


def test_rejects_invalid_json(tmp_path, monkeypatch):
    monkeypatch.setattr(fetcher, "urlopen", lambda *a, **k: FakeResponse(b"not json"))
    with pytest.raises(RuntimeError, match="valid JSON"):
        fetcher.fetch_snapshot("key", tmp_path)


def test_rejects_empty_key(tmp_path):
    with pytest.raises(ValueError, match="empty"):
        fetcher.fetch_snapshot("", tmp_path)


def test_fetches_only_settled_gb_ire_races_and_writes_manifest(tmp_path, monkeypatch):
    meetings = [
        {"region": "GB", "races": [
            {"race_id": "rc_GB1", "course": "Carlisle", "date": "2026-11-29", "result_available": True},
            {"race_id": "rc_GB2", "course": "Carlisle", "date": "2026-11-29", "result_available": False},
        ]},
        {"region": "IRE", "races": [
            {"race_id": "rc_IR1", "course": "Fairyhouse", "date": "2026-11-29", "result_available": True},
        ]},
        {"region": "USA", "races": [
            {"race_id": "rc_US1", "course": "Belmont", "date": "2026-11-29", "result_available": True},
        ]},
    ]
    snapshot = tmp_path / "index.json"
    snapshot.write_text(json.dumps({"data": meetings}), encoding="utf-8")
    calls = []

    def fake_urlopen(request, timeout):
        calls.append(request.full_url)
        return FakeResponse(b'{"data":{"race_id":"ok","runners":[]}}')

    monkeypatch.setattr(fetcher, "urlopen", fake_urlopen)
    monkeypatch.setattr(fetcher.time, "sleep", lambda _: None)
    manifest_path = fetcher.fetch_gb_ire_race_results("key", snapshot, tmp_path)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["detail_requests"] == 2
    assert manifest["total_requests"] == 3
    assert {item["region"] for item in manifest["results"]} == {"GB", "IRE"}
    assert len(calls) == 2
    assert all("/v1/races/rc_" in url and url.endswith("/result") for url in calls)


def test_refuses_to_exceed_daily_request_limit_before_fetching(tmp_path, monkeypatch):
    snapshot = tmp_path / "index.json"
    snapshot.write_text(json.dumps({"data": [{
        "region": "GB",
        "races": [
            {"race_id": f"rc_R{i}", "result_available": True}
            for i in range(3)
        ],
    }]}), encoding="utf-8")
    calls = []
    monkeypatch.setattr(fetcher, "urlopen", lambda *a, **k: calls.append(a[0].full_url))
    with pytest.raises(RuntimeError, match="exceeding the safe daily allowance"):
        fetcher.fetch_gb_ire_race_results("key", snapshot, tmp_path, max_requests=2)
    assert calls == []
