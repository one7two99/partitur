"""Export angenommener Vorschläge als gepatchte .vil plus Changelog (Phase 4).

- Die Vorschläge werden nacheinander auf eine Kopie angewendet; alle übrigen Felder
  (inkl. ``uid``, ``settings``, Feldreihenfolge) bleiben unverändert.
- Serialisierung wie vial-gui (``json.dumps``), daher byte-identisch, wenn nichts geändert wird.
- Die neue Version folgt den Regeln aus Cadence ``VERSIONING.md`` (Vorschlag, überschreibbar).
"""

from __future__ import annotations

import copy
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from .host import describe
from .keycodes import TapDanceRef, parse
from .model import LayoutModel, build_model
from .proposals import Proposal, apply
from .vil import dump_vil, parse_vil

LEVELS = ("patch", "minor", "major")
VERSION_RE = re.compile(r"^(?P<stem>.*?)[_-]v(?P<maj>\d+)[_.](?P<min>\d+)[_.](?P<pat>\d+)$")


class ExportError(ValueError):
    pass


# --------------------------------------------------------------------------- Diff


def vil_diff(a: dict[str, Any], b: dict[str, Any]) -> list[dict[str, Any]]:
    """Semantischer Unterschied zweier .vil-Dicts, feldgenau."""
    out: list[dict[str, Any]] = []
    for key in sorted(set(a) | set(b)):
        va, vb = a.get(key), b.get(key)
        if va == vb:
            continue
        if key == "layout" and isinstance(va, list) and isinstance(vb, list):
            for li, (la, lb) in enumerate(zip(va, vb, strict=True)):
                for ri, (ra, rb) in enumerate(zip(la, lb, strict=True)):
                    for ci, (ka, kb) in enumerate(zip(ra, rb, strict=True)):
                        if ka != kb:
                            out.append(
                                {
                                    "area": "layout",
                                    "layer": li,
                                    "row": ri,
                                    "col": ci,
                                    "before": ka,
                                    "after": kb,
                                }
                            )
        elif (
            key in ("tap_dance", "macro", "combo", "key_override", "alt_repeat_key")
            and isinstance(va, list)
            and isinstance(vb, list)
            and len(va) == len(vb)
        ):
            for i, (xa, xb) in enumerate(zip(va, vb, strict=True)):
                if xa != xb:
                    out.append({"area": key, "index": i, "before": xa, "after": xb})
        elif key == "settings" and isinstance(va, dict) and isinstance(vb, dict):
            for sk in sorted(set(va) | set(vb), key=lambda x: int(x) if str(x).isdigit() else 0):
                if va.get(sk) != vb.get(sk):
                    out.append(
                        {"area": "settings", "id": sk, "before": va.get(sk), "after": vb.get(sk)}
                    )
        else:
            out.append({"area": key, "before": va, "after": vb})
    return out


# --------------------------------------------------------------------------- Version


