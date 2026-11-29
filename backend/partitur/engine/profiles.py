"""Paths and YAML profiles (keyboard, host layouts, QMK settings)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml


def home_dir() -> Path:
    """Project root with profiles/, config/, schemas/ (/app in the container)."""
    env = os.environ.get("PARTITUR_HOME")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[3]


def data_dir() -> Path:
    """Data folder (input, corpus, cache, analysis, proposals); /data in the container."""
    env = os.environ.get("PARTITUR_DATA")
    return Path(env) if env else home_dir() / "data"


def _load_yaml(path: Path) -> Any:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


# --------------------------------------------------------------------------- Keyboard


@dataclass(frozen=True)
class PhysKey:
    row: int
    col: int
    x: float
    y: float
    rot: float
    hand: str  # L / R
    finger: str  # pinky, ring, middle, index, thumb
    row_name: str  # top, home, bottom, thumb
    column: str  # pinky, ring, middle, index, index_inner, thumb_outer, thumb_inner

    @property
    def pos(self) -> tuple[int, int]:
        return (self.row, self.col)


@dataclass(frozen=True)
class KeyboardProfile:
    id: str
    name: str
    rows: int
    cols: int
    keys: tuple[PhysKey, ...]
    effort: dict[str, Any]

    def key_at(self, row: int, col: int) -> PhysKey | None:
        for k in self.keys:
            if k.row == row and k.col == col:
                return k
        return None

    def tap_effort(self, k: PhysKey) -> float:
        tap = self.effort.get("tap", {})
        return float(tap.get(k.row_name, {}).get(k.column, 2.0))


@lru_cache(maxsize=8)
def load_keyboard(name: str = "ferris_sweep") -> KeyboardProfile:
    raw = _load_yaml(home_dir() / "profiles" / "keyboard" / f"{name}.yaml")
    keys = tuple(
        PhysKey(
            row=k["matrix"][0],
            col=k["matrix"][1],
            x=float(k["x"]),
            y=float(k["y"]),
            rot=float(k.get("rot", 0)),
            hand=k["hand"],
            finger=k["finger"],
            row_name=k["row"],
            column=k["column"],
        )
        for k in raw["keys"]
    )
    return KeyboardProfile(
        id=raw["id"],
        name=raw["name"],
        rows=raw["matrix"]["rows"],
        cols=raw["matrix"]["cols"],
        keys=keys,
        effort=raw.get("effort", {}),
    )


# --------------------------------------------------------------------------- Host


@dataclass(frozen=True)
class DeadKey:
    name: str
    space: str | None
    compose: dict[str, str]


@dataclass(frozen=True)
class HostProfile:
    id: str
    name: str
    xkb: str
    level3_key: str | None  # mod abbreviation that acts as AltGr (e.g. RALT)
    keys: dict[str, list[Any]]  # xkb name -> [base, shift, altgr, shift_altgr]
    dead_keys: dict[str, DeadKey]


def list_hosts() -> list[dict[str, Any]]:
    out = []
    for p in sorted((home_dir() / "profiles" / "host").glob("*.yaml")):
        raw = _load_yaml(p)
        out.append({"id": raw["id"], "name": raw["name"], "default": bool(raw.get("default"))})
    return out


@lru_cache(maxsize=16)
def load_host(host_id: str = "us-intl") -> HostProfile:
    path = home_dir() / "profiles" / "host" / f"{host_id}.yaml"
    if not path.exists():
        raise FileNotFoundError(f"Host profile '{host_id}' not found ({path})")
    raw = _load_yaml(path)
    dead = {
        name: DeadKey(name, d.get("space"), dict(d.get("compose") or {}))
        for name, d in (raw.get("dead_keys") or {}).items()
    }
    return HostProfile(
        id=raw["id"],
        name=raw["name"],
        xkb=raw["xkb"],
        level3_key=raw.get("level3_key"),
        keys={k: list(v) for k, v in raw["keys"].items()},
        dead_keys=dead,
    )


# --------------------------------------------------------------------------- QMK settings


@lru_cache(maxsize=1)
def load_qmk_settings_defs() -> dict[int, dict[str, Any]]:
    raw = _load_yaml(home_dir() / "profiles" / "vial" / "qmk_settings.yaml")
    return {int(k): v for k, v in raw.items()}


def describe_settings(settings: dict[int, int]) -> list[dict[str, Any]]:
    """Resolves QSIDs to readable names; bit fields are split into individual options."""
    defs = load_qmk_settings_defs()
    out: list[dict[str, Any]] = []
    for qsid, value in sorted(settings.items()):
        d = defs.get(qsid)
        if d is None:
            out.append(
                {
                    "id": qsid,
                    "group": "?",
                    "name": f"Unknown setting {qsid}",
                    "value": value,
                    "known": False,
                }
            )
            continue
        entry: dict[str, Any] = {
            "id": qsid,
            "group": d["group"],
            "name": d["name"],
            "type": d["type"],
            "value": value,
            "unit": d.get("unit"),
            "known": True,
        }
        if d["type"] == "bitfield":
            entry["flags"] = {
                text: bool(value & (1 << int(bit))) for bit, text in d["bits"].items()
            }
        elif d["type"] == "boolean":
            entry["value"] = bool(value)
        out.append(entry)
    return out
