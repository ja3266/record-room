# Development

## Repository layout

| Path | Purpose |
| --- | --- |
| `deploy.py` | Local and remote command-line entry point |
| `src/` | Server, Discogs sync, account setup and CSV import |
| `src/site/` | Browser interface and offline sample |
| `infra/` | Pi runtime installer, native systemd units and Quadlet templates |
| `tests/` | Unit tests and deployment checks |
| `scripts/` | Mac preview shortcut |
| `docs/` | [Pi installation, migration and recovery](deployment.md) |

## Development

- Edit `src/site/index.html`, `src/site/style.css` and `src/site/app.js` for the mobile interface. Reload the page to see changes.
- `src/site/sample.json` contains ten example records with original placeholder sleeves. Keep real exports, cached covers and tokens out of Git.
- `src/server.py` serves the read-only website. `src/sync.py` retrieves catalog data and cover art.
- `src/connect.py` handles interactive account setup and local previews. `src/import_csv.py` supports offline imports.
- Run `python3 -m unittest -v` before committing. Tests use simulated API responses.
