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
