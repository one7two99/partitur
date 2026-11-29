"""Häufigkeitsmodelle (Zeichen und Bigramme) und ihre Mischung."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from .profiles import home_dir

PROFILES = ("de", "en", "shell")
DEFAULT_MIX = {"de": 0.4, "en": 0.3, "shell": 0.3}


@dataclass(frozen=True)
class FreqTable:
    id: str
    name: str
    chars: dict[str, float]  # Wahrscheinlichkeit pro Zeichen (Summe 1)
    bigrams: dict[str, float]  # Wahrscheinlichkeit pro Bigramm (bezogen auf alle Bigramme)
    sources: Any


@lru_cache(maxsize=8)
def load_freq(pid: str) -> FreqTable:
    path = home_dir() / "profiles" / "frequencies" / f"{pid}.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    tc, tb = raw["total_chars"], raw["total_bigrams"]
    return FreqTable(
        id=raw["id"],
        name=raw["name"],
        chars={k: v / tc for k, v in raw["chars"].items()},
        bigrams={k: v / tb for k, v in raw["bigrams"].items()},
        sources=raw.get("sources"),
    )


def normalize_mix(mix: dict[str, float] | None) -> dict[str, float]:
    mix = {k: max(0.0, float(v)) for k, v in (mix or DEFAULT_MIX).items() if k in PROFILES}
    total = sum(mix.values())
    if total <= 0:
        return dict(DEFAULT_MIX)
    return {k: v / total for k, v in mix.items() if v > 0}


def mixed(mix: dict[str, float] | None = None) -> FreqTable:
    weights = normalize_mix(mix)
    chars: dict[str, float] = {}
    bigrams: dict[str, float] = {}
    for pid, w in weights.items():
        t = load_freq(pid)
        for k, v in t.chars.items():
            chars[k] = chars.get(k, 0.0) + w * v
        for k, v in t.bigrams.items():
            bigrams[k] = bigrams.get(k, 0.0) + w * v
    label = " / ".join(f"{pid.upper()} {round(100 * w)} %" for pid, w in weights.items())
    return FreqTable("mix", label, chars, bigrams, weights)
