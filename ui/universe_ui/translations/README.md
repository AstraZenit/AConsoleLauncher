# Language packs

Universe currently translates its interface from `../translations_es.py`. The same data can live in a JSON pack in
this folder, one file per language, named after its BCP 47 code (`es-419.json`, `fr.json`, …). When a pack exists,
`language.py` loads it instead of the built-in table for that code, and adds its language to the picker.

## Pack format

```json
{
  "code": "es-419",
  "label": "Español (Latinoamérica)",
  "strings": {
    "Settings": "Configuración",
    "Library": "Biblioteca"
  },
  "patterns": [
    ["Version (.+)", "Versión {0}"],
    ["(\\d+) games", "{0} juegos"]
  ]
}
```

- `code`: the BCP 47 code saved in `ui-memory.json` under `language`.
- `label`: the language's name as the selector shows it.
- `strings`: exact English source text to translated text. Keys are the English strings as they appear in the UI.
- `patterns`: optional ordered regular expressions (`fullmatch`) and replacement templates. `{0}`, `{1}`, … receive
  the captured values; a pattern is only tried when no exact `strings` entry matches. The English month names of dates
  are still translated by `language.py`.

## Exporting the current Spanish table

```sh
tools/export-translations
```

writes `es-419.json` from `translations_es.py`. Without a JSON pack, the Python table remains the fallback, so the app
works the same before and after the export. `python -m json.tool es-419.json` checks the result; the pack must be
included in `[tool.setuptools.package-data]` (already `translations/*.json` in `ui/pyproject.toml`).
