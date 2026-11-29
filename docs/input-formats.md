# Eingabeformate

Alle Eingaben liegen in `./data/input/` (im Container `/data/input/`). Der Ordner `data/`
ist per `.gitignore` vom Repo ausgeschlossen. Die Parser tolerieren unbekannte Felder und
melden fehlende Pflichtfelder mit Feldnamen und Index.

## Vial-Export (`*.vil`, auch `*.vial`)

Gelesen wird die neueste Datei im Eingabeordner (nach Änderungszeit), alternativ per
`partitur … --vil <pfad>`. Parser: `backend/partitur/engine/vil.py`.

JSON-Objekt, Serialisierung wie vial-gui (`json.dumps` mit Standardoptionen, eine Zeile,
`", "`/`": "` als Trenner). Ein Round-Trip ist dadurch byte-identisch.

| Feld | Pflicht | Form (Cadence v1.12.3) |
|---|---|---|
| `version` | – | `1` |
| `uid` | – | 64-bit-Integer (Keyboard-UID); in Test-Fixtures durch Dummy ersetzt |
| `layout` | ja | 16 Layer × 8 Matrixzeilen × 5 Spalten; `-1` = keine Taste (Daumenzeilen 3/7 haben nur Spalte 0 und 1) |
| `tap_dance` | ja | 64 × `[on_tap, on_hold, on_double_tap, on_tap_hold, tapping_term_ms]` |
| `macro` | ja | 32 × Liste von Aktionen (siehe unten), leer = `[]` |
| `combo` | – | 32 × `[k1, k2, k3, k4, output]` |
| `key_override` | – | 32 × Objekt `trigger`, `replacement`, `layers` (Bitmaske), `trigger_mods`, `negative_mod_mask`, `suppressed_mods`, `options` |
| `alt_repeat_key` | – | 32 × Objekt `keycode`, `alt_keycode`, `allowed_mods`, `options` |
| `settings` | – | QMK-Settings als `{"<QSID>": wert}`; Klarnamen in `profiles/vial/qmk_settings.yaml` |
| `encoder_layout`, `layout_options`, `vial_protocol`, `via_protocol` | – | werden unverändert durchgereicht |

### Macro-Aktionen

| Aktion | Bedeutung |
|---|---|
| `["text", "…"]` | `send_string`: jedes Zeichen wird über die US-ASCII-Tabelle zu Keycode (+Shift). Unter `us-intl` erzeugen `' " \` ~ ^` dabei **Tottasten**. |
| `["tap", kc, kc, …]` | Keycodes nacheinander tippen (auch mit Wrappern wie `LSFT(KC_4)`) |
| `["down", kc, …]` / `["up", kc, …]` | Tasten halten / loslassen (z. B. `KC_RSHIFT`, `KC_RALT` für Ä) |
| `["delay", ms]` | Pause, für die Ausgabe ohne Bedeutung |

### Keycodes

Decoder: `backend/partitur/engine/keycodes.py`. Er versteht:

- Legacy-Namen (`KC_BSPACE`, `KC_SCOLON`, `KC_LCTRL`, `KC_PGDOWN`, `KC_PSCREEN`,
  `KC_SCROLLLOCK`, `KC_AGIN`, `KC_PSTE`, `KC_MS_U`, `KC_BTN1`, `KC_WH_D` …), aktuelle
  QMK-Namen und Kurzformen
- Vial-Syntax `LT<n>(kc)`, `LM<n>(mods)`, `M<n>`
- `TD(n)`, `MO/DF/TG/TO/TT/OSL/PDF(n)`, `LT(n, kc)`, `LM(n, mods)`
- Modifier-Wrapper `LSFT() LCTL() LALT() LGUI() RSFT() RCTL() RALT() RGUI()`, Kombinationen
  `SGUI() LCA() MEH() HYPR() C_S()` …, auch verschachtelt
- Mod-Tap `MT(MOD_…|MOD_…, kc)`, `*_T(kc)`, `OSM(mod)`
- Sonderfunktionen `QK_BOOT`, `QK_REBOOT`, `CW_TOGG`, `QK_REP`, Space-Cadet …
- numerische Keycodes `0x…` (Basis- und Modifier-Bereich)

Unbekanntes wird als `Unknown` mit Begründung gemeldet (`partitur check`, API-Feld
`unknown_keycodes`, rote Umrandung in der UI).

## keybr-Export (`typing-data.json`)

Dateiname fest: `data/input/typing-data.json` (~29 MB). Parser und Cache:
`backend/partitur/engine/keybr.py`.

JSON-Array von Sessions:

```json
{"layout": "en-colemak-dh-matrix", "textType": "generated",
 "timeStamp": "2026-11-29T11:57:41.000Z", "length": 130, "time": 25281,
 "errors": 12, "speed": 308.53,
 "histogram": [{"codePoint": 32, "hitCount": 22, "missCount": 1, "timeToType": 355}]}
```

| Feld | Bedeutung |
|---|---|
| `layout` | keybr-Layout; `en-colemak-dh-matrix` = Sweep-Ära (seit 2025-05-04), Standardfilter |
| `textType` | `generated`, `natural`, `numbers` |
| `timeStamp` | ISO-8601 UTC. **Die Datei ist nicht sortiert**; beim Laden wird sortiert. |
| `length`, `time`, `errors` | Zeichen, Dauer in ms, Fehler |
| `speed` | Zeichen pro Minute (WPM = speed / 5) |
| `histogram[].timeToType` | ⌀ ms pro Treffer für dieses Zeichen; Aggregation gewichtet mit `hitCount` |

Abgedeckt sind nur Space, a–z, einzelne Großbuchstaben, 0–9 und `,`. Für Sonderzeichen,
Umlaute und Symbol-Layer gibt es **keine** Tippdaten („keine Daten“, nicht „schlecht“).

Stand der echten Datei: 23.597 Sessions (2024-03-26 bis 2026-11-29), davon 5.920
`en-colemak-dh-matrix`.

### Cache

`partitur keybr-import` (oder der erste API-Aufruf) schreibt `data/cache/keybr.sqlite`
mit den Tabellen `sessions` (chronologische `id`) und `hist`. Der Cache wird neu gebaut,
wenn sich Größe/Änderungszeit der Quelldatei oder die Parser-Version ändern.

## Eigene Korpora (Opt-in)

- `data/corpus/*.txt` – eigene Texte (UTF-8) als Häufigkeitsbasis
- `data/corpus/shell_history` – Shell-History, z. B. eine Kopie von
  `~/.local/share/fish/fish_history` (fish), `~/.zsh_history` oder `~/.bash_history`

Verarbeitet wird nur auf ausdrücklichen Aufruf: `partitur corpus-import`. Ergebnis ist
`data/cache/corpus_own.json` mit Zeichen- und Bigramm-Zählern, **keine Rohzeilen**. Danach
erscheint in der Analyse das Profil „own“ (Gewichtung per `--mix DE/EN/Shell/Eigenes` bzw.
API-Parameter `own`). Die Rohdateien können nach dem Import gelöscht werden.

## Vorschläge (`data/proposals/`)

- `P-<nnn>.json` nach `schemas/proposal.schema.json`, erzeugt von Claude Code (`/optimize`)
- `state.json` – Status je Vorschlag (`neu` | `angenommen` | `abgelehnt`), von der UI gesetzt