@dataclass(frozen=True)
class Version:
    stem: str
    major: int
    minor: int
    patch: int

    @property
    def dotted(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"

    @property
    def filename(self) -> str:
        return f"{self.stem}_v{self.major}_{self.minor}_{self.patch}.vil"

    def bump(self, level: str) -> Version:
        if level == "major":
            return Version(self.stem, self.major + 1, 0, 0)
        if level == "minor":
            return Version(self.stem, self.major, self.minor + 1, 0)
        return Version(self.stem, self.major, self.minor, self.patch + 1)


def parse_version(filename: str) -> Version:
    m = VERSION_RE.match(Path(filename).stem)
    if not m:
        raise ExportError(f"{filename}: keine Version im Dateinamen (erwartet …_v1_12_3.vil)")
    return Version(m["stem"], int(m["maj"]), int(m["min"]), int(m["pat"]))


def classify(model: LayoutModel, diff: list[dict[str, Any]]) -> tuple[str, list[str]]:
    """Versionsstufe nach Cadence VERSIONING.md (Vorschlag)."""
    level, reasons = "patch", []

    def raise_to(lv: str, why: str) -> None:
        nonlocal level
        reasons.append(f"{lv.upper()}: {why}")
        if LEVELS.index(lv) > LEVELS.index(level):
            level = lv

    base_tds = {
        a.index
        for kv in model.layers[0]
        if (a := parse(kv.raw)) is not None and isinstance(a, TapDanceRef)
    }
    for d in diff:
        if d["area"] == "layout":
            where = f"L{d['layer']}[{d['row']},{d['col']}]"
            kv = model.key(d["layer"], d["row"], d["col"])
            if d["layer"] == 0:
                if kv.phys.row_name == "thumb":
                    raise_to("major", f"{where}: Daumentaste ändert sich")
                elif any(s.output.kind == "layer" for s in kv.slots):
                    raise_to("major", f"{where}: Layer-Zugangstaste ändert sich")
                else:
                    raise_to("major", f"{where}: Basis-Layer ändert sich")
            elif d["before"] in ("KC_NO", "KC_TRNS"):
                raise_to("minor", f"{where}: leere Position bekommt erstmals eine Belegung")
            else:
                raise_to(
                    "major" if _is_layer_key(d["before"]) else "patch",
                    f"{where}: Belegung geändert",
                )
        elif d["area"] == "tap_dance":
            was_empty = all(x == "KC_NO" for x in d["before"][:4])
            if was_empty:
                raise_to("minor", f"TD({d['index']}) neu definiert")
            elif d["index"] in base_tds and d["before"][:4] != d["after"][:4]:
                raise_to("major", f"TD({d['index']}) liegt auf L0: Basis-Layer ändert sich")
            elif d["before"][:4] == d["after"][:4]:
                raise_to("patch", f"TD({d['index']}): Tapping Term angepasst")
            else:
                raise_to("patch", f"TD({d['index']}) geändert")
        elif d["area"] == "macro":
            raise_to(
                "minor" if not d["before"] else "patch",
                f"M{d['index']} {'neu belegt' if not d['before'] else 'korrigiert'}",
            )
        elif d["area"] == "combo":
            empty = all(x == "KC_NO" for x in d["before"])
            raise_to(
                "minor" if empty else "patch",
                f"Combo {d['index']} {'neu' if empty else 'geändert'}",
            )
        else:
            raise_to("patch", f"{d['area']} geändert")
    return level, reasons


def _is_layer_key(raw: Any) -> bool:
    return isinstance(raw, str) and bool(re.match(r"^(MO|LT\d*|TG|TO|TT|OSL|DF)\(", raw))


# --------------------------------------------------------------------------- Changelog


def _pos_name(model: LayoutModel, layer: int, row: int, col: int) -> str:
    base = model.key(0, row, col)
    tap = base.slot("tap")
    lab = tap.output.label if tap and tap.output.label else f"[{row},{col}]"
    if tap and tap.output.kind == "char" and len(lab) == 1:
        lab = lab.upper()
    return f"L{layer} {lab}-pos"


def _kc(model: LayoutModel, raw: Any) -> str:
    if raw in (None, -1):
        return "–"
    a = parse(raw)
    o = describe(a, model.host, macros=model.vil.macros)
    shown = o.label or o.text
    if raw in ("KC_NO",):
        return "`KC_NO` (empty)"
    if o.kind == "dead":
        return f"`{raw}` ({shown}, dead key)"
    if shown and shown != raw:
        return f"`{raw}` ({shown})"
    return f"`{raw}`"


def _td(model: LayoutModel, v: list[Any]) -> str:
    names = ("tap", "hold", "double", "tap-hold")
    parts = [f"{n} = {_kc(model, x)}" for n, x in zip(names, v[:4], strict=False) if x != "KC_NO"]
    return (", ".join(parts) or "empty") + f", {v[4]} ms"


def build_changelog(
    model: LayoutModel,
    old: Version,
    new: Version,
    props: list[Proposal],
    per_prop: list[list[dict[str, Any]]],
    level: str,
    reasons: list[str],
    sims: dict[str, dict[str, Any]] | None = None,
) -> str:
    L = [f"## [{new.dotted}] — {date.today().isoformat()}", ""]
    titles = ", ".join(f"{p.id} ({p.data['title']})" for p in props)
    L.append(
        f"Generated with Partitur from accepted proposals: {titles}. "
        f"Version bump: **{level.upper()}**."
    )
    L.append("")
    for p, diff in zip(props, per_prop, strict=True):
        kind = (
            "Added"
            if diff
            and all(
                (d["area"] == "layout" and d["before"] in ("KC_NO", "KC_TRNS"))
                or (
                    d["area"] in ("tap_dance", "combo")
                    and all(x == "KC_NO" for x in d["before"][:4])
                )
                or (d["area"] == "macro" and not d["before"])
                for d in diff
            )
            else "Changed"
        )
        L.append(f"### {kind} — {p.data['title']} ({p.id})")
        L.append("")
        L.append(f"| Position | v{old.dotted} | v{new.dotted} |")
        L.append("|---|---|---|")
        for d in diff:
            if d["area"] == "layout":
                L.append(
                    f"| {_pos_name(model, d['layer'], d['row'], d['col'])} "
                    f"| {_kc(model, d['before'])} | {_kc(model, d['after'])} |"
                )
            elif d["area"] == "tap_dance":
                L.append(
                    f"| TD({d['index']}) | {_td(model, d['before'])} | {_td(model, d['after'])} |"
                )
            elif d["area"] == "macro":
                L.append(f"| M{d['index']} | `{d['before']}` | `{d['after']}` |")
            elif d["area"] == "combo":
                L.append(f"| Combo {d['index']} | `{d['before']}` | `{d['after']}` |")
            else:
                L.append(f"| {d['area']} | `{d.get('before')}` | `{d.get('after')}` |")
        L.append("")
        L.append(p.data["rationale"])
        L.append("")
        L.append(f"- **Expected effect:** {p.data['expected_effect']}")
        L.append(f"- **Risk:** {p.data['risk']}")
        sim = (sims or {}).get(p.id)
        if sim:
            sb, sa = sim["summary"]["vorher"], sim["summary"]["nachher"]
            cost = sim["kennzahlen"]["mix"]["kosten_pro_zeichen"]
            L.append(
                f"- **Partitur check:** findings {sb['error']}/{sb['warn']}/{sb['info']} → "
                f"{sa['error']}/{sa['warn']}/{sa['info']} (error/warn/info), "
                f"cost per char {cost['vorher']} → {cost['nachher']}"
            )
        L.append("")
    L.append("### Version rationale")
    L.append("")
    L += [f"- {r}" for r in reasons]
    L.append("")
    return "\n".join(L)


# --------------------------------------------------------------------------- Export


@dataclass
class ExportResult:
    version_old: str
    version_new: str
    level: str
    level_suggested: str
    reasons: list[str]
    proposals: list[str]
    diff: list[dict[str, Any]]
    vil_text: str
    changelog: str
    filename: str
    files: list[str] = field(default_factory=list)

    def to_json(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if k != "vil_text"}


def build_export(
    model: LayoutModel,
    props: list[Proposal],
    level: str | None = None,
    sims: dict[str, dict[str, Any]] | None = None,
) -> ExportResult:
    if not props:
        raise ExportError("Keine angenommenen Vorschläge – nichts zu exportieren")
    if model.vil.path is None:
        raise ExportError("Quelldatei unbekannt")
    old = parse_version(model.vil.path.name)
    raw: dict[str, Any] = copy.deepcopy(model.vil.raw)
    per_prop: list[list[dict[str, Any]]] = []
    for p in sorted(props, key=lambda x: x.id):
        current = parse_vil(raw, model.vil.path)
        new_raw, problems = apply(current, p)
        if problems:
            raise ExportError(f"{p.id} lässt sich nicht sauber anwenden: " + "; ".join(problems))
        per_prop.append(vil_diff(raw, new_raw))
        raw = new_raw
    diff = vil_diff(model.vil.raw, raw)
    suggested, reasons = classify(model, diff)
    lv = level or suggested
    if lv not in LEVELS:
        raise ExportError(f"Versionsstufe muss eine von {', '.join(LEVELS)} sein")
    new = old.bump(lv)
    # Ergebnis muss wieder eine gültige .vil sein und alle Keycodes kennen
    final = parse_vil(json.loads(dump_vil(raw)), model.vil.path)
    unknown = build_model(final, model.host, model.keyboard).unknown_keycodes()
    if unknown:
        raise ExportError(f"Unbekannte Keycodes im Ergebnis: {unknown}")
    changelog = build_changelog(
        model, old, new, sorted(props, key=lambda x: x.id), per_prop, lv, reasons, sims
    )
    return ExportResult(
        old.dotted,
        new.dotted,
        lv,
        suggested,
        reasons,
        [p.id for p in sorted(props, key=lambda x: x.id)],
        diff,
        dump_vil(raw),
        changelog,
        new.filename,
    )


def write_export(result: ExportResult, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    vil = out_dir / result.filename
    md = out_dir / f"CHANGELOG-v{result.version_new}.md"
    if vil.exists():
        raise ExportError(f"{vil.name} existiert bereits – nicht überschrieben")
    vil.write_text(result.vil_text, encoding="utf-8")
    md.write_text(result.changelog, encoding="utf-8")
    result.files = [vil.name, md.name]
    return [vil, md]
