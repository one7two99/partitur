"""Vorschläge: laden, prüfen, auf eine Kopie der .vil anwenden, simulieren, Status verwalten.

Grundsatz: Claude Code schlägt vor, das Tool rechnet nach. Ein Vorschlag wird nie auf die
Original-Datei angewendet; ``simulate`` rechnet Kennzahlen und Findings vorher/nachher.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .analysis import analyze
from .constraints import load_constraints
from .keycodes import TapDanceRef, iter_unknown, parse
from .model import LayoutModel, build_model
from .vil import VialFile, VilError, parse_vil

STATUSES = ("neu", "angenommen", "abgelehnt")
CATEGORIES = ("reachability", "completeness", "ergonomics", "conflict", "latency")
STATE_FILE = "state.json"


class ProposalError(ValueError):
    pass


@dataclass
class Proposal:
    data: dict[str, Any]
    path: Path | None = None

    @property
    def id(self) -> str:
        return str(self.data["id"])


# --------------------------------------------------------------------------- Laden/Prüfen


def validate(data: Any) -> list[str]:
    """Prüft gegen schemas/proposal.schema.json (ohne Abhängigkeit, Fehler auf Deutsch)."""
    errs: list[str] = []
    if not isinstance(data, dict):
        return ["Vorschlag muss ein JSON-Objekt sein"]
    for k in ("id", "title", "category", "rationale", "changes", "expected_effect", "risk"):
        if k not in data:
            errs.append(f"Pflichtfeld fehlt: {k}")
    allowed = {
        "id",
        "title",
        "category",
        "rationale",
        "addresses",
        "changes",
        "tap_dance_changes",
        "macro_changes",
        "combo_changes",
        "expected_effect",
        "risk",
        "author",
        "created",
    }
    errs += [f"unbekanntes Feld: {k}" for k in data if k not in allowed]
    pid = data.get("id", "")
    if not (isinstance(pid, str) and pid.startswith("P-") and pid[2:].isdigit()):
        errs.append(f"id {pid!r} muss die Form P-001 haben")
    if data.get("category") not in CATEGORIES:
        errs.append(f"category muss eine von {', '.join(CATEGORIES)} sein")
    for i, c in enumerate(data.get("changes", []) or []):
        miss = [k for k in ("layer", "row", "col", "from", "to") if k not in c]
        if miss:
            errs.append(f"changes[{i}]: fehlt {', '.join(miss)}")
            continue
        if not (0 <= c["layer"] <= 15 and 0 <= c["row"] <= 7 and 0 <= c["col"] <= 4):
            errs.append(f"changes[{i}]: Position außerhalb der Matrix")
    for key, n, length in (
        ("tap_dance_changes", 64, 5),
        ("combo_changes", 32, 5),
        ("macro_changes", 32, None),
    ):
        for i, c in enumerate(data.get(key, []) or []):
            if not isinstance(c, dict) or "index" not in c or "value" not in c:
                errs.append(f"{key}[{i}]: index und value erwartet")
                continue
            if not 0 <= int(c["index"]) < n:
                errs.append(f"{key}[{i}]: index {c['index']} außerhalb 0…{n - 1}")
            if length and (not isinstance(c["value"], list) or len(c["value"]) != length):
                errs.append(f"{key}[{i}]: value muss {length} Einträge haben")
    return errs


def load_proposal(path: Path) -> Proposal:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise ProposalError(f"{path.name}: nicht lesbar ({e})") from e
    errs = validate(data)
    if errs:
        raise ProposalError(f"{path.name}: " + "; ".join(errs))
    return Proposal(data, path)


def list_proposals(folder: Path) -> tuple[list[Proposal], list[dict[str, str]]]:
    props, errors = [], []
    for p in sorted(folder.glob("*.json")):
        if p.name == STATE_FILE:
            continue
        try:
            props.append(load_proposal(p))
        except ProposalError as e:
            errors.append({"file": p.name, "error": str(e)})
    return props, errors


# --------------------------------------------------------------------------- Anwenden


def apply(vil: VialFile, prop: Proposal) -> tuple[dict[str, Any], list[str]]:
    """Wendet den Vorschlag auf eine Kopie an. Gibt (neues raw-Dict, Konflikte) zurück."""
    raw = copy.deepcopy(vil.raw)
    problems: list[str] = []
    d = prop.data
    for c in d.get("changes", []):
        cur = raw["layout"][c["layer"]][c["row"]][c["col"]]
        if cur == -1:
            problems.append(f"L{c['layer']}[{c['row']},{c['col']}]: keine Taste an dieser Position")
            continue
        if cur != c["from"]:
            problems.append(
                f"L{c['layer']}[{c['row']},{c['col']}]: erwartet {c['from']}, aktuell {cur}"
            )
        raw["layout"][c["layer"]][c["row"]][c["col"]] = c["to"]
    for c in d.get("tap_dance_changes", []):
        raw["tap_dance"][c["index"]] = list(c["value"])
    for c in d.get("macro_changes", []):
        raw["macro"][c["index"]] = list(c["value"])
    for c in d.get("combo_changes", []):
        raw["combo"][c["index"]] = list(c["value"])
    # Unbekannte Keycodes im Vorschlag sind ein Fehler
    kcs = [c["to"] for c in d.get("changes", [])]
    kcs += [x for c in d.get("tap_dance_changes", []) for x in c["value"][:4]]
    kcs += [x for c in d.get("combo_changes", []) for x in c["value"]]
    for kc in kcs:
        for u in iter_unknown(parse(kc)):
            problems.append(f"unbekannter Keycode {u.raw}: {u.reason}")
    return raw, problems


def constraint_violations(vil: VialFile, prop: Proposal) -> list[str]:
    """Verstöße gegen gesperrte Layout-Constraints (Positionen/Layer)."""
    out = []
    touched = {(c["layer"], c["row"], c["col"]) for c in prop.data.get("changes", [])}
    td_used = {int(c["index"]) for c in prop.data.get("tap_dance_changes", [])}
    for cons in load_constraints():
        if not cons.locked or cons.kind != "layout":
            continue
        pos: set[tuple[int, int, int]] = {(p[0], p[1], p[2]) for p in cons.positions}
        hit = sorted(touched & pos)
        hit_layer = sorted(t for t in touched if t[0] in cons.layers and not cons.positions)
        # Tap-Dances, die auf gesperrten Positionen liegen, sind ebenfalls gesperrt
        td_hit = []
        for layer, r, c in pos:
            a = parse(vil.keycode(layer, r, c))
            if isinstance(a, TapDanceRef) and a.index in td_used:
                td_hit.append(f"TD{a.index}")
        if hit or hit_layer or td_hit:
            where = [f"L{x[0]}[{x[1]},{x[2]}]" for x in hit + hit_layer] + td_hit
            out.append(f"{cons.id} (gesperrt): {cons.title} – betrifft {', '.join(where)}")
    return out


# --------------------------------------------------------------------------- Simulieren


def _metric_delta(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "kosten_pro_zeichen",
        "layer_zugriffe_pro_1000",
        "layer_wechsel_pro_1000",
        "modifier_pro_1000",
        "tottasten_aufloesungen_pro_1000",
        "same_finger_bigramme",
        "handwechselrate",
    )
    out: dict[str, Any] = {}
    for pid in before:
        b, a = before[pid], after.get(pid, {})
        out[pid] = {
            k: {
                "vorher": b.get(k),
                "nachher": a.get(k),
                "delta": (
                    round(a[k] - b[k], 4)
                    if isinstance(a.get(k), int | float) and isinstance(b.get(k), int | float)
                    else None
                ),
            }
            for k in keys
        }
    return out


def _finding_delta(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> dict[str, Any]:
    bk = {f["id"]: f for f in before}
    ak = {f["id"]: f for f in after}
    return {
        "neu": [ak[i] for i in ak if i not in bk],
        "entfallen": [bk[i] for i in bk if i not in ak],
        "geaendert": [
            {
                "id": i,
                "vorher": bk[i]["message"],
                "nachher": ak[i]["message"],
                "severity": [bk[i]["severity"], ak[i]["severity"]],
            }
            for i in ak
            if i in bk
            and (bk[i]["message"] != ak[i]["message"] or bk[i]["severity"] != ak[i]["severity"])
        ],
    }


def _completeness_delta(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    out = {}
    for sec in before:
        b_items = {(i.get("char") or i.get("label")): i for i in before[sec]["items"]}
        changed = []
        for i in after[sec]["items"]:
            key = i.get("char") or i.get("label")
            bi = b_items.get(key)
            bc = bi["best"]["cost"] if bi and bi["best"] else None
            ac = i["best"]["cost"] if i["best"] else None
            if bi is None or bi["status"] != i["status"] or bc != ac:
                changed.append(
                    {
                        "name": key,
                        "status": [bi["status"] if bi else None, i["status"]],
                        "kosten": [bc, ac],
                        "weg": i["best"]["steps"] if i["best"] else None,
                    }
                )
        out[sec] = {
            "vorher": {k: before[sec][k] for k in ("covered", "cumbersome", "missing")},
            "nachher": {k: after[sec][k] for k in ("covered", "cumbersome", "missing")},
            "geaendert": changed,
        }
    return out


def changed_keys(before: LayoutModel, after: LayoutModel) -> list[dict[str, Any]]:
    out = []
    for li, layer in enumerate(after.layers):
        for kv in layer:
            b = before.key(li, kv.row, kv.col)
            bl = [s.to_json() for s in b.slots]
            al = [s.to_json() for s in kv.slots]
            if b.raw != kv.raw or bl != al:
                out.append(
                    {"layer": li, "row": kv.row, "col": kv.col, "vorher": b.raw, "nachher": kv.raw}
                )
    return out


def simulate(
    model: LayoutModel,
    prop: Proposal,
    mix: dict[str, float] | None = None,
    keybr_chars: list[dict[str, Any]] | None = None,
    before_report: dict[str, Any] | None = None,
) -> dict[str, Any]:
    raw, problems = apply(model.vil, prop)
    violations = constraint_violations(model.vil, prop)
    try:
        new_vil = parse_vil(raw, model.vil.path)
    except VilError as e:
        raise ProposalError(f"{prop.id}: Ergebnis ist keine gültige .vil ({e})") from e
    after_model = build_model(new_vil, model.host, model.keyboard)
    before = before_report or analyze(model, mix, keybr_chars)
    after = analyze(after_model, mix, keybr_chars)
    rule_break = [r for r in after["rules"] if not r["passed"] and r["locked"]]
    violations += [
        f"Regel {r['id']} (gesperrt) verletzt: {'; '.join(r['violations'])}" for r in rule_break
    ]
    return {
        "proposal": prop.data,
        "gueltig": not problems and not violations,
        "probleme": problems,
        "constraint_verstoesse": violations,
        "summary": {"vorher": before["summary"], "nachher": after["summary"]},
        "kennzahlen": _metric_delta(before["metrics"], after["metrics"]),
        "findings": _finding_delta(before["findings"], after["findings"]),
        "vollstaendigkeit": _completeness_delta(before["completeness"], after["completeness"]),
        "geaenderte_tasten": changed_keys(model, after_model),
        "layout_nachher": after_model.to_json(),
        "simuliert": datetime.now(UTC).isoformat(timespec="seconds"),
    }


# --------------------------------------------------------------------------- Status


def load_state(folder: Path) -> dict[str, dict[str, str]]:
    p = folder / STATE_FILE
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError:
        return {}


def set_status(folder: Path, pid: str, status: str) -> dict[str, dict[str, str]]:
    if status not in STATUSES:
        raise ProposalError(f"Status muss einer von {', '.join(STATUSES)} sein")
    state = load_state(folder)
    state[pid] = {"status": status, "geaendert": datetime.now(UTC).isoformat(timespec="seconds")}
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / (STATE_FILE + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(folder / STATE_FILE)
    return state
