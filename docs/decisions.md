# Entscheidungen und Annahmen

Festgehaltene Antworten auf die offenen Punkte der Work-Order (Abschnitt 12) und
Annahmen, die beim Bauen getroffen wurden.

## Von Philipp entschieden (2026-11-29)

| Punkt | Entscheidung |
|---|---|
| Host-Layout | US-International mit Tottasten, xkb `us(intl)` |
| Daumen | links außen Space, innen Tab; rechts innen Enter, außen Backspace |
| Repo-Ort | eigenes Repo `partitur` (Git-Autor `one7two99`) |
| Startgewichtung DE/EN/Shell | 40/30/30 |
| Shell-History als Korpus | ja, als Opt-in (nur aggregierte Zähler) |
| L10 absichtlich stillgelegt? | ja, nur als `info` melden (Cadence-README: *„in firmware without a trigger by user choice“*) |
| Gesperrte Constraints | Daumenbelegung L0 gesperrt; übrige 5.7-Kandidaten bleiben ungesperrt |
| Weitere Regeln (aus der Cadence-Doku) | gesperrt: innere Spalte nie Hold/Layer (keine seitlichen Bewegungen), NEIO = Pfeile auf Richtungs-Layern, beidseitige Trigger für beidhändige Layer |
| Ziel Vollständigkeit | Cadence muss eine vollständige Tastatur für Deutsch und Englisch abbilden; fehlende Zeichen sind `error` |

## Annahmen (Phase 1)

- **Host-Profile** werden aus den xkb-Daten des Entwicklungsrechners generiert
  (`scripts/gen_host_profiles.py`: `setxkbmap -print | xkbcomp`, Compose-Tabelle
  `en_US.UTF-8`). Tottasten-Kompositionen folgen der X11-Compose-Datei, z. B.
  `' + s = ś`, `' + c = ć`. Eingabemethoden wie IBus können abweichen.
- **Tottaste ohne passende Komposition** (z. B. `~` + `/`): Das Ergebnis hängt von der
  Eingabemethode ab. Das Tool gibt dann „Literal + Zeichen“ aus und markiert es als
  `uncertain`.
- **AltGr** = `RALT` (xkb `level3(ralt_switch)`), `LALT` ist nie AltGr.
- **KC_TRNS** fällt auf Layer 0 durch (Annahme: Layer wurde aus dem Basis-Layer aktiviert).
- **Ziffernblock-Keycodes** (`KC_KP_*`) werden mit aktivem NumLock aufgelöst.
- **Geometrie**: Spaltenversatz aus der Vial-Definition `ferris/sweep`; die Daumenpositionen
  sind für die Darstellung angenähert.
- **Firmware** (aus dem Cadence-Repo, `rules.mk`): `CAPS_WORD_ENABLE = no`,
  `REPEAT_KEY_ENABLE = yes`, `ALT_REPEAT_KEY_ENABLE = yes`. Relevant für die
  Vollständigkeitsprüfung in Phase 2.

## Annahmen (Phase 2)

- **Kostenmodell** (`engine/reach.py`, Einheiten: Home-Row-Zeigefinger-Tap = 1.0):
  Position (Effort-Grid) + Tap-Dance-Zustand (Hold +0.6, Double-Tap +0.9, Tap-Hold +1.2)
  + Layer-Zugang (0.3 + Hold-Aufwand des Fingers, Tapping Term ≥ 400 ms +0.5,
  Einrasten +1.0) + Modifier (0.3 + Hold-Aufwand, per Tap-Dance +0.2)
  + gleiche Hand wie die Zieltaste (+0.4 je gehaltene Taste) + Akkord (+0.5 je gehaltene
  Taste ab der zweiten) + Tottasten-Auflösung (Space-Tap +0.2) bzw. Komposition.
- **„Umständlich“** = Kosten > 5 oder ≥ 3 gleichzeitig gehaltene Tasten.
- **Unmöglich** (verworfen): Zieltaste = gehaltene Taste oder derselbe Finger hält und tippt.
  Ein Daumen bedient nie zwei Tasten gleichzeitig.
