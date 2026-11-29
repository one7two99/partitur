# Partitur – Projektnotizen für Claude Code

Analyse-Dashboard für Philipps Cadence-Layout (Ferris Sweep, Vial). Auftrag und Phasenplan:
`prompts/P010-init-prompt.md`. Entscheidungen und Annahmen: `docs/decisions.md`.

## Arbeitsweise

- Philipp setzt nichts selbst um: Code, Builds, Tests und Doku macht Claude Code.
- Nach jeder Phase: Commit, Statusbericht (fertig / offen / Annahmen), dann auf sein OK warten.
- Unklare, schwer änderbare Annahmen vorher erfragen.
- Sprache in UI, Doku und Commits: Deutsch.

## Struktur

```
backend/partitur/engine/   Analyse-Library: keycodes, vil, host, model, render, keybr, profiles,
                           reach (Erzeugungsgraph), findings, analysis, frequency, charsets,
                           constraints
backend/partitur/api/      FastAPI (JSON unter /api, Frontend unter /)
backend/partitur/cli/      CLI `partitur` (dieselbe Engine)
frontend/                  Vite + Svelte 5 + TypeScript, SVG-Rendering
profiles/keyboard/         physisches Modell + Effort-Grid (ferris_sweep.yaml)
profiles/host/             Host-Layouts (generiert, nicht von Hand ändern)
profiles/vial/             QMK-Settings-IDs -> Klarnamen
profiles/charsets/         Referenz-Zeichensätze DE/EN, Funktionen, Shortcuts
profiles/frequencies/      Zeichen-/Bigramm-Häufigkeiten (Quellen: docs/data-sources.md)
config/constraints.yaml    bewusste Designentscheidungen (locked = für Vorschläge tabu)
scripts/                   Entwickler-Skripte (laufen auf dem Host, nicht im Container)
tests/fixtures/            echte .vil (uid = Dummy), Golden-Render, synthetische keybr-Daten
data/                      Eingaben, Cache, Ergebnisse – nicht im Repo
```

## Befehle

```bash
uv sync                                   # Python-Umgebung (3.12)
uv run pytest                             # Tests
uv run ruff check backend tests scripts && uv run ruff format --check backend tests scripts
uv run mypy                               # strict
uv run partitur check                     # .vil prüfen (0 unbekannte Keycodes erwartet)
uv run partitur render [--layer N]        # Text-Raster
uv run partitur keybr-stats --chars --last 1000
uv run partitur analyze [--mix 40/30/30] [--graph] [-v]   # -> data/analysis/report.json + summary.md
uv run partitur typing [--last 1000]      # keybr: Schwachstellen, Tap-Dance-Effekt
uv run partitur simulate P-001 [--json]   # Vorschlag nachrechnen (Vorher/Nachher)
uv run partitur proposals [--set P-001 angenommen]
uv run partitur export [--bump minor] [--dry-run]   # angenommene Vorschläge -> data/export/
uv run --no-project --with simpleeval python scripts/vial_check.py <datei.vil>   # Vial-Parser-Check
uv run partitur corpus-import             # data/corpus/*.txt + shell_history -> nur Zähler (Opt-in)
uv run partitur serve --port 8000         # API + gebautes Frontend

cd frontend && npm ci && npm run dev      # Dev-Server, Proxy /api -> 127.0.0.1:8000
cd frontend && npm run check && npm run lint && npm run build

docker compose up -d --build              # http://127.0.0.1:8090
docker compose run --rm partitur check    # CLI ohne lokale Installation

uv run --no-project --with pyyaml python3 scripts/gen_host_profiles.py   # Host-Profile neu erzeugen
uv run python scripts/gen_frequencies.py [de] [en] [shell]               # Häufigkeiten (Netz nötig)
```

## Konventionen

- Engine ist deterministisch, ohne KI und ohne Netzwerkzugriff.
- Keycodes immer über `engine.keycodes.parse()`; Unbekanntes wird gemeldet, nie verschluckt.
- Host-Auflösung über `engine.host` (Tottasten, AltGr, send_string-Simulation für Macros).
- Die Original-`.vil` bleibt als Dict erhalten (`VialFile.raw`); Export muss byte-identisch
  round-trippen, wenn nichts geändert wurde.
- Golden-File `tests/fixtures/golden_render_us-intl.txt` nur bewusst neu erzeugen
  (`uv run partitur render --vil tests/fixtures/cadence_v1_12_3.vil > …`) und den Diff prüfen.
- Constraints aus `config/constraints.yaml` respektieren; `locked: true` nie per Vorschlag ändern.
- Optimierungsvorschläge nur über `/optimize` (`.claude/commands/optimize.md`) als JSON nach
  `data/proposals/` (Schema `schemas/proposal.schema.json`); nie die `.vil` direkt ändern und
  nie den Status selbst setzen – das entscheidet Philipp in der UI.
- Anhang B der Work-Order ist Testfall (`tests/test_analysis.py`): Jede Hypothese muss als
  Finding mit `hypothesis: "B<n>"` erscheinen.
- Python: ruff (Zeilenlänge 100) + mypy strict. Frontend: eslint + prettier + svelte-check.
- Gepinnte Versionen (pyproject/uv.lock, package-lock, Docker-Basisimages).
