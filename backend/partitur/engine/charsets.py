"""Referenz-Zeichensätze, Funktionen und Shortcuts für die Vollständigkeitsprüfung."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import yaml

from .profiles import home_dir


@dataclass(frozen=True)
class Charset:
    id: str
    name: str
    groups: dict[str, str]

    @property
    def chars(self) -> list[str]:
        seen: list[str] = []
        for g in self.groups.values():
            for c in g:
                if c not in seen:
                    seen.append(c)
        return seen

    def group_of(self, c: str) -> str:
        return next((g for g, cs in self.groups.items() if c in cs), "?")


def _load(name: str) -> Any:
    path = home_dir() / "profiles" / "charsets" / f"{name}.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=8)
def load_charset(cid: str) -> Charset:
    raw = _load(cid)
    return Charset(raw["id"], raw["name"], dict(raw["groups"]))


@lru_cache(maxsize=1)
def load_functions() -> list[dict[str, Any]]:
    return list(_load("functions")["items"])


@lru_cache(maxsize=1)
def load_shortcuts() -> list[dict[str, Any]]:
    return list(_load("shortcuts")["items"])
