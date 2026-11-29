<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/partitur-logo-dark.svg">
    <img src="docs/logo/partitur-logo.svg" alt="Partitur" width="420">
  </picture>
</p>

# Partitur

**Partitur** ist ein lokales Analyse-Dashboard für Tastaturlayouts auf programmierbaren
Split-Keyboards. Es liest die **Vial-Konfiguration** (`.vil`/`.vial`) und die **echten
Tippdaten von [keybr.com](https://www.keybr.com)** und schlägt auf dieser Grundlage eine
**personalisierte Optimierung** des Layouts vor – nicht nach allgemeinen Faustregeln,
sondern danach, wie *du* auf *deiner* Konfiguration tatsächlich tippst.

Eine Partitur zeigt alle Stimmen gleichzeitig – Partitur zeigt alle Layer eines Layouts
gleichzeitig.

![Alle Layer auf einen Blick](docs/screenshots/001-all-layers.png)

## Warum 34 Tasten?

Partitur ist für das Layout [Cadence](https://github.com/one7two99/cadence) auf dem
**Ferris Sweep** entstanden, einem 34-Tasten-Split-Keyboard. Ich bin persönlich vom
Sweep bzw. von 34-Tasten-Keyboards überzeugt – deshalb wird Partitur primär darauf
entwickelt und getestet.

Die Analyse ist aber nicht an den Sweep gebunden: Das physische Modell (Tastenpositionen,
Finger, Effort-Grid) ist eine Profildatei unter `profiles/keyboard/`. Mit einem eigenen
Profil lässt sich Partitur auch für andere Tastaturen wie das **Corne** (36/42 Tasten)
nutzen und optimieren.

## Funktionen

### Layout verstehen

- **Alle Layer gleichzeitig** in echter Sweep-Geometrie, dazu eine Einzelansicht mit allen
  Details pro Taste: Tap, Hold, Double-Tap und Tap-Hold aus den Tap-Dances, Keycode,
  Finger und Reihe.
- **Layer-Trigger farbig markiert:** Welche Taste muss ich halten, tippen+halten oder
  einrasten, um diesen Layer zu erreichen?
- **Zeichen statt Keycodes:** Partitur löst alles unter dem Host-Layout des Betriebssystems
  auf – Standard ist US-International mit Tottasten (`us(intl)`), dazu `us`, `de`,
  `us-altgr-intl` und `eurkey`. Tottasten werden markiert, Macros werden simuliert und als
  Ergebnis angezeigt (z. B. `$()←`, `2>&1`, `Ä`).
- **Keycode-Decoder** für Legacy- und aktuelle QMK-Namen, Vial-Syntax (`LT3(KC_ENTER)`)
  und alle gängigen Wrapper; Unbekanntes wird gemeldet, nie verschluckt.
- **Datei-Ansicht:** Ressourcen (freie Tap-Dances, Macros, Combos, Key-Overrides, leere
  Layer) und alle QMK-Settings im Klartext.

![Einzelansicht mit Layer-Triggern](docs/screenshots/002-single-layer.png)

### Layout analysieren (deterministisch, ohne KI)

- **Erzeugungsgraph:** Für jedes Zeichen, jede Funktion und jeden Shortcut alle Wege
  dorthin – Layer-Zugang, Taste, Home-Row-Mod-Akkorde, Tap-Dance-Zustand, Macro, Combo,
  Tottaste + Space oder Tottasten-Komposition (`'` + `e` = `é`). Physisch unmögliche Wege
  (dieselbe Taste halten und tippen, derselbe Finger) werden verworfen.
- **Vollständigkeit:** Sind alle Zeichen einer deutschen und einer US-Tastatur, alle
  Funktionstasten und wichtige Shortcuts erreichbar – bequem, nur umständlich oder gar
  nicht? Mit Kosten, Anzahl der Wege und allen Alternativen.
- **Findings** mit Schweregrad und Hervorhebung der betroffenen Tasten: unerreichbare
  Layer, Same-Key- und Same-Finger-Konflikte mit Layer-Triggern, Tottasten auf dem
  Basis-Layer, Tap-Dance-Latenz, Doppelbelegungen, freie Ressourcen, problematische
  Keycodes (z. B. `KC_COPY` unter Linux).
- **Designregeln und Constraints:** Bewusste Entscheidungen werden in
  `config/constraints.yaml` festgehalten und nicht als Fehler gewertet; gesperrte Regeln
  (z. B. „keine Holds auf der inneren Spalte“) werden geprüft.
- **Kennzahlen** auf Basis von Häufigkeitsmodellen für Deutsch, Englisch und Shell/Code
  (mischbar per Regler, optional mit eigenen Texten und der eigenen Shell-History):
  Kosten pro Zeichen, Layer-Zugriffe und -Wechsel, Same-Finger-Bigramme,
  Handwechselrate, Last pro Finger.
- **Layer-Navigationsgraph:** Welcher Layer wird über welche Taste und Hand erreicht?

![Findings](docs/screenshots/003-findings.png)

![Vollständigkeit mit allen Wegen](docs/screenshots/004-analysis-completness.png)

### Echte Tippdaten auswerten (keybr.com)

- **Import des keybr-Exports** (auch große Dateien mit zehntausenden Sessions), sortiert,
  gefiltert und lokal gecacht.
- **Heatmap auf dem Keyboard:** ms pro Zeichen, Fehlerrate und Treffer pro Taste.
- **Verläufe** über die Zeit – Gesamt-WPM mit Layoutwechseln, ms nach Tastenart, Finger und
  ausgewählten Zeichen.
- **Schwachstellen-Ranking** nach Taste, Finger und Reihe.
- **Tap-Dance-Effekt vs. Finger-Effekt:** Sind Tap-Dance-Tasten langsamer, weil sie
  Tap-Dances sind, oder weil sie auf schwachen Fingern liegen? Partitur prüft das dreifach
  (Vergleich am gleichen Finger, Regression, Vergleich desselben Buchstabens vor und nach
  dem Umstieg) und beziffert den Effekt.

![Tippdaten](docs/screenshots/008-typingdata1.png)

### Personalisierte Optimierung mit KI

Grundsatz: **Die KI schlägt vor, das Tool rechnet nach.**

1. `partitur analyze` erzeugt ein Analyse-Bundle (`report.json` und eine kompakte
   `summary.md`) aus Konfiguration, Findings, Kennzahlen und keybr-Daten.
2. Der Slash-Command **`/optimize`** in Claude Code liest das Bundle und schreibt konkrete
   Änderungsvorschläge als JSON (`schemas/proposal.schema.json`) – unter Beachtung der
   gesperrten Constraints und freien Ressourcen.
3. Partitur **simuliert** jeden Vorschlag auf einer Kopie der Konfiguration und zeigt
   Vorher/Nachher: Tasten, Findings, Vollständigkeit und Kennzahlen-Delta. Ungültige
   Vorschläge (Konflikte, gesperrte Positionen, Regelverstöße) werden markiert.
4. Du entscheidest in der Oberfläche: annehmen oder ablehnen.
5. **Export:** Angenommene Vorschläge schreibt Partitur als neue `.vil` mit hochgezählter
   Version (Regeln wie im Cadence-`VERSIONING.md`: MAJOR/MINOR/PATCH, überschreibbar) und
   erzeugt dazu einen Changelog-Eintrag für das Layout-Repo. Alle nicht betroffenen Felder
   bleiben unverändert (inkl. `uid`, Settings und Feldreihenfolge); die neue Datei lädst du
   in Vial über *File → Load saved layout*.

![Vorschläge mit Vorher/Nachher](docs/screenshots/009-suggestions.png)

> **Hinweis zu den KI-Funktionen:** Partitur selbst enthält kein Sprachmodell und keinen
> API-Key; der Container hat keinen ausgehenden Netzwerkverkehr. Die Vorschläge erzeugt
> **[Claude Code](https://claude.com/claude-code)**, das im Hintergrund auf dem Rechner
> läuft. Dafür ist aktuell ein **Claude-Zugang** nötig (z. B. **Claude Pro**). Alle
> Analysen, Simulationen und Visualisierungen funktionieren auch ohne Claude.
> Eine Anbindung per API, z. B. über [openrouter.ai](https://openrouter.ai), ist in Planung.

<details>
<summary>Weitere Screenshots</summary>

| | |
|---|---|
| ![Kennzahlen](docs/screenshots/005-analysis-kpi.png) | ![Layer-Navigation](docs/screenshots/006-analysis-layer-navigation.png) |
| Kennzahlen je Häufigkeitsprofil | Layer-Navigationsgraph |
| ![Regeln](docs/screenshots/007-analysis-rules.png) | ![Datei](docs/screenshots/010-flles.png) |
| Designregeln und Constraints | Ressourcen und QMK-Settings |
| ![Tippdaten-Verläufe](docs/screenshots/008-typingdata2.png) | ![Tap-Dance-Analyse](docs/screenshots/008-typingdata3.png) |
| Verläufe über die Zeit | Schwachstellen und Tap-Dance-Effekt |

</details>

## Schnellstart

Voraussetzung: Docker mit Compose.

```bash
git clone https://github.com/one7two99/partitur.git
cd partitur

# Eingaben ablegen: Vial-Export (.vil) und keybr-Datenexport (typing-data.json)
mkdir -p data/input
cp ~/Downloads/Cadence-FerrisSweep_v1_12_3.vil data/input/
cp ~/Downloads/typing-data.json data/input/

docker compose up -d --build          # Oberfläche: http://127.0.0.1:8090
docker compose run --rm partitur check
docker compose run --rm partitur analyze
```

Die Oberfläche ist nur lokal erreichbar (`127.0.0.1`). Alle Daten bleiben im Ordner
`data/`, der nicht ins Repository gehört.

### Optimieren mit Claude Code

Im Projektordner Claude Code starten und den Slash-Command ausführen:

```
/optimize
/optimize ° und ² bequemer erreichbar machen
```

Neue Vorschläge erscheinen automatisch im Tab **Vorschläge**. Nachrechnen geht auch auf
der Kommandozeile: `docker compose run --rm partitur simulate P-001`.

### Kommandozeile

| Befehl | Zweck |
|---|---|
| `partitur check` | Konfiguration prüfen (Ressourcen, unbekannte Keycodes) |
| `partitur render [--layer N]` | Layer als Text-Raster |
| `partitur analyze [--mix 40/30/30]` | Analyse-Bundle schreiben (`data/analysis/`) |
| `partitur typing` | keybr: Schwachstellen und Tap-Dance-Effekt |
| `partitur keybr-stats --chars` | keybr-Kennzahlen pro Zeichen |
| `partitur simulate P-001` | Vorschlag nachrechnen |
| `partitur proposals` | Vorschläge und Status auflisten |
| `partitur export [--bump minor] [--dry-run]` | angenommene Vorschläge als neue `.vil` + Changelog (`data/export/`) |
| `partitur corpus-import` | eigene Texte/Shell-History als Häufigkeitsprofil (Opt-in, nur Zähler) |

### Exportierte Datei mit Vial-Parser prüfen

Vor dem Laden in Vial lässt sich prüfen, ob Vial jeden Keycode versteht. Das Skript lädt
dafür die Keycode-Module von [vial-gui](https://github.com/vial-kb/vial-gui) (GPL-2.0) in
einer festen Version nach `data/cache/vial-gui/` und dekodiert damit die Datei:

```bash
uv run --no-project --with simpleeval python scripts/vial_check.py data/export/<datei>.vil
```

## Datenschutz

- Alles läuft lokal; der Container läuft ohne Root-Rechte, mit schreibgeschütztem
  Dateisystem und ohne ausgehende Verbindungen.
- Eigene Texte und die Shell-History werden nur auf ausdrücklichen Aufruf verarbeitet;
  gespeichert werden ausschließlich Zeichen- und Bigramm-Zähler, nie Rohzeilen.

## Stand und Ausblick

- [x] Fundament: Parser, Keycode-Decoder, physisches Modell, Host-Layouts, Oberfläche, Docker
- [x] Analyse: Erzeugungsgraph, Vollständigkeit, Kosten, Findings, Constraints
- [x] Tippdaten und KI: keybr-Auswertung, Tap-Dance-Analyse, `/optimize`, Simulation
- [x] Export: angenommene Vorschläge als neue `.vil` mit Changelog
- [ ] KI-Anbindung per API (z. B. openrouter.ai) als Alternative zu Claude Code
- [ ] Weitere Keyboard-Profile (z. B. Corne)

## Mehr

- Entwicklung, Befehle und Konventionen: [`CLAUDE.md`](CLAUDE.md)
- Eingabeformate: [`docs/input-formats.md`](docs/input-formats.md)
- Entscheidungen und Annahmen: [`docs/decisions.md`](docs/decisions.md)
- Datenquellen und Lizenzen: [`docs/data-sources.md`](docs/data-sources.md)
- Logo: [`docs/logo/`](docs/logo/)

## Lizenz

[MIT](LICENSE)
