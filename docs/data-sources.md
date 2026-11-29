# Datenquellen und Lizenzen

Alle Tabellen in `profiles/frequencies/` enthalten nur **aggregierte Zähler** (Zeichen und
die 5.000 häufigsten Bigramme), keine Texte. Erzeugt mit
`uv run python scripts/gen_frequencies.py [de] [en] [shell]` (Stand 2026-11-29). Die genauen
Artikel-Revisionen stehen im Feld `sources` der jeweiligen JSON-Datei.

| Profil | Quelle | Lizenz | Umfang |
|---|---|---|---|
| `de` | Deutschsprachige Wikipedia, 30 feste Artikel (Tastatur, Deutschland, Musik, Linux, Kaffee, Fußball, Goethe, Python …), Klartext über die MediaWiki-API | CC BY-SA 4.0 | ~2,06 Mio. Zeichen |
| `en` | Englischsprachige Wikipedia, 30 entsprechende Artikel | CC BY-SA 4.0 | ~1,78 Mio. Zeichen |
| `shell` | 60 %: Befehlsbeispiele aus [tldr-pages](https://github.com/tldr-pages/tldr) (`pages/common`, `pages/linux`, Branch `main`) | CC BY 4.0 | ~45.000 Befehle |
|  | 40 %: CPython `v3.12.8` – `argparse`, `subprocess`, `shutil`, `json/encoder`, `logging`, `pathlib`, `textwrap`, `configparser`, `csv`, `dataclasses`, GitHub-Workflow- und Pre-commit-YAML | PSF-2.0 | 13 Dateien |

Namensnennung: Wikipedia-Autorinnen und -Autoren (CC BY-SA 4.0); tldr-pages contributors
(CC BY 4.0); Python Software Foundation (PSF License 2.0).

## Aufbereitung

- Typografische Zeichen werden auf das abgebildet, was man tippt: `„“”«»` → `"`, `‚‘’` → `'`,
  `–—−` → `-`, `…` → `...`, geschützte Leerzeichen → Space.
- Wikipedia: Abschnittsüberschriften entfernt, Absatzwechsel = ein Zeilenumbruch (Enter).
- tldr: Platzhalter `{{…}}` werden durch ihren Inhalt ersetzt; die Optionsschreibweise
  `[-r|--recursive]` wird zur Kurzoption `-r`. Jeder Befehl endet mit Enter.
- Code: führende Einrückung entfernt (die erzeugt der Editor), Leerzeilen entfernt.

## Grenzen

- **Gutenberg** (ursprünglich geplant) war beim Erzeugen nicht erreichbar (HTTP 503).
  Wikipedia ist sachlicher Fließtext: wenig wörtliche Rede, wenige Apostrophe
  (Englisch 1,1 ‰), keine E-Mail- oder Chat-Sprache.
- **Shell** unterschätzt Variablen (`$` 0,3 ‰) und `~`, weil tldr-Beispiele selten Variablen
  nutzen. Cisco-CLI ist nicht enthalten (kein offen lizenzierter Korpus).
- Für genauere Werte: eigene Texte (`data/corpus/*.txt`) und die eigene Shell-History
  (`data/corpus/shell_history`, Opt-in, nur aggregierte Zähler) – folgt in Phase 3.

## Weitere Referenzen

- Host-Layouts: xkeyboard-config (MIT-artige Lizenz) und die X11-Compose-Tabelle
  `en_US.UTF-8`, ausgewertet mit `scripts/gen_host_profiles.py`.
- QMK-Settings-IDs: inhaltlich abgeglichen mit vial-gui `qmk_settings.json` (GPL-2.0),
  eigene Formulierung in `profiles/vial/qmk_settings.yaml`.
- Sweep-Geometrie: vial-qmk `keyboards/ferris/sweep/keymaps/vial/vial.json` (GPL-2.0),
  nur Koordinaten übernommen.
