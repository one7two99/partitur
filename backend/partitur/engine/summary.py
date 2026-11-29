"""summary.md: compact, LLM-friendly summary for Claude Code (/optimize)."""

from __future__ import annotations

from typing import Any

from .host import describe
from .model import LayoutModel
from .render import render_all

STATE_SHORT = {"tap": "Tap", "hold": "Hold", "double_tap": "DT", "tap_hold": "TH"}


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
    L.append("# Partitur – Analysis Bundle\n")
    L.append(
        f"- Source: `{report['source']}` · Host layout: `{report['host']['xkb']}` · "
        f"Weighting: " + ", ".join(f"{k} {round(100 * w)} %" for k, w in report["mix"].items())
    )
    s = report["summary"]
    L.append(f"- Findings: {s['error']} errors, {s['warn']} warnings, {s['info']} notes")
    L.append("- Details: `data/analysis/report.json` (generation graph, all ways, evidence)\n")

    L.append("## Constraints and rules\n")
    L.append("Proposals must **not** change or violate locked entries (🔒).\n")
    for c in report["constraints"]:
        lock = "🔒" if c["locked"] else "  "
        extra = ""
        if c.get("positions"):
            extra = " – positions " + ", ".join(f"L{p[0]}[{p[1]},{p[2]}]" for p in c["positions"])
        L.append(f"- {lock} `{c['id']}` ({c['kind']}): {c['title']}{extra}")
    L.append("")
    for r in report["rules"]:
        L.append(
            f"- Rule `{r['id']}`: {'passed' if r['passed'] else 'VIOLATED'}"
            + (f" – {'; '.join(r['violations'])}" if r["violations"] else "")
        )

    L.append("\n## Layers (physical left → right, host characters)\n")
    L.append(
        "Notation: `Tap/Hold`, `(TH:x)` = tap-hold, `(DT:x)` = double-tap, `†` = dead key, "
        "`▽` = transparent, `·` = KC_NO. Matrix: rows 0–3 left, 4–7 right; "
        "0/4 top, 1/5 home, 2/6 bottom, 3/7 thumbs; columns in reading order.\n"
    )
    L.append("```")
    L.append(render_all(model).rstrip())
    L.append("```\n")
    nav = report["navigation"]["edges"]
    L.append("Layer access:")
    for layer in sorted({e["to"] for e in nav}):
        ways = [f"{e['via']} ({e['op']}, hand {e['hand']})" for e in nav if e["to"] == layer]
        L.append(f"- L{layer}: " + " | ".join(ways))
    unreachable = [
        n["layer"] for n in report["navigation"]["nodes"] if not n["empty"] and not n["reachable"]
    ]
    if unreachable:
        L.append(f"- no access: {', '.join(f'L{x}' for x in unreachable)}")

    L.append("\n## Tap dances (resolved)\n")
    L.append("| TD | Tap | Hold | Double-tap | Tap-hold | ms | Raw | used at |")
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
    L.append("\n## Free resources\n")
    L.append(f"- Free tap dances: {r['tap_dance']['free']}")
    L.append(f"- Free macros: {r['macro']['free']}")
    L.append(
        f"- Free combos: {len(r['combo']['free'])} of {r['combo']['total']} "
        f"(combos reference keycodes as on L0, e.g. `TD(2)` for S)"
    )
    L.append(f"- Free key overrides: {len(r['key_override']['free'])}")
    L.append(f"- Empty layers: {r['layers']['empty']}")

    L.append("\n## Findings\n")
    for f in report["findings"]:
        if f["severity"] == "info" and not f.get("hypothesis"):
            continue
        hyp = f" [{f['hypothesis']}]" if f.get("hypothesis") else ""
        L.append(f"- **{f['severity']}**{hyp} `{f['id']}` ({f['category']}): {f['message']}")
    infos = [f for f in report["findings"] if f["severity"] == "info" and not f.get("hypothesis")]
    if infos:
        L.append(f"- Further notes ({len(infos)}): " + "; ".join(f"`{f['id']}`" for f in infos))

    L.append("\n## Completeness (problems only)\n")
    for sec, c in report["completeness"].items():
        L.append(
            f"- {c['name']}: {c['covered']} comfortable, {c['cumbersome']} cumbersome, "
            f"{c['missing']} missing"
        )
        for i in c["items"]:
            if i["status"] == "covered":
                continue
            name = i.get("char") or i.get("label")
            way = " · ".join(i["best"]["steps"]) if i["best"] else "no way"
            cost = i["best"]["cost"] if i["best"] else "–"
            L.append(f"  - `{name}` {i['status']} ({cost}): {way}")
        _ = sec

    L.append("\n## Metrics\n")
    m = report["metrics"]
    cols = list(m)
    L.append("| Metric | " + " | ".join(cols) + " |")
    L.append("|---|" + "---|" * len(cols))
    for key, label, pct in (
        ("cost_per_char", "Cost/char", False),
        ("layer_accesses_per_1000", "Layer accesses/1000", False),
        ("layer_switches_per_1000", "Layer switches/1000", False),
        ("modifiers_per_1000", "Modifiers/1000", False),
        ("same_finger_bigrams", "SFB", True),
        ("hand_alternation_rate", "Hand alternation", True),
    ):
        L.append(f"| {label} | " + " | ".join(_fmt(m[c][key], pct) for c in cols) + " |")

    if typing:
        L.append("\n## Typing data (keybr, Sweep era)\n")
        w = typing.get("weaknesses", {})
        if w.get("keys"):
            L.append(
                "Slowest/most error-prone keys: "
                + ", ".join(
                    f"`{'Space' if k['char'] == ' ' else k['char']}` {k['ms']} ms "
                    f"({k['type']}, {k['hand']}-{k['finger']})"
                    for k in w["keys"][:10]
                )
            )
            L.append(
                "\nBy key type: "
                + ", ".join(f"{t['name']} {t['ms']} ms" for t in w.get("types", []))
            )
        td_eff = typing.get("td_effect", {})
        for line in td_eff.get("conclusion", []):
            L.append(f"- {line}")
        L.append("- There is no typing data for special characters, umlauts and symbol layers.")

    if proposals:
        L.append("\n## Previous proposals\n")
        for p in proposals:
            L.append(f"- `{p['id']}` [{p['status']}] {p['title']}")

    L.append("\n## For proposals\n")
    L.append("- Schema: `schemas/proposal.schema.json`; location: `data/proposals/P-<nnn>.json`")
    L.append(
        "- `from` must match the current keycode; write keycodes as in the "
        ".vil (e.g. `TD(16)`, `LT3(KC_ENTER)`, `MO(10)`, `LSFT(KC_8)`)."
    )
    L.append(
        "- Verify: `uv run partitur simulate P-<nnn>` (or in the container "
        "`docker compose run --rm partitur simulate P-<nnn>`)."
    )
    return "\n".join(L) + "\n"
