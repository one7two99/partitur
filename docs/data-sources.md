# Data sources and licenses

All tables in `profiles/frequencies/` contain only **aggregated counts** (characters and
the 5,000 most frequent bigrams), no texts. Generated with
`uv run python scripts/gen_frequencies.py [de] [en] [shell]` (as of 2026-11-29). The exact
article revisions are listed in the `sources` field of each JSON file.

| Profile | Source | License | Size |
|---|---|---|---|
| `de` | German Wikipedia, 30 fixed articles (Tastatur, Deutschland, Musik, Linux, Kaffee, Fußball, Goethe, Python …), plain text via the MediaWiki API | CC BY-SA 4.0 | ~2.06 million characters |
| `en` | English Wikipedia, 30 corresponding articles | CC BY-SA 4.0 | ~1.78 million characters |
| `shell` | 60 %: command examples from [tldr-pages](https://github.com/tldr-pages/tldr) (`pages/common`, `pages/linux`, branch `main`) | CC BY 4.0 | ~45,000 commands |
|  | 40 %: CPython `v3.12.8` – `argparse`, `subprocess`, `shutil`, `json/encoder`, `logging`, `pathlib`, `textwrap`, `configparser`, `csv`, `dataclasses`, GitHub workflow and pre-commit YAML | PSF-2.0 | 13 files |

Attribution: Wikipedia authors (CC BY-SA 4.0); tldr-pages contributors (CC BY 4.0); Python
Software Foundation (PSF License 2.0).

## Preprocessing

- Typographic characters are mapped to what you actually type: `„“”«»` → `"`, `‚‘’` → `'`,
  `–—−` → `-`, `…` → `...`, non-breaking spaces → Space.
- Wikipedia: section headings removed, paragraph break = one line break (Enter).
- tldr: placeholders `{{…}}` are replaced by their content; the option notation
  `[-r|--recursive]` becomes the short option `-r`. Every command ends with Enter.
- Code: leading indentation removed (the editor produces it), blank lines removed.

## Limitations

- **Gutenberg** (originally planned) was unreachable at generation time (HTTP 503).
  Wikipedia is factual prose: little direct speech, few apostrophes (English 1.1 ‰), no
  e-mail or chat language.
- **Shell** underestimates variables (`$` 0.3 ‰) and `~`, because tldr examples rarely use
  variables. Cisco CLI is not included (no openly licensed corpus).
- For more accurate values: your own texts (`data/corpus/*.txt`) and your own shell history
  (`data/corpus/shell_history`, opt-in, aggregated counts only), imported with `partitur corpus-import`.

## Further references

- Host layouts: xkeyboard-config (MIT-style license) and the X11 Compose table
  `en_US.UTF-8`, evaluated with `scripts/gen_host_profiles.py`.
- QMK settings IDs: content cross-checked against vial-gui `qmk_settings.json` (GPL-2.0),
  own wording in `profiles/vial/qmk_settings.yaml`.
- Sweep geometry: vial-qmk `keyboards/ferris/sweep/keymaps/vial/vial.json` (GPL-2.0),
  coordinates only.
