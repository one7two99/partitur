# Partitur – project notes for Claude Code

Analysis dashboard for Philipp's Cadence layout (Ferris Sweep, Vial). Work order and phase plan:
`prompts/P010-init-prompt.md` – the original (German) work order, kept locally only and not in
the repo (`prompts/` is git-ignored). Decisions and assumptions: `docs/decisions.md`.

## Way of working

- Philipp does not implement anything himself: code, builds, tests and docs are done by Claude Code.
- After each phase: commit, status report (done / open / assumptions), then wait for his OK.
- Ask about unclear assumptions that are hard to change before acting on them.
- Language: UI, docs, commits and status reports in English.

## Structure

```
backend/partitur/engine/   analysis library: keycodes, vil, host, model, render, keybr, profiles,
                           reach (generation graph), findings, analysis, frequency, charsets,
                           constraints
backend/partitur/api/      FastAPI (JSON under /api, frontend under /)
backend/partitur/cli/      CLI `partitur` (same engine)
frontend/                  Vite + Svelte 5 + TypeScript, SVG rendering
profiles/keyboard/         physical model + effort grid (ferris_sweep.yaml)
profiles/host/             host layouts (generated, do not edit by hand)
profiles/vial/             QMK settings IDs -> readable names
profiles/charsets/         reference character sets DE/EN, functions, shortcuts
profiles/frequencies/      character/bigram frequencies (sources: docs/data-sources.md)
config/constraints.yaml    deliberate design decisions (locked = off-limits for proposals)
scripts/                   developer scripts (run on the host, not in the container)
tests/fixtures/            real .vil (uid = dummy), golden render, synthetic keybr data
data/                      inputs, cache, results – not in the repo
```

## Commands

```bash
uv sync                                   # Python environment (3.12)
uv run pytest                             # tests
uv run ruff check backend tests scripts && uv run ruff format --check backend tests scripts
uv run mypy                               # strict
uv run partitur check                     # check the .vil (0 unknown keycodes expected)
uv run partitur render [--layer N]        # text grid
uv run partitur keybr-stats --chars --last 1000
uv run partitur analyze [--mix 40/30/30] [--graph] [-v]   # -> data/analysis/report.json + summary.md
uv run partitur typing [--last 1000]      # keybr: weaknesses, tap-dance effect
uv run partitur simulate P-001 [--json]   # verify a proposal (before/after)
uv run partitur proposals [--set P-001 accepted]
uv run partitur export [--bump minor] [--dry-run]   # accepted proposals -> data/export/
uv run --no-project --with simpleeval python scripts/vial_check.py <file.vil>   # Vial parser check
uv run partitur corpus-import             # data/corpus/*.txt + shell_history -> counts only (opt-in)
uv run partitur serve --port 8000         # API + built frontend

cd frontend && npm ci && npm run dev      # dev server, proxy /api -> 127.0.0.1:8000
cd frontend && npm run check && npm run lint && npm run build

docker compose up -d --build              # http://127.0.0.1:8090
docker compose run --rm partitur check    # CLI without a local install

uv run --no-project --with pyyaml python3 scripts/gen_host_profiles.py   # regenerate host profiles
uv run python scripts/gen_frequencies.py [de] [en] [shell]               # frequencies (needs network)
```

## Conventions

- The engine is deterministic, without AI and without network access.
- Keycodes always go through `engine.keycodes.parse()`; anything unknown is reported, never
  swallowed.
- Host resolution via `engine.host` (dead keys, AltGr, send_string simulation for macros).
- The original `.vil` is kept as a dict (`VialFile.raw`); export must round-trip byte-identically
  when nothing was changed.
- Regenerate the golden file `tests/fixtures/golden_render_us-intl.txt` only deliberately
  (`uv run partitur render --vil tests/fixtures/cadence_v1_12_3.vil > …`) and review the diff.
- Respect the constraints in `config/constraints.yaml`; never change `locked: true` via a proposal.
- Optimization proposals only via `/optimize` (`.claude/commands/optimize.md`) as JSON in
  `data/proposals/` (schema `schemas/proposal.schema.json`); never edit the `.vil` directly and
  never set the status yourself – Philipp decides that in the UI.
- Appendix B of the work order is a test case (`tests/test_analysis.py`): every hypothesis must
  appear as a finding with `hypothesis: "B<n>"`.
- Python: ruff (line length 100) + mypy strict. Frontend: eslint + prettier + svelte-check.
- Pinned versions (pyproject/uv.lock, package-lock, Docker base images).
