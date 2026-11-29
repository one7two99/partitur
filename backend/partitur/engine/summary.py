"""summary.md: kompakte, LLM-freundliche Zusammenfassung für Claude Code (/optimize)."""

from __future__ import annotations

from typing import Any

from .host import describe
from .model import LayoutModel
from .render import render_all

STATE_DE = {"tap": "Tap", "hold": "Hold", "double_tap": "DT", "tap_hold": "TH"}


def _fmt(v: Any, pct: bool = False) -> str:
    if v is None:
        return "–"
    if pct:
        return f"{100 * v:.2f} %"
    return f"{v:.2f}" if isinstance(v, float) else str(v)


def _usage(model: LayoutModel) -> dict[int, list[str]]:
    used: dict[int, list[str]] = {}
    for li, layer in enumerate(model.layers):
        for kv in layer:
            if kv.tap_dance is not None:
                used.setdefault(kv.tap_dance, []).append(f"L{li}[{kv.row},{kv.col}]")
    return used


def build_summary(
    model: LayoutModel,
    report: dict[str, Any],
    typing: dict[str, Any] | None = None,
    proposals: list[dict[str, Any]] | None = None,
) -> str:
    L: list[str] = []
    v = model.vil
    L.append("# Partitur – Analyse-Bundle\n")
    L.append(
        f"- Quelle: `{report['source']}` · Host-Layout: `{report['host']['xkb']}` · "
        f"Gewichtung: " + ", ".join(f"{k} {round(100 * w)} %" for k, w in report["mix"].items())
    )
    s = report["summary"]
    L.append(f"- Findings: {s['error']} Fehler, {s['warn']} Warnungen, {s['info']} Hinweise")
    L.append("- Ausführlich: `data/analysis/report.json` (Erzeugungsgraph, alle Wege, Evidenz)\n")

    L.append("## Constraints und Regeln\n")
    L.append("Gesperrte Einträge (🔒) dürfen Vorschläge **nicht** ändern oder verletzen.\n")
    for c in report["constraints"]:
        lock = "🔒" if c["locked"] else "  "
        extra = ""
        if c.get("positions"):
            extra = " – Positionen " + ", ".join(f"L{p[0]}[{p[1]},{p[2]}]" for p in c["positions"])
        L.append(f"- {lock} `{c['id']}` ({c['kind']}): {c['title']}{extra}")
    L.append("")
    for r in report["rules"]:
        L.append(
            f"- Regel `{r['id']}`: {'erfüllt' if r['passed'] else 'VERLETZT'}"
            + (f" – {'; '.join(r['violations'])}" if r["violations"] else "")
        )

    L.append("\n## Layer (physisch links → rechts, Host-Zeichen)\n")
    L.append(
        "Notation: `Tap/Hold`, `(TH:x)` = Tap-Hold, `(DT:x)` = Double-Tap, `†` = Tottaste, "
        "`▽` = transparent, `·` = KC_NO. Matrix: Zeilen 0–3 links, 4–7 rechts; "
        "0/4 oben, 1/5 Home, 2/6 unten, 3/7 Daumen; Spalten in Lesereihenfolge.\n"
    )
    L.append("```")
    L.append(render_all(model).rstrip())
    L.append("```\n")
    nav = report["navigation"]["edges"]
    L.append("Layer-Zugang:")
    for layer in sorted({e["to"] for e in nav}):
        ways = [f"{e['via']} ({e['op']}, Hand {e['hand']})" for e in nav if e["to"] == layer]
        L.append(f"- L{layer}: " + " | ".join(ways))
    unreachable = [
        n["layer"] for n in report["navigation"]["nodes"] if not n["empty"] and not n["reachable"]
    ]
    if unreachable:
        L.append(f"- ohne Zugang: {', '.join(f'L{x}' for x in unreachable)}")

    L.append("\n## Tap-Dances (aufgelöst)\n")
    L.append("| TD | Tap | Hold | Double-Tap | Tap-Hold | ms | Raw | genutzt |")
    L.append("|---|---|---|---|---|---|---|---|")
    used = _usage(model)
    for td in v.tap_dances:
        if td.is_empty:
            continue
        cells = [describe(a, model.host, macros=v.macros).label or "·" for a in td.slots().values()]
        L.append(
            f"| {td.index} | "
            + " | ".join(c.replace("|", "\\|") for c in cells)
            + f" | {td.tapping_term} | `{list(td.raw[:4])}` | "
            + ", ".join(used.get(td.index, ["–"]))
            + " |"
        )

    L.append("\n## Macros\n")
    for m in [m for m in model.to_json()["macros"] if not m["empty"]]:
        warn = " ⚠ " + "; ".join(m.get("notes", [])) if m.get("uncertain") else ""
        L.append(f"- M{m['index']}: `{m['preview']}` ← `{m['steps']}`{warn}")

    r = report["resources"]
    L.append("\n## Freie Ressourcen\n")
    L.append(f"- Tap-Dances frei: {r['tap_dance']['free']}")
    L.append(f"- Macros frei: {r['macro']['free']}")
    L.append(
        f"- Combos frei: {len(r['combo']['free'])} von {r['combo']['total']} "
        f"(Combos referenzieren Keycodes wie auf L0, z. B. `TD(2)` für S)"
    )
    L.append(f"- Key-Overrides frei: {len(r['key_override']['free'])}")
    L.append(f"- Leere Layer: {r['layers']['empty']}")

    L.append("\n## Findings\n")
    for f in report["findings"]:
        if f["severity"] == "info" and not f.get("hypothesis"):
            continue
        hyp = f" [{f['hypothesis']}]" if f.get("hypothesis") else ""
        L.append(f"- **{f['severity']}**{hyp} `{f['id']}` ({f['category']}): {f['message']}")
    infos = [f for f in report["findings"] if f["severity"] == "info" and not f.get("hypothesis")]
    if infos:
        L.append(f"- Weitere Hinweise ({len(infos)}): " + "; ".join(f"`{f['id']}`" for f in infos))

    L.append("\n## Vollständigkeit (nur Probleme)\n")
    for sec, c in report["completeness"].items():
        L.append(
            f"- {c['name']}: {c['covered']} bequem, {c['cumbersome']} umständlich, "
            f"{c['missing']} fehlen"
        )
        for i in c["items"]:
            if i["status"] == "covered":
                continue
            name = i.get("char") or i.get("label")
            way = " · ".join(i["best"]["steps"]) if i["best"] else "kein Weg"
            cost = i["best"]["cost"] if i["best"] else "–"
            L.append(f"  - `{name}` {i['status']} ({cost}): {way}")
        _ = sec

    L.append("\n## Kennzahlen\n")
    m = report["metrics"]
    cols = list(m)
    L.append("| Kennzahl | " + " | ".join(cols) + " |")
    L.append("|---|" + "---|" * len(cols))
    for key, label, pct in (
        ("kosten_pro_zeichen", "Kosten/Zeichen", False),
        ("layer_zugriffe_pro_1000", "Layer-Zugriffe/1000", False),
        ("layer_wechsel_pro_1000", "Layer-Wechsel/1000", False),
        ("modifier_pro_1000", "Modifier/1000", False),
        ("same_finger_bigramme", "SFB", True),
        ("handwechselrate", "Handwechsel", True),
    ):
        L.append(f"| {label} | " + " | ".join(_fmt(m[c][key], pct) for c in cols) + " |")

    if typing:
        L.append("\n## Tippdaten (keybr, Sweep-Ära)\n")
        w = typing.get("schwachstellen", {})
        if w.get("keys"):
            L.append(
                "Langsamste/fehleranfälligste Tasten: "
                + ", ".join(
                    f"`{'Space' if k['char'] == ' ' else k['char']}` {k['ms']} ms "
                    f"({k['type']}, {k['hand']}-{k['finger']})"
                    for k in w["keys"][:10]
                )
            )
            L.append(
                "\nNach Tastenart: "
                + ", ".join(f"{t['name']} {t['ms']} ms" for t in w.get("types", []))
            )
        td_eff = typing.get("td_effekt", {})
        for line in td_eff.get("fazit", []):
            L.append(f"- {line}")
        L.append("- Für Sonderzeichen, Umlaute und Symbol-Layer gibt es keine Tippdaten.")

    if proposals:
        L.append("\n## Bisherige Vorschläge\n")
        for p in proposals:
            L.append(f"- `{p['id']}` [{p['status']}] {p['title']}")

    L.append("\n## Für Vorschläge\n")
    L.append("- Schema: `schemas/proposal.schema.json`; Ablage: `data/proposals/P-<nnn>.json`")
    L.append(
        "- `from` muss dem aktuellen Keycode entsprechen; Keycode-Schreibweise wie in der "
        ".vil (z. B. `TD(16)`, `LT3(KC_ENTER)`, `MO(10)`, `LSFT(KC_8)`)."
    )
    L.append(
        "- Prüfen: `uv run partitur simulate P-<nnn>` (oder im Container "
        "`docker compose run --rm partitur simulate P-<nnn>`)."
    )
    return "\n".join(L) + "\n"
