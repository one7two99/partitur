<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/partitur-logo-dark.svg">
    <img src="docs/logo/partitur-logo.svg" alt="Partitur" width="420">
  </picture>
</p>

# Partitur

**Partitur** is a local analysis dashboard for keyboard layouts on programmable split
keyboards. It reads the **Vial configuration** (`.vil`/`.vial`) and your **real typing data
from [keybr.com](https://www.keybr.com)**, and on that basis proposes a **personalized
optimization** of the layout – not by general rules of thumb, but by how *you* actually type
on *your* configuration.

A score (German: *Partitur*) shows all voices at once – Partitur shows all layers of a layout
at once.

![All layers at a glance](docs/screenshots/001-all-layers.png)

> Note: the screenshots still show the previous German UI.

## Why 34 keys?

Partitur was built for the [Cadence](https://github.com/one7two99/cadence) layout on the
**Ferris Sweep**, a 34-key split keyboard. I am personally convinced of the Sweep and of
34-key keyboards – which is why Partitur is primarily developed and tested on it.

The analysis is not tied to the Sweep, though: the physical model (key positions, fingers,
effort grid) is a profile file under `profiles/keyboard/`. With a profile of your own,
Partitur can also be used to analyze and optimize other keyboards such as the **Corne**
(36/42 keys).

## Features

### Understand the layout

- **All layers at once** in real Sweep geometry, plus a single-layer view with every detail
  per key: tap, hold, double-tap and tap-hold from the tap dances, keycode, finger and row.
- **Layer triggers highlighted in color:** which key do I have to hold, tap+hold or lock to
  reach this layer?
- **Characters instead of keycodes:** Partitur resolves everything under the operating
  system's host layout – the default is US International with dead keys (`us(intl)`), plus
  `us`, `de`, `us-altgr-intl` and `eurkey`. Dead keys are marked, macros are simulated and
  shown as their result (e.g. `$()←`, `2>&1`, `Ä`).
- **Keycode decoder** for legacy and current QMK names, Vial syntax (`LT3(KC_ENTER)`) and all
  common wrappers; anything unknown is reported, never swallowed.
- **File view:** resources (free tap dances, macros, combos, key overrides, empty layers) and
  all QMK settings in plain language.

![Single-layer view with layer triggers](docs/screenshots/002-single-layer.png)

### Analyze the layout (deterministic, without AI)

- **Generation graph:** for every character, function and shortcut, all ways to produce it –
  layer access, key, home-row-mod chords, tap-dance state, macro, combo, dead key + Space or
  dead-key composition (`'` + `e` = `é`). Physically impossible ways (holding and tapping the
  same key, the same finger) are discarded.
- **Completeness:** are all characters of a German and a US keyboard, all function keys and
  important shortcuts reachable – comfortably, only cumbersomely, or not at all? With cost,
  number of ways and all alternatives.
- **Findings** with severity and highlighting of the affected keys: unreachable layers,
  same-key and same-finger conflicts with layer triggers, dead keys on the base layer,
  tap-dance latency, duplicate assignments, free resources, problematic keycodes (e.g.
  `KC_COPY` under Linux).
- **Design rules and constraints:** deliberate decisions are recorded in
  `config/constraints.yaml` and not counted as errors; locked rules (e.g. "no holds on the
  inner column") are checked.
- **Metrics** based on frequency models for German, English and shell/code (mixable with a
  slider, optionally with your own texts and your own shell history): cost per character,
  layer accesses and switches, same-finger bigrams, hand alternation rate, load per finger.
- **Layer navigation graph:** which layer is reached via which key and hand?

![Findings](docs/screenshots/003-findings.png)

![Completeness with all ways](docs/screenshots/004-analysis-completness.png)

### Evaluate real typing data (keybr.com)

- **Import of the keybr export** (including large files with tens of thousands of sessions),
  sorted, filtered and cached locally.
- **Heatmap on the keyboard:** ms per character, error rate and hits per key.
- **Trends** over time – overall WPM with layout changes, ms by key type, finger and selected
  characters.
- **Weakness ranking** by key, finger and row.
- **Tap-dance effect vs. finger effect:** are tap-dance keys slower because they are tap
  dances, or because they sit on weak fingers? Partitur checks this three ways (comparison on
  the same finger, regression, comparison of the same letter before and after the switch) and
  quantifies the effect.

![Typing data](docs/screenshots/008-typingdata1.png)

### Personalized optimization with AI

Principle: **The AI proposes, the tool verifies.**

1. `partitur analyze` produces an analysis bundle (`report.json` and a compact `summary.md`)
   from the configuration, findings, metrics and keybr data.
2. The slash command **`/optimize`** in Claude Code reads the bundle and writes concrete change
   proposals as JSON (`schemas/proposal.schema.json`) – respecting the locked constraints and
   free resources.
3. Partitur **simulates** each proposal on a copy of the configuration and shows before/after:
   keys, findings, completeness and metric deltas. Invalid proposals (conflicts, locked
   positions, rule violations) are flagged.
4. You decide in the UI: accept or reject.
5. **Export:** Partitur writes accepted proposals as a new `.vil` with a bumped version (rules
   as in Cadence's `VERSIONING.md`: MAJOR/MINOR/PATCH, can be overridden) and generates a
   changelog entry for the layout repo. All unaffected fields stay unchanged (including `uid`,
   settings and field order); you load the new file in Vial via *File → Load saved layout*.

![Proposals with before/after](docs/screenshots/009-suggestions.png)

> **Note on the AI features:** Partitur itself contains no language model and no API key; the
> container has no outbound network traffic. The proposals are generated by
> **[Claude Code](https://claude.com/claude-code)** running in the background on your machine.
> This currently requires **Claude access** (e.g. **Claude Pro**). All analyses, simulations
> and visualizations also work without Claude.
> An API integration, e.g. via [openrouter.ai](https://openrouter.ai), is planned.

<details>
<summary>More screenshots</summary>

| | |
|---|---|
| ![Metrics](docs/screenshots/005-analysis-kpi.png) | ![Layer navigation](docs/screenshots/006-analysis-layer-navigation.png) |
| Metrics per frequency profile | Layer navigation graph |
| ![Rules](docs/screenshots/007-analysis-rules.png) | ![File](docs/screenshots/010-flles.png) |
| Design rules and constraints | Resources and QMK settings |
| ![Typing data trends](docs/screenshots/008-typingdata2.png) | ![Tap-dance analysis](docs/screenshots/008-typingdata3.png) |
| Trends over time | Weaknesses and tap-dance effect |

</details>

## Quick start

Requirement: Docker with Compose.

```bash
git clone https://github.com/one7two99/partitur.git
cd partitur

# Put the inputs in place: Vial export (.vil) and keybr data export (typing-data.json)
mkdir -p data/input
cp ~/Downloads/Cadence-FerrisSweep_v1_12_3.vil data/input/
cp ~/Downloads/typing-data.json data/input/

docker compose up -d --build          # UI: http://127.0.0.1:8090
docker compose run --rm partitur check
docker compose run --rm partitur analyze
```

The UI is only reachable locally (`127.0.0.1`). All data stays in the `data/` folder, which
does not belong in the repository.

### Optimizing with Claude Code

Start Claude Code in the project folder and run the slash command:

```
/optimize
/optimize make ° and ² easier to reach
```

New proposals appear automatically in the **Proposals** tab. You can also verify them on the
command line: `docker compose run --rm partitur simulate P-001`.

### Command line

| Command | Purpose |
|---|---|
| `partitur check` | check the configuration (resources, unknown keycodes) |
| `partitur render [--layer N]` | layers as a text grid |
| `partitur analyze [--mix 40/30/30]` | write the analysis bundle (`data/analysis/`) |
| `partitur typing` | keybr: weaknesses and tap-dance effect |
| `partitur keybr-stats --chars` | keybr metrics per character |
| `partitur simulate P-001` | verify a proposal |
| `partitur proposals` | list proposals and their status |
| `partitur export [--bump minor] [--dry-run]` | accepted proposals as a new `.vil` + changelog (`data/export/`) |
| `partitur corpus-import` | own texts/shell history as a frequency profile (opt-in, counts only) |

### Checking the exported file with the Vial parser

Before loading it in Vial, you can check whether Vial understands every keycode. For this the
script downloads the keycode modules of [vial-gui](https://github.com/vial-kb/vial-gui)
(GPL-2.0) at a fixed version into `data/cache/vial-gui/` and decodes the file with them:

```bash
uv run --no-project --with simpleeval python scripts/vial_check.py data/export/<file>.vil
```

## Privacy

- Everything runs locally; the container runs without root privileges, with a read-only file
  system and without outbound connections.
- Your own texts and shell history are only processed when you explicitly run the import;
  only character and bigram counts are stored, never raw lines.

## Status and roadmap

- [x] Foundation: parser, keycode decoder, physical model, host layouts, UI, Docker
- [x] Analysis: generation graph, completeness, cost, findings, constraints
- [x] Typing data and AI: keybr evaluation, tap-dance analysis, `/optimize`, simulation
- [x] Export: accepted proposals as a new `.vil` with changelog
- [ ] AI integration via API (e.g. openrouter.ai) as an alternative to Claude Code
- [ ] More keyboard profiles (e.g. Corne)

## More

- Development, commands and conventions: [`CLAUDE.md`](CLAUDE.md)
- Input formats: [`docs/input-formats.md`](docs/input-formats.md)
- Decisions and assumptions: [`docs/decisions.md`](docs/decisions.md)
- Data sources and licenses: [`docs/data-sources.md`](docs/data-sources.md)
- Logo: [`docs/logo/`](docs/logo/)

## License

[MIT](LICENSE)
