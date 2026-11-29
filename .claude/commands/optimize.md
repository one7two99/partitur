---
description: Generate optimization proposals for the Cadence layout and have the tool verify them
argument-hint: "[focus, e.g. 'make L10 reachable' or 'latency']"
---

# /optimize – proposals for Cadence

Principle: **You propose, the tool verifies.** You never edit the `.vil` yourself; you write
proposals as JSON to `data/proposals/`. Only pass on proposals that `partitur simulate`
confirms as valid.

User focus (optional): $ARGUMENTS

## 1. Generate and read the current state

1. Run `uv run partitur analyze` (or `docker compose run --rm partitur analyze`).
2. Read `data/analysis/summary.md` in full: layer grids, tap dances, macros, findings,
   completeness, metrics, typing data, free resources, previous proposals.
3. For details, look things up selectively in `data/analysis/report.json` (do not load it whole):
   `findings[].evidence`, `completeness.<de|en|functions|shortcuts>.items[].best/alternatives`,
   `access`, `typing.td_effect`.
4. Read `config/constraints.yaml`.

## 2. Rules for proposals

- **Never change or violate locked constraints (`locked: true`)** – neither the positions
  nor the tap dances referenced there. Rules (`kind: rule`) apply to all layers: no
  holds/layers on the inner column, NEIO = arrows on L4/L5/L8, bilateral triggers for
  L6–L9/L11. The goal `complete-de-en` must not get worse.
- Unlocked constraints are deliberate decisions. Change them only with a clear rationale and
  name the change in the `risk` field.
- Take free resources into account: combos (all 32 free), free tap dances and macros, empty
  layers, `KC_NO` positions in easily reachable spots.
- Combos reference **keycodes as they are assigned on L0** (e.g. `TD(2)` for S, `KC_C` for C),
  not letters. Unused slots = `KC_NO`.
- Keycodes in `.vil` notation: `KC_…`, `TD(n)`, `LT3(KC_ENTER)`, `MO(n)`, `LSFT(KC_8)`,
  `RALT(KC_Q)`, `M7`. Under `us(intl)`, `' " \` ~ ^` are dead keys.
- `from` in `changes` must match the current keycode exactly.
- One proposal = one coherent idea. Prefer several small ones over one big one.
- For typing data: missing data means "no data", not "bad".

## 3. Write the proposal

Schema: `schemas/proposal.schema.json`. Next free ID: highest existing
`data/proposals/P-*.json` + 1. File: `data/proposals/P-<nnn>.json`.

```json
{
  "id": "P-001",
  "title": "Short and specific",
  "category": "reachability | completeness | ergonomics | conflict | latency",
  "rationale": "Which findings/metrics, why this solution",
  "addresses": ["finding-id"],
  "changes": [{"layer": 0, "row": 2, "col": 2, "from": "KC_C", "to": "TD(16)"}],
  "tap_dance_changes": [{"index": 16, "value": ["KC_C", "MO(10)", "KC_NO", "KC_NO", 200]}],
  "macro_changes": [{"index": 20, "value": [["text", "…"]]}],
  "combo_changes": [{"index": 0, "value": ["KC_C", "KC_D", "KC_NO", "KC_NO", "MO(10)"]}],
  "expected_effect": "What should change measurably",
  "risk": "What could get worse",
  "author": "Claude Code",
  "created": "YYYY-MM-DD"
}
```

## 4. Have it verified

Run `uv run partitur simulate P-<nnn>` for each proposal.

- `valid: NO` → fix the problems/constraint violations or discard the proposal.
- Check that the expected findings are removed and no new errors/warnings appear.
- Assess the metric deltas (cost/char, SFB, layer switches) honestly. Name regressions in
  `risk` or adjust the proposal.

## 5. Result

Report briefly: which proposals, the simulated delta for each (findings before → after,
cost/char), risks. The UI ("Proposals" tab) shows them automatically; there the user decides
whether to accept or reject. Never set the status yourself.
