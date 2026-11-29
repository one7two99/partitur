<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/logo/partitur-logo-dark.svg">
    <img src="docs/logo/partitur-logo.svg" alt="Partitur" width="420">
  </picture>
</p>

# Partitur

Lokales Analyse-Dashboard für das Tastaturlayout [Cadence](https://github.com/one7two99/cadence)
auf dem Ferris Sweep (Vial). Zeigt alle Layer gleichzeitig, löst Tap-Dances, Macros und
Tottasten unter dem Host-Layout `us(intl)` auf und bindet keybr-Tippdaten ein.

```bash
# Eingaben ablegen
cp Cadence-FerrisSweep_v1_12_3.vil typing-data.json data/input/

docker compose up -d --build        # http://127.0.0.1:8090
docker compose run --rm partitur check
```

Entwicklung, Befehle und Konventionen: [`CLAUDE.md`](CLAUDE.md).
Eingabeformate: [`docs/input-formats.md`](docs/input-formats.md).
