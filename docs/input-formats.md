# Input formats

All inputs live in `./data/input/` (in the container `/data/input/`). The `data/` folder is
excluded from the repo via `.gitignore`. The parsers tolerate unknown fields and report
missing required fields with field name and index.

## Vial export (`*.vil`, also `*.vial`)

The newest file in the input folder (by modification time) is read, or alternatively the one
given with `partitur … --vil <path>`. Parser: `backend/partitur/engine/vil.py`.

JSON object, serialized like vial-gui (`json.dumps` with default options, a single line,
`", "`/`": "` as separators). This makes a round trip byte-identical.

| Field | Required | Shape (Cadence v1.12.3) |
|---|---|---|
| `version` | – | `1` |
| `uid` | – | 64-bit integer (keyboard UID); replaced by a dummy in test fixtures |
| `layout` | yes | 16 layers × 8 matrix rows × 5 columns; `-1` = no key (thumb rows 3/7 only have columns 0 and 1) |
| `tap_dance` | yes | 64 × `[on_tap, on_hold, on_double_tap, on_tap_hold, tapping_term_ms]` |
| `macro` | yes | 32 × list of actions (see below), empty = `[]` |
| `combo` | – | 32 × `[k1, k2, k3, k4, output]` |
| `key_override` | – | 32 × object `trigger`, `replacement`, `layers` (bitmask), `trigger_mods`, `negative_mod_mask`, `suppressed_mods`, `options` |
| `alt_repeat_key` | – | 32 × object `keycode`, `alt_keycode`, `allowed_mods`, `options` |
| `settings` | – | QMK settings as `{"<QSID>": value}`; readable names in `profiles/vial/qmk_settings.yaml` |
| `encoder_layout`, `layout_options`, `vial_protocol`, `via_protocol` | – | passed through unchanged |

### Macro actions

| Action | Meaning |
|---|---|
| `["text", "…"]` | `send_string`: each character is mapped via the US ASCII table to a keycode (+Shift). Under `us-intl`, `' " \` ~ ^` produce **dead keys** in the process. |
| `["tap", kc, kc, …]` | tap keycodes one after another (also with wrappers like `LSFT(KC_4)`) |
| `["down", kc, …]` / `["up", kc, …]` | hold / release keys (e.g. `KC_RSHIFT`, `KC_RALT` for Ä) |
| `["delay", ms]` | pause, irrelevant for the output |

### Keycodes

Decoder: `backend/partitur/engine/keycodes.py`. It understands:

- legacy names (`KC_BSPACE`, `KC_SCOLON`, `KC_LCTRL`, `KC_PGDOWN`, `KC_PSCREEN`,
  `KC_SCROLLLOCK`, `KC_AGIN`, `KC_PSTE`, `KC_MS_U`, `KC_BTN1`, `KC_WH_D` …), current QMK
  names and short forms
- Vial syntax `LT<n>(kc)`, `LM<n>(mods)`, `M<n>`
- `TD(n)`, `MO/DF/TG/TO/TT/OSL/PDF(n)`, `LT(n, kc)`, `LM(n, mods)`
- modifier wrappers `LSFT() LCTL() LALT() LGUI() RSFT() RCTL() RALT() RGUI()`, combinations
  `SGUI() LCA() MEH() HYPR() C_S()` …, also nested
- mod-tap `MT(MOD_…|MOD_…, kc)`, `*_T(kc)`, `OSM(mod)`
- special functions `QK_BOOT`, `QK_REBOOT`, `CW_TOGG`, `QK_REP`, Space Cadet …
- numeric keycodes `0x…` (basic and modifier range)

Anything unknown is reported as `Unknown` with a reason (`partitur check`, API field
`unknown_keycodes`, red outline in the UI).

## keybr export (`typing-data.json`)

Fixed file name: `data/input/typing-data.json` (~29 MB). Parser and cache:
`backend/partitur/engine/keybr.py`.

JSON array of sessions:

```json
{"layout": "en-colemak-dh-matrix", "textType": "generated",
 "timeStamp": "2026-11-29T11:57:41.000Z", "length": 130, "time": 25281,
 "errors": 12, "speed": 308.53,
 "histogram": [{"codePoint": 32, "hitCount": 22, "missCount": 1, "timeToType": 355}]}
```

| Field | Meaning |
|---|---|
| `layout` | keybr layout; `en-colemak-dh-matrix` = Sweep era (since 2025-05-04), default filter |
| `textType` | `generated`, `natural`, `numbers` |
| `timeStamp` | ISO 8601 UTC. **The file is not sorted**; it is sorted on load. |
| `length`, `time`, `errors` | characters, duration in ms, errors |
| `speed` | characters per minute (WPM = speed / 5) |
| `histogram[].timeToType` | mean ms per hit for this character; aggregation weighted by `hitCount` |

Only Space, a–z, single uppercase letters, 0–9 and `,` are covered. For special characters,
umlauts and symbol layers there is **no** typing data ("no data", not "bad").

State of the real file: 23,597 sessions (2024-03-26 to 2026-11-29), of which 5,920 are
`en-colemak-dh-matrix`.

### Cache

`partitur keybr-import` (or the first API call) writes `data/cache/keybr.sqlite` with the
tables `sessions` (chronological `id`) and `hist`. The cache is rebuilt when the size or
modification time of the source file or the parser version changes.

## Own corpora (opt-in)

- `data/corpus/*.txt` – your own texts (UTF-8) as a frequency basis
- `data/corpus/shell_history` – shell history, e.g. a copy of
  `~/.local/share/fish/fish_history` (fish), `~/.zsh_history` or `~/.bash_history`

Processing only happens when explicitly invoked: `partitur corpus-import`. The result is
`data/cache/corpus_own.json` with character and bigram counts, **no raw lines**. After that,
the profile "own" appears in the analysis (weighting via `--mix DE/EN/Shell/Own` or the API
parameter `own`). The raw files can be deleted after the import.

## Proposals (`data/proposals/`)

- `P-<nnn>.json` according to `schemas/proposal.schema.json`, created by Claude Code
  (`/optimize`)
- `state.json` – status per proposal (`new` | `accepted` | `rejected`), set by the UI;
  legacy German values (`neu` | `angenommen` | `abgelehnt`) are migrated transparently
