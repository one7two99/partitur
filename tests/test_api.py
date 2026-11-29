from __future__ import annotations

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
