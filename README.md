# laborkern

Shared building blocks for the lab evaluation apps of the geotechnical lab (Kornverteilung, Rahmenscherversuch, …):

- **App config** (`laborkern.app`): name, version, project file extension, standard, GitHub repository. Each app sets it once with `einrichten(App(...))`.
- **Translations** (`laborkern.i18n`): slugs with German and English catalogues. laborkern ships the texts of its own building blocks; apps register theirs with `kataloge_anmelden`.
- **Form sheets** (`laborkern.blatt`): page geometry in mm, text that fits, header with logo, test and sampling data.
- **Export** (`laborkern.export`, `laborkern.einbetten`): PDF and PNG with document properties, the project and results embedded, PDF/A-3b or PDF/A-4f.
- **Project files** (`laborkern.projekt`, `laborkern.sperre`): JSON project files, opening a project from an exported PDF/PNG, lock files that also work on network drives.
- **Tk GUI** (`laborkern.gui`): main window base class `DokumentFenster` (new/open/recent/save, lock, undo/redo, crash recovery, language switch, live preview, export), header tab `KopfdatenTab` (logo, test details, sheet language, export options; apps add their own options), widgets, styles, update check over GitHub releases with an optional token, control channel for MCP servers.

Identifiers and comments are German, like in the apps.

## Use in an app

```python
from pathlib import Path
from laborkern import App, einrichten
from laborkern.i18n import kataloge_anmelden

einrichten(App(name="Kornverteilung", kurz="kornverteilung", version="0.6.0", projekt_ext=".korn",
               norm="DIN EN ISO 17892-4", repo="dotfo15/kornverteilung", ordner=Path(__file__).parent))
```

In `pyproject.toml` of the app (uv):

```toml
dependencies = ["laborkern"]

[tool.uv.sources]
laborkern = { git = "https://github.com/dotfo15/laborkern", tag = "v0.1.0" }
# during development: laborkern = { path = "../laborkern", editable = true }
```

## Development

```
uv sync
uv run pytest
```

The PDF/A tests need [veraPDF](https://verapdf.org) on the `PATH` (or `VERAPDF`); without it they are skipped.
