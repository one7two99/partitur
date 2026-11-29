from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from .conftest import FIXTURES, VIL


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    (tmp_path / "input").mkdir()
    shutil.copy(VIL, tmp_path / "input" / VIL.name)
    shutil.copy(FIXTURES / "keybr_small.json", tmp_path / "input" / "typing-data.json")
    monkeypatch.setenv("PARTITUR_DATA", str(tmp_path))
    from partitur.api.app import app

    with TestClient(app) as c:
        yield c


def test_health(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}


def test_layout(client: TestClient) -> None:
    j = client.get("/api/layout").json()
    assert j["host"]["id"] == "us-intl"
    assert len(j["layers"]) == 16 and len(j["keyboard"]["keys"]) == 34
    assert j["unknown_keycodes"] == []
    assert client.get("/api/layout", params={"host": "nope"}).status_code == 404


def test_hosts(client: TestClient) -> None:
    ids = {h["id"] for h in client.get("/api/hosts").json()}
    assert {"us-intl", "us", "de"} <= ids


def test_keybr(client: TestClient) -> None:
    s = client.get("/api/keybr/summary").json()
    assert s["total_sessions"] == 5 and s["filtered"]["sessions"] == 3
    chars = client.get("/api/keybr/chars", params={"layout": "all"}).json()
    assert {c["char"] for c in chars} >= {" ", "a", "e"}


def test_analysis(client: TestClient) -> None:
    j = client.get("/api/analysis", params={"de": 50, "en": 50, "shell": 0}).json()
    assert j["mix"] == {"de": 0.5, "en": 0.5}
    assert {f["hypothesis"] for f in j["findings"] if f.get("hypothesis")} >= {"B1", "B5"}
    assert j["completeness"]["de"]["missing"] == 0


def test_typing_and_proposals(client: TestClient, tmp_path: Path) -> None:
    t = client.get("/api/typing", params={"layout": "all", "last": 0}).json()
    assert {"heatmap", "weaknesses", "trends", "td_effect"} <= set(t)
    assert client.get("/api/proposals").json() == {"proposals": [], "errors": []}
    props = tmp_path / "proposals"
    props.mkdir()
    (props / "P-001.json").write_text(
        json.dumps(
            {
                "id": "P-001",
                "title": "° on L1",
                "category": "completeness",
                "rationale": "r",
                "expected_effect": "e",
                "risk": "r",
                "changes": [
                    {"layer": 1, "row": 4, "col": 3, "from": "KC_NO", "to": "RSA(KC_SCOLON)"}
                ],
            }
        )
    )
    lst = client.get("/api/proposals").json()["proposals"]
    assert lst[0]["id"] == "P-001" and lst[0]["valid"] is True
    sim = client.get("/api/proposals/P-001").json()
    assert sim["status"] == "new" and sim["changed_keys"][0]["after"] == "RSA(KC_SCOLON)"
    r = client.post("/api/proposals/P-001/status", json={"status": "accepted"})
    assert r.json()["status"] == "accepted"
    # legacy German value is still accepted and stored in English
    r = client.post("/api/proposals/P-001/status", json={"status": "abgelehnt"})
    assert r.json()["status"] == "rejected"
    assert client.post("/api/proposals/P-001/status", json={"status": "x"}).status_code == 422
    assert client.get("/api/proposals/P-999").status_code == 404


def test_export_api(client: TestClient, tmp_path: Path) -> None:
    assert client.get("/api/export/preview").status_code == 422  # nothing accepted
    props = tmp_path / "proposals"
    props.mkdir(exist_ok=True)
    (props / "P-001.json").write_text(
        json.dumps(
            {
                "id": "P-001",
                "title": "° on L1",
                "category": "completeness",
                "rationale": "r",
                "expected_effect": "e",
                "risk": "r",
                "changes": [
                    {"layer": 1, "row": 4, "col": 3, "from": "KC_NO", "to": "RSA(KC_SCOLON)"}
                ],
            }
        )
    )
    client.post("/api/proposals/P-001/status", json={"status": "accepted"})
    pre = client.get("/api/export/preview").json()
    assert pre["version_new"] == "1.13.0" and pre["level"] == "minor"
    r = client.post("/api/export", json={"bump": None}).json()
    assert r["files"] == ["cadence_v1_13_0.vil", "CHANGELOG-v1.13.0.md"]
    names = [f["name"] for f in client.get("/api/export/files").json()]
    assert "cadence_v1_13_0.vil" in names
    vil = client.get("/api/export/files/cadence_v1_13_0.vil")
    assert vil.status_code == 200 and vil.json()["layout"][1][4][3] == "RSA(KC_SCOLON)"
    assert client.get("/api/export/files/..%2Fpasswd.vil").status_code == 404
