---
description: Optimierungsvorschläge für das Cadence-Layout erzeugen und vom Tool nachrechnen lassen
argument-hint: "[Fokus, z. B. 'L10 erreichbar machen' oder 'Latenz']"
---

# /optimize – Vorschläge für Cadence

Grundsatz: **Du schlägst vor, das Tool rechnet nach.** Du änderst nie die `.vil` selbst,
sondern schreibst Vorschläge als JSON nach `data/proposals/`. Nur Vorschläge, die
`partitur simulate` als gültig bestätigt, gibst du weiter.

Fokus des Nutzers (optional): $ARGUMENTS

## 1. Aktuellen Stand erzeugen und lesen

1. `uv run partitur analyze` ausführen (bzw. `docker compose run --rm partitur analyze`).
2. `data/analysis/summary.md` vollständig lesen: Layer-Raster, Tap-Dances, Macros,
   Findings, Vollständigkeit, Kennzahlen, Tippdaten, freie Ressourcen, bisherige Vorschläge.
3. Für Details gezielt in `data/analysis/report.json` nachsehen (nicht komplett laden):
   `findings[].evidence`, `completeness.<de|en|functions|shortcuts>.items[].best/alternatives`,
   `access`, `tippdaten.td_effekt`.
4. `config/constraints.yaml` lesen.

## 2. Regeln für Vorschläge

- **Gesperrte Constraints (`locked: true`) nie ändern oder verletzen** – weder die
  Positionen noch die dort referenzierten Tap-Dances. Regeln (`kind: rule`) gelten für
  alle Layer: keine Holds/Layer auf der inneren Spalte, NEIO = Pfeile auf L4/L5/L8,
  beidseitige Trigger für L6–L9/L11. Das Ziel `complete-de-en` darf sich nicht verschlechtern.
- Ungesperrte Constraints sind bewusste Entscheidungen. Änderungen daran nur mit klarer
  Begründung und im Feld `risk` benennen.
- Freie Ressourcen mitdenken: Combos (alle 32 frei), freie Tap-Dances und Macros, leere
  Layer, `KC_NO`-Positionen auf gut erreichbaren Plätzen.
- Combos referenzieren **Keycodes, wie sie auf L0 belegt sind** (z. B. `TD(2)` für S,
  `KC_C` für C), nicht Buchstaben. Ungenutzte Slots = `KC_NO`.
- Keycodes in der Schreibweise der `.vil`: `KC_…`, `TD(n)`, `LT3(KC_ENTER)`, `MO(n)`,
  `LSFT(KC_8)`, `RALT(KC_Q)`, `M7`. Unter `us(intl)` sind `' " \` ~ ^` Tottasten.
- `from` in `changes` muss exakt dem aktuellen Keycode entsprechen.
- Ein Vorschlag = eine zusammenhängende Idee. Lieber mehrere kleine als einen großen.
- Für Tippdaten gilt: Fehlende Daten heißen „keine Daten“, nicht „schlecht“.

## 3. Vorschlag schreiben

Schema: `schemas/proposal.schema.json`. Nächste freie ID: höchste vorhandene
`data/proposals/P-*.json` + 1. Datei: `data/proposals/P-<nnn>.json`.

```json
{
  "id": "P-001",
  "title": "Kurz und konkret",
  "category": "reachability | completeness | ergonomics | conflict | latency",
  "rationale": "Welche Findings/Kennzahlen, warum diese Lösung",
  "addresses": ["finding-id"],
  "changes": [{"layer": 0, "row": 2, "col": 2, "from": "KC_C", "to": "TD(16)"}],
  "tap_dance_changes": [{"index": 16, "value": ["KC_C", "MO(10)", "KC_NO", "KC_NO", 200]}],
  "macro_changes": [{"index": 20, "value": [["text", "…"]]}],
  "combo_changes": [{"index": 0, "value": ["KC_C", "KC_D", "KC_NO", "KC_NO", "MO(10)"]}],
  "expected_effect": "Was sich messbar ändern soll",
  "risk": "Was schlechter werden könnte",
  "author": "Claude Code",
  "created": "YYYY-MM-DD"
}
```

## 4. Nachrechnen lassen

Für jeden Vorschlag `uv run partitur simulate P-<nnn>` ausführen.

- `gültig: NEIN` → Probleme/Constraint-Verstöße beheben oder Vorschlag verwerfen.
- Prüfen, ob die erwarteten Findings entfallen und keine neuen Fehler/Warnungen entstehen.
- Kennzahlen-Delta (Kosten/Zeichen, SFB, Layer-Wechsel) ehrlich bewerten. Verschlechterungen
  in `risk` nennen oder den Vorschlag anpassen.

## 5. Ergebnis

Kurz berichten: welche Vorschläge, jeweils simuliertes Delta (Findings vorher → nachher,
Kosten/Zeichen), Risiken. Die UI (Tab „Vorschläge“) zeigt sie automatisch; dort entscheidet
der Nutzer über annehmen/ablehnen. Den Status nie selbst setzen.
