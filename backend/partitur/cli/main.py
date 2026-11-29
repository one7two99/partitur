"""Kommandozeile ``partitur`` – nutzt dieselbe Engine wie die API."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..engine.keybr import DEFAULT_LAYOUT, Filter, KeybrError
from ..engine.render import render_all, render_layer
from ..engine.service import keybr_store, load_model, paths, run_analysis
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
    if len(vals) != 3:
        raise SystemExit("--mix erwartet DE/EN/Shell, z. B. 40/30/30")
    return dict(zip(("de", "en", "shell"), vals, strict=True))


def cmd_analyze(a: argparse.Namespace) -> int:
    from ..engine.analysis import generation_graph
    from ..engine.reach import build_graph

    vil = Path(a.vil) if a.vil else None
    mix = _parse_mix(a.mix)
    report = dict(run_analysis(a.host, mix, vil))
    if a.graph:
        m = load_model(a.host, vil)
        report["generation_graph"] = generation_graph(build_graph(m, _wanted()))
    out = Path(a.out) if a.out else paths().data / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    s: dict[str, int] = report["summary"]  # type: ignore[assignment]
    print(
        f"{out / 'report.json'}: {s['error']} Fehler, {s['warn']} Warnungen, {s['info']} Hinweise"
    )
    for f in report["findings"]:  # type: ignore[attr-defined]
        if f["severity"] != "info" or a.verbose:
            hyp = f" [{f['hypothesis']}]" if f.get("hypothesis") else ""
            print(f"  {f['severity']:<5}{hyp} {f['message'][:160]}")
    return 1 if s["error"] else 0


def _wanted() -> set[str]:
    from ..engine.charsets import load_charset
    from ..engine.frequency import PROFILES, load_freq

    w: set[str] = set()
    for cid in ("de", "en"):
        w |= set(load_charset(cid).chars)
    for pid in PROFILES:
        w |= {c for c, p in load_freq(pid).chars.items() if p > 1e-6}
    return w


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
    sp.add_argument("--mix", help="Gewichtung DE/EN/Shell, z. B. 40/30/30")
    sp.add_argument("--out", help="Zielordner (Standard: data/analysis)")
    sp.add_argument("--graph", action="store_true", help="Erzeugungsgraph mit ausgeben")
    sp.add_argument("-v", "--verbose", action="store_true", help="auch Hinweise ausgeben")
    sp.set_defaults(fn=cmd_analyze)

    sp = sub.add_parser("serve", help="Web-App starten")
    sp.add_argument("--bind", default="127.0.0.1")
    sp.add_argument("--port", type=int, default=8000)
    sp.set_defaults(fn=cmd_serve)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.fn(args))
    except (VilError, KeybrError, FileNotFoundError) as e:
        print(f"Fehler: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