- **Modifier-Quellen**: Home-Row-Mods des Default-Layers (vor dem Layer-Trigger gehalten)
  und Modifier-Tasten auf dem aktiven Layer. Bei mehreren Quellen gewinnt die günstigste,
  bevorzugt auf der Gegenhand.
- **AltGr** zählt bei Shortcuts nicht als Alt (unter `us(intl)` ist RAlt = AltGr).
- **Layer-Zugang** wird bis Tiefe 2 gesucht; nach einem Einrasten (DF/TO) gelten die
  vorherigen Holds als losgelassen.
- **Kennzahlen** nutzen pro Zeichen den günstigsten Weg. Wer `'` über die Basis-Tottaste
  tippt, hat in der Praxis mehr Tottasten-Auflösungen, als die Kennzahl zeigt.
- **Tap-Dance-Latenz**: Vial-Tap-Dances entscheiden nach Ablauf des Tapping Terms oder
  bei Unterbrechung durch die nächste Taste. Das Tool misst keine Latenz, es meldet die
  Konstellation und stellt keybr-Werte daneben.

## Annahmen (Phase 3)

- **Tastenart** für keybr-Zeichen: Taste, auf der das Zeichen getippt wird (L0; Ziffern
  über L3). `td_hrm` = Tap-Dance mit Modifier-Hold, `td_layer` = Tap-Dance mit Layer-Hold
  oder Tap-Hold (auch Space), `normal` = einfacher Keycode.
- **Tap-Dance-Effekt** wird dreifach geschätzt, nicht vorausgesetzt:
  1. gleicher Finger: Tap-Dance- vs. normale Tasten,
  2. gewichtete Regression `ms ~ Finger + Reihe + td_hrm + td_layer` (Gewicht = Treffer,
     nur Kleinbuchstaben mit ≥ 20 Treffern),
  3. Ären-Vergleich: derselbe Buchstabe jetzt (letzte 1000 Matrix-Sessions) vs. die letzten
     1000 Sessions der Wide-Ära (andere Tastatur, ohne Tap-Dance). Das neutralisiert die
     Schwierigkeit des Buchstabens, nicht aber Lerneffekte und Geometriewechsel.
- **Schwachstellen-Rang** = 0,7 · z(ms) + 0,3 · z(Fehlerrate).
- **Trends**: Wochen nach SQLite `%Y-%W`; Gesamt-WPM über alle Layouts, gewichtet mit
  Session-Länge.
- **Combos** werden über die Keycodes auf L0 an Positionen gebunden; Kosten
  0,5 + 0,6 · Summe der Tap-Kosten. Gleicher Finger nur bei benachbarten Tasten.
- **Vorschläge** sind ungültig bei: falschem `from`, unbekannten Keycodes, Änderungen an
  gesperrten Positionen bzw. deren Tap-Dances, Verletzung gesperrter Regeln.
- **Shell-History**: erkannt werden fish (`- cmd:`), zsh (extended) und bash; gespeichert
  werden nur Zähler in `data/cache/corpus_own.json`.

## Annahmen (Phase 4)

- **Export** wendet die angenommenen Vorschläge in ID-Reihenfolge auf eine Kopie an; jeder
  Konflikt (falsches `from`, zwei Vorschläge auf derselben Position, unbekannte Keycodes)
  bricht ab, ohne etwas zu schreiben. Bestehende Exportdateien werden nie überschrieben.
- **Versionsstufe** nach Cadence `VERSIONING.md`: jede Änderung auf L0 (auch ein
  Tap-Dance, der auf L0 liegt) = MAJOR; leere Position/neuer Tap-Dance/neues Macro/neue
  Combo = MINOR; sonst PATCH. Überschreibbar per `--bump`.
- **Changelog** im Format des Cadence-Repos (Englisch, Positionsnamen wie `L1 Y-pos`);
  Begründung, Effekt und Risiko werden aus dem Vorschlag übernommen (in dessen Sprache).
- **Vial-Kompatibilität**: Vial liest Wrapper wie `RSA(kc)` über seinen Ausdrucks-Parser
  (`any_keycode.py`), speichert sie aber als Hex (`0x16..`), wenn sie nicht in der
  Wrapper-Liste der Oberfläche stehen. `scripts/vial_check.py` prüft das mit dem
  Original-Code (vial-gui `aef8222`).
