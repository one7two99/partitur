# Decisions and assumptions

Recorded answers to the open points of the work order (section 12) and assumptions made
during the build.

## Decided by Philipp (2026-11-29)

| Point | Decision |
|---|---|
| Host layout | US International with dead keys, xkb `us(intl)` |
| Thumbs | left outer Space, inner Tab; right inner Enter, outer Backspace |
| Repo location | separate repo `partitur` (Git author `one7two99`) |
| Initial weighting DE/EN/Shell | 40/30/30 |
| Shell history as corpus | yes, as opt-in (aggregated counts only) |
| L10 intentionally dormant? | yes, report only as `info` (Cadence README: *"in firmware without a trigger by user choice"*) |
| Locked constraints | L0 thumb assignment locked; the other 5.7 candidates stay unlocked |
| Further rules (from the Cadence docs) | locked: inner column never hold/layer (no lateral movements), NEIO = arrows on direction layers, bilateral triggers for two-handed layers |
| Completeness goal | Cadence must provide a complete keyboard for German and English; missing characters are `error` |

## Decided by Philipp (2026-11-29): project language

| Point | Decision |
|---|---|
| Project language | the whole project switches to English (app, docs, commits, working language); English only, no i18n |
| Proposal status values | renamed `neu`/`angenommen`/`abgelehnt` → `new`/`accepted`/`rejected`; existing `data/proposals/state.json` is migrated transparently (legacy values are read and rewritten in English on the next write) |
| IDs | finding IDs and `B<n>` hypothesis IDs stay unchanged |
| `prompts/` | removed from the repo and git-ignored; the original (German) work order stays local only |

## Assumptions (phase 1)

- **Host profiles** are generated from the xkb data of the development machine
  (`scripts/gen_host_profiles.py`: `setxkbmap -print | xkbcomp`, Compose table
  `en_US.UTF-8`). Dead-key compositions follow the X11 Compose file, e.g.
  `' + s = ś`, `' + c = ć`. Input methods such as IBus may differ.
- **Dead key without a matching composition** (e.g. `~` + `/`): the result depends on the
  input method. The tool then outputs "literal + character" and marks it as `uncertain`.
- **AltGr** = `RALT` (xkb `level3(ralt_switch)`), `LALT` is never AltGr.
- **KC_TRNS** falls through to layer 0 (assumption: the layer was activated from the base
  layer).
- **Keypad keycodes** (`KC_KP_*`) are resolved with NumLock active.
- **Geometry**: column stagger from the Vial definition `ferris/sweep`; the thumb positions
  are approximated for display.
- **Firmware** (from the Cadence repo, `rules.mk`): `CAPS_WORD_ENABLE = no`,
  `REPEAT_KEY_ENABLE = yes`, `ALT_REPEAT_KEY_ENABLE = yes`. Relevant for the completeness
  check in phase 2.

## Assumptions (phase 2)

- **Cost model** (`engine/reach.py`, unit: home-row index-finger tap = 1.0):
  position (effort grid) + tap-dance state (hold +0.6, double-tap +0.9, tap-hold +1.2)
  + layer access (0.3 + the finger's hold effort, tapping term ≥ 400 ms +0.5,
  lock +1.0) + modifier (0.3 + hold effort, via tap dance +0.2)
  + same hand as the target key (+0.4 per held key) + chord (+0.5 per held key from the
  second one on) + dead-key resolution (Space tap +0.2) or composition.
- **"Cumbersome"** = cost > 5 or ≥ 3 keys held simultaneously.
- **Impossible** (discarded): target key = held key, or the same finger holds and taps.
  A thumb never operates two keys at the same time.
- **Modifier sources**: home-row mods of the default layer (held before the layer trigger)
  and modifier keys on the active layer. With several sources the cheapest wins, preferably
  on the opposite hand.
- **AltGr** does not count as Alt for shortcuts (under `us(intl)`, RAlt = AltGr).
- **Layer access** is searched up to depth 2; after a lock (DF/TO) the previous holds are
  considered released.
- **Metrics** use the cheapest way per character. Anyone who types `'` via the base-layer
  dead key has more dead-key resolutions in practice than the metric shows.
- **Tap-dance latency**: Vial tap dances decide when the tapping term expires or when
  interrupted by the next key. The tool does not measure latency; it reports the
  constellation and puts keybr values next to it.

## Assumptions (phase 3)

- **Key type** for keybr characters: the key on which the character is typed (L0; digits via
  L3). `td_hrm` = tap dance with modifier hold, `td_layer` = tap dance with layer hold or
  tap-hold (including Space), `normal` = plain keycode.
- The **tap-dance effect** is estimated three ways, not presupposed:
  1. same finger: tap-dance vs. normal keys,
  2. weighted regression `ms ~ finger + row + td_hrm + td_layer` (weight = hits, lowercase
     letters with ≥ 20 hits only),
  3. era comparison: the same letter now (last 1000 matrix sessions) vs. the last 1000
     sessions of the Wide era (different keyboard, no tap dances). This neutralizes the
     difficulty of the letter, but not learning effects and the change of geometry.
- **Weakness rank** = 0.7 · z(ms) + 0.3 · z(error rate).
- **Trends**: weeks per SQLite `%Y-%W`; overall WPM across all layouts, weighted by session
  length.
- **Combos** are bound to positions via the keycodes on L0; cost
  0.5 + 0.6 · sum of the tap costs. Same finger only for adjacent keys.
- **Proposals** are invalid if: wrong `from`, unknown keycodes, changes to locked positions
  or their tap dances, violation of locked rules.
- **Shell history**: fish (`- cmd:`), zsh (extended) and bash are recognized; only counts
  are stored, in `data/cache/corpus_own.json`.

## Assumptions (phase 4)

- **Export** applies the accepted proposals to a copy in ID order; any conflict (wrong
  `from`, two proposals on the same position, unknown keycodes) aborts without writing
  anything. Existing export files are never overwritten.
- **Version level** per Cadence `VERSIONING.md`: any change on L0 (including a tap dance
  that sits on L0) = MAJOR; empty position/new tap dance/new macro/new combo = MINOR;
  otherwise PATCH. Can be overridden with `--bump`.
- **Changelog** in the format of the Cadence repo (English, position names like `L1 Y-pos`);
  rationale, effect and risk are taken from the proposal (in its language).
- **Vial compatibility**: Vial reads wrappers like `RSA(kc)` via its expression parser
  (`any_keycode.py`), but saves them as hex (`0x16..`) if they are not in the UI's wrapper
  list. `scripts/vial_check.py` checks this with the original code (vial-gui `aef8222`).
