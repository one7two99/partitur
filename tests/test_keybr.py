from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from partitur.engine.keybr import Filter, KeybrError, KeybrStore, build_cache, parse_sessions

from .conftest import FIXTURES

SRC = FIXTURES / "keybr_small.json"


def test_sorted_by_timestamp() -> None:
    sessions = parse_sessions(json.loads(SRC.read_text()))
    ts = [s.timestamp for s in sessions]
    assert ts == sorted(ts)
    assert sessions[0].layout == "en-colemak"
    assert sessions[-1].wpm == pytest.approx(62.0)


def test_missing_field() -> None:
    data = json.loads(SRC.read_text())
    del data[2]["speed"]
    with pytest.raises(KeybrError, match="Session 2.*speed"):
        parse_sessions(data)


@pytest.fixture()
def store(tmp_path: Path) -> KeybrStore:
    src = tmp_path / "typing-data.json"
    shutil.copy(SRC, src)
    cache = tmp_path / "cache" / "keybr.sqlite"
    assert build_cache(src, cache) is True
    assert build_cache(src, cache) is False  # Cache wird wiederverwendet
    return KeybrStore(cache)


def test_layout_filter(store: KeybrStore) -> None:
    s = store.summary()
    assert s["total_sessions"] == 5
    assert s["filtered"]["sessions"] == 3  # Standardfilter en-colemak-dh-matrix
    assert store.summary(Filter(layout=None))["filtered"]["sessions"] == 5
    assert store.summary(Filter(text_types=("generated",)))["filtered"]["sessions"] == 1
    assert store.summary(Filter(since="2026-01-01"))["filtered"]["sessions"] == 2
    assert store.summary(Filter(last_n=1))["filtered"]["last"].startswith("2026-11-29")


def test_char_stats_weighted(store: KeybrStore) -> None:
    stats = {r["char"]: r for r in store.char_stats()}
    # Space: (20*300 + 10*200 + 4*250) / 34
    assert stats[" "]["ms"] == pytest.approx((20 * 300 + 10 * 200 + 4 * 250) / 34)
    assert stats["a"]["hits"] == 20 and stats["a"]["misses"] == 2
    assert stats["q"]["error_rate"] == pytest.approx(1 / 3)
    assert "e" not in stats  # nur en-colemak
