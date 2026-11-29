"""Bewusste Designentscheidungen und Regeln aus config/constraints.yaml."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .profiles import home_dir


@dataclass(frozen=True)
class Constraint:
    id: str
    kind: str  # layout | rule | goal
    title: str
    locked: bool
    layers: tuple[int, ...] = ()
    positions: tuple[tuple[int, int, int], ...] = ()
    check: str | None = None
    charsets: tuple[str, ...] = ()
    extra: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "id": self.id,
            "kind": self.kind,
            "title": self.title,
            "locked": self.locked,
        }
        if self.layers:
            d["layers"] = list(self.layers)
        if self.positions:
            d["positions"] = [list(p) for p in self.positions]
        if self.check:
            d["check"] = self.check
        if self.charsets:
            d["charsets"] = list(self.charsets)
        return d


def load_constraints(path: Path | None = None) -> list[Constraint]:
    path = path or home_dir() / "config" / "constraints.yaml"
    if not path.exists():
        return []
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out = []
    for c in raw.get("constraints", []):
        known = {"id", "kind", "title", "locked", "layers", "positions", "check", "charsets"}
        out.append(
            Constraint(
                id=c["id"],
                kind=c.get("kind", "layout"),
                title=c["title"],
                locked=bool(c.get("locked", False)),
                layers=tuple(c.get("layers", [])),
                positions=tuple(tuple(p) for p in c.get("positions", [])),
                check=c.get("check"),
                charsets=tuple(c.get("charsets", [])),
                extra={k: v for k, v in c.items() if k not in known},
            )
        )
    return out


def by_id(cs: list[Constraint], cid: str) -> Constraint | None:
    return next((c for c in cs if c.id == cid), None)
