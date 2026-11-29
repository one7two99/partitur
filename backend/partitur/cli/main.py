"""Kommandozeile ``partitur`` – nutzt dieselbe Engine wie die API."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..engine.export import ExportError
from ..engine.keybr import DEFAULT_LAYOUT, Filter, KeybrError
from ..engine.proposals import ProposalError
from ..engine.render import render_all, render_layer
from ..engine.service import (
    export_accepted,
    keybr_store,
    load_model,
    paths,
    proposals_overview,
    simulate_proposal,
    typing_report,
    write_bundle,
)
from ..engine.vil import VilError


def _filter(a: argparse.Namespace) -> Filter:
    return Filter(
        layout=None if a.layout == "all" else a.layout,
        since=a.since,
        until=a.until,
        text_types=tuple(a.text_type or ()),
        last_n=a.last,
    )


def cmd_render(a: argparse.Namespace) -> int:
    m = load_model(a.host, Path(a.vil) if a.vil else None)
    if a.layer is not None:
        print(render_layer(m, a.layer))
    else:
        print(render_all(m, include_empty=a.all), end="")
    return 0


def cmd_check(a: argparse.Namespace) -> int:
    m = load_model(a.host, Path(a.vil) if a.vil else None)
    res = m.resources()
    unknown = m.unknown_keycodes()
    print(f"Datei:      {m.vil.path}")
    print(f"Host:       {m.host.id} ({m.host.xkb})")
    print(f"Layer:      {res['layers']['used']} belegt, leer: {res['layers']['empty']}")
    for k in ("tap_dance", "macro", "combo", "key_override"):
        r = res[k]
        print(f"{k:<12}{r['used']:>3} / {r['total']} belegt")
    print(f"Unbekannte Keycodes: {len(unknown)}")
    for u in unknown:
        print(f"  {u}")
    return 1 if unknown else 0


def cmd_dump(a: argparse.Namespace) -> int:
    m = load_model(a.host, Path(a.vil) if a.vil else None)
    json.dump(m.to_json(), sys.stdout, ensure_ascii=False, indent=2 if a.pretty else None)
    print()
    return 0


def cmd_keybr_import(a: argparse.Namespace) -> int:
    p = paths()
    if not p.keybr_source.exists():
        print(f"Keine keybr-Datei unter {p.keybr_source}", file=sys.stderr)
        return 2
    store = keybr_store(rebuild=a.force)
    s = store.summary()
    print(f"{s['total_sessions']} Sessions im Cache ({p.keybr_cache})")
    return 0


def cmd_keybr_stats(a: argparse.Namespace) -> int:
    store = keybr_store()
    f = _filter(a)
    s = store.summary(f)
    flt = s["filtered"]
    print(f"Sessions gesamt: {s['total_sessions']}")
    for lay in s["layouts"]:
        print(
            f"  {lay['layout']:<26}{lay['sessions']:>6}  {lay['first'][:10]} – {lay['last'][:10]}"
        )
    print(f"Filter {f}: {flt['sessions']} Sessions, ⌀ {flt['avg_wpm']:.1f} WPM")
    if a.chars:
        rows = sorted(store.char_stats(f), key=lambda r: -(r["ms"] or 0))
        print(f"{'Zeichen':<8}{'⌀ ms':>7}{'Treffer':>9}{'Fehler %':>9}")
        for r in rows:
            ch = "Space" if r["char"] == " " else r["char"]
            print(f"{ch:<8}{r['ms'] or 0:>7.0f}{r['hits']:>9}{100 * r['error_rate']:>9.1f}")
    return 0


def _parse_mix(s: str | None) -> dict[str, float] | None:
    if not s:
        return None
    vals = [float(x) for x in s.split("/")]
    if len(vals) not in (3, 4):
        raise SystemExit("--mix erwartet DE/EN/Shell[/Eigenes], z. B. 40/30/30")
    return dict(zip(("de", "en", "shell", "own"), vals, strict=False))


def cmd_analyze(a: argparse.Namespace) -> int:
    report = write_bundle(a.host, _parse_mix(a.mix), Path(a.vil) if a.vil else None, a.graph)
    out = paths().analysis
    s: dict[str, int] = report["summary"]  # type: ignore[assignment]
    print(
        f"{out / 'report.json'} + summary.md: {s['error']} Fehler, {s['warn']} Warnungen, "
        f"{s['info']} Hinweise"
    )
    for f in report["findings"]:  # type: ignore[attr-defined]
        if f["severity"] != "info" or a.verbose:
            hyp = f" [{f['hypothesis']}]" if f.get("hypothesis") else ""
            print(f"  {f['severity']:<5}{hyp} {f['message'][:160]}")
    return 1 if s["error"] else 0


def cmd_simulate(a: argparse.Namespace) -> int:
    from ..engine.proposals import ProposalError

    try:
        sim = simulate_proposal(a.proposal, a.host, _parse_mix(a.mix))
    except ProposalError as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 2
    if a.json:
        out = {k: v for k, v in sim.items() if k != "layout_nachher"}
        json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
        print()
        return 0
    p = sim["proposal"]
    print(f"{p['id']}: {p['title']}")  # type: ignore[index]
    print(f"  gültig: {'ja' if sim['gueltig'] else 'NEIN'}")
    for x in sim["probleme"]:  # type: ignore[attr-defined]
        print(f"  Problem: {x}")
    for x in sim["constraint_verstoesse"]:  # type: ignore[attr-defined]
        print(f"  Constraint: {x}")
    sm = sim["summary"]
    print(f"  Findings: {sm['vorher']} -> {sm['nachher']}")  # type: ignore[index]
    for k, v in sim["kennzahlen"]["mix"].items():  # type: ignore[index]
        if v["delta"]:
            print(f"  {k:<34}{v['vorher']} -> {v['nachher']} ({v['delta']:+})")
    fd = sim["findings"]
    for f in fd["entfallen"]:  # type: ignore[index]
        print(f"  - entfällt: [{f['severity']}] {f['message'][:120]}")
    for f in fd["neu"]:  # type: ignore[index]
        print(f"  + neu:      [{f['severity']}] {f['message'][:120]}")
    for sec, c in sim["vollstaendigkeit"].items():  # type: ignore[attr-defined]
        for i in c["geaendert"][:10]:
            print(
                f"  {sec}: {i['name']!r} {i['status'][0]}->{i['status'][1]} "
                f"Kosten {i['kosten'][0]} -> {i['kosten'][1]}"
            )
    return 0 if sim["gueltig"] else 1


def cmd_proposals(a: argparse.Namespace) -> int:
    from ..engine.proposals import set_status

    if a.set:
        pid, status = a.set
        set_status(paths().proposals, pid, status)
    ov = proposals_overview(a.host, simulate_all=not a.fast)
    for p in ov["proposals"]:
        extra = ""
        if "kosten_delta" in p:
            extra = f"  Δ Kosten/Zeichen {p['kosten_delta']}  gültig={p['gueltig']}"
        if "fehler" in p:
            extra = f"  Fehler: {p['fehler']}"
        print(f"{p['id']}  [{p['status']}]  {p['title']}{extra}")
    for e in ov["errors"]:
        print(f"FEHLER {e['file']}: {e['error']}")
    return 0


def cmd_export(a: argparse.Namespace) -> int:
    r = export_accepted(a.host, a.bump, write=not a.dry_run)
    print(f"Angenommene Vorschläge: {', '.join(r['proposals'])}")  # type: ignore[arg-type]
    hint = f", Vorschlag {r['level_suggested']}" if r["level"] != r["level_suggested"] else ""
    print(f"Version: {r['version_old']} -> {r['version_new']} ({r['level']}{hint})")
    for reason in r["reasons"]:  # type: ignore[attr-defined]
        print(f"  {reason}")
    for d in r["diff"]:  # type: ignore[attr-defined]
        where = (
            f"L{d['layer']}[{d['row']},{d['col']}]"
            if d["area"] == "layout"
            else f"{d['area']}[{d.get('index', d.get('id'))}]"
        )
        print(f"  {where}: {d['before']} -> {d['after']}")
    if a.dry_run:
        print("Probelauf – nichts geschrieben.")
    else:
        for f in r["files"]:  # type: ignore[attr-defined]
            print(f"geschrieben: {paths().data / 'export' / f}")
    return 0


def cmd_corpus_import(a: argparse.Namespace) -> int:
    from ..engine.corpus import import_corpus

    res = import_corpus(paths().corpus, paths().cache)
    print(
        f"Eigenes Korpus aggregiert: {res['zeichen']} Zeichen aus {res['texte']} Text(en) "
        f"und {res['shell_befehle']} Shell-Befehlen -> {paths().cache / 'corpus_own.json'}"
    )
    print("Gespeichert wurden nur Zeichen- und Bigramm-Zähler, keine Rohdaten.")
    return 0


def cmd_typing(a: argparse.Namespace) -> int:
    t = typing_report(a.last)
    if t is None:
        print("Keine keybr-Daten", file=sys.stderr)
        return 2
    w = t["schwachstellen"]
    print("Schwächste Tasten:")
    for k in w["keys"][:12]:  # type: ignore[index]
        ch = "Space" if k["char"] == " " else k["char"]
        print(
            f"  {ch:<6}{k['ms']:>5} ms  Fehler {100 * k['error_rate']:.1f} %  {k['type']:<9} "
            f"{k['hand']}-{k['finger']}  Score {k['score']}"
        )
    print("Nach Tastenart:")
    for g in w["types"]:  # type: ignore[index]
        print(f"  {g['name']:<10}{g['ms']:>5} ms  ({g['chars']})")
    print("Tap-Dance-Effekt:")
    for line in t["td_effekt"]["fazit"]:  # type: ignore[index]
        print(f"  - {line}")
    return 0


def cmd_serve(a: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run("partitur.api.app:app", host=a.bind, port=a.port, log_level="info")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="partitur", description="Analyse für das Cadence-Layout")
    sub = p.add_subparsers(dest="cmd", required=True)

    def layout_args(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--host", default="us-intl", help="Host-Profil (Standard: us-intl)")
        sp.add_argument("--vil", help="Pfad zur .vil (Standard: neueste in data/input)")

    sp = sub.add_parser("render", help="Layer als Text-Raster ausgeben")
    layout_args(sp)
    sp.add_argument("--layer", type=int)
    sp.add_argument("--all", action="store_true", help="auch leere Layer")
    sp.set_defaults(fn=cmd_render)

    sp = sub.add_parser("check", help="Datei prüfen: Ressourcen, unbekannte Keycodes")
    layout_args(sp)
    sp.set_defaults(fn=cmd_check)

    sp = sub.add_parser("dump", help="Aufgelöstes Modell als JSON")
    layout_args(sp)
    sp.add_argument("--pretty", action="store_true")
    sp.set_defaults(fn=cmd_dump)

    sp = sub.add_parser("keybr-import", help="keybr-Export einlesen und cachen")
    sp.add_argument("--force", action="store_true")
    sp.set_defaults(fn=cmd_keybr_import)

    sp = sub.add_parser("keybr-stats", help="keybr-Kennzahlen")
    sp.add_argument("--layout", default=DEFAULT_LAYOUT, help="Layout oder 'all'")
    sp.add_argument("--since")
    sp.add_argument("--until")
    sp.add_argument("--text-type", action="append")
    sp.add_argument("--last", type=int, help="nur die letzten N Sessions")
    sp.add_argument("--chars", action="store_true", help="Statistik pro Zeichen")
    sp.set_defaults(fn=cmd_keybr_stats)

    sp = sub.add_parser("analyze", help="Analyse ausführen, report.json schreiben")
    layout_args(sp)
    sp.add_argument("--mix", help="Gewichtung DE/EN/Shell[/Eigenes], z. B. 40/30/30")
    sp.add_argument("--graph", action="store_true", help="Erzeugungsgraph mit ausgeben")
    sp.add_argument("-v", "--verbose", action="store_true", help="auch Hinweise ausgeben")
    sp.set_defaults(fn=cmd_analyze)

    sp = sub.add_parser("simulate", help="Vorschlag nachrechnen (Vorher/Nachher)")
    sp.add_argument("proposal", help="ID (P-001) oder Pfad")
    sp.add_argument("--host", default="us-intl")
    sp.add_argument("--mix")
    sp.add_argument("--json", action="store_true", help="vollständiges Ergebnis als JSON")
    sp.set_defaults(fn=cmd_simulate)

    sp = sub.add_parser("proposals", help="Vorschläge auflisten, Status setzen")
    sp.add_argument("--host", default="us-intl")
    sp.add_argument(
        "--set",
        nargs=2,
        metavar=("ID", "STATUS"),
        help="Status setzen: neu | angenommen | abgelehnt",
    )
    sp.add_argument("--fast", action="store_true", help="ohne Simulation")
    sp.set_defaults(fn=cmd_proposals)

    sp = sub.add_parser("export", help="Angenommene Vorschläge als neue .vil + Changelog")
    sp.add_argument("--host", default="us-intl")
    sp.add_argument(
        "--bump",
        choices=("patch", "minor", "major"),
        help="Versionsstufe überschreiben (Standard: nach Cadence VERSIONING.md)",
    )
    sp.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts schreiben")
    sp.set_defaults(fn=cmd_export)

    sp = sub.add_parser(
        "corpus-import", help="data/corpus/*.txt und shell_history aggregieren (Opt-in)"
    )
    sp.set_defaults(fn=cmd_corpus_import)

    sp = sub.add_parser("typing", help="keybr: Schwachstellen und Tap-Dance-Effekt")
    sp.add_argument("--last", type=int, default=1000)
    sp.set_defaults(fn=cmd_typing)

    sp = sub.add_parser("serve", help="Web-App starten")
    sp.add_argument("--bind", default="127.0.0.1")
    sp.add_argument("--port", type=int, default=8000)
    sp.set_defaults(fn=cmd_serve)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except (VilError, KeybrError, FileNotFoundError, ProposalError, ExportError) as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
