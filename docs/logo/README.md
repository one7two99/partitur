# Partitur – Logo

![Partitur](partitur-logo.svg)

## Idee

Eine Partitur zeigt alle Stimmen gleichzeitig, und Partitur zeigt alle Layer des Layouts gleichzeitig.

- **Fünf Notenlinien** stehen für die Partitur.
- **Zehn Tasten als Noten** bilden zwei Gruppen, so wie die beiden Hälften des Ferris Sweep. Die Tonhöhe folgt der Spaltenstaffelung: Der Pinky liegt am tiefsten, der Mittelfinger am höchsten.
- **Je zwei schräg gestellte Daumentasten** liegen unter der Linie.
- **Eine Akzent-Note** (linker Mittelfinger) steht für einen gerade aktiven Layer.

## Dateien

| Datei | Verwendung |
|---|---|
| `partitur-logo.svg` | Bildmarke + Schriftzug, dunkel auf hellem Grund |
| `partitur-logo-dark.svg` | Bildmarke + Schriftzug, hell auf dunklem Grund |
| `partitur-mark.svg` | nur Bildmarke, für hellen Grund |
| `partitur-mark-dark.svg` | nur Bildmarke, für dunklen Grund |
| `partitur-icon.svg` | App-Icon / Favicon (512 × 512, abgerundet) |
| `png/` | PNG-Exporte: Logo 1200 px breit, Icon 512/192/32 px |
| `src/gen_logo.py` | Generator für alle SVGs |

Alle SVGs haben einen transparenten Hintergrund (außer dem Icon). Der Schriftzug ist in Pfade umgewandelt, die Schrift muss also nicht installiert sein.

## Farben

| Name | Wert |
|---|---|
| Tinte | `#15171C` |
| Papier | `#F5F6F8` |
| Akzent | `#E8833A` |

## Schriften

- Schriftzug: **Space Grotesk** SemiBold (600), Laufweite −0,035 em, kleingeschrieben
- Begleittext/UI-Mono: **IBM Plex Mono**
- Beide stehen unter der SIL Open Font License.

## Hinweise

- Unter etwa 24 px werden die fünf Linien zu dicht. Für ein echtes 16-px-Favicon braucht es eine vereinfachte Variante.
- Neu erzeugen:
  ```bash
  python3 docs/logo/src/gen_logo.py SpaceGrotesk[wght].ttf docs/logo
  ```
  Die variable Schriftdatei liegt in `google/fonts` unter `ofl/spacegrotesk/`. Benötigt wird `fonttools`.
