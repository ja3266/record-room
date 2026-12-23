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

## Picker checks

Run `node --test tests/picker.cjs` with Node 20 or newer, Playwright and its Chromium browser installed. Set `BROWSER_CHANNEL=chrome` to use an installed copy of Chrome. These optional tests intercept browser requests locally and use synthetic acceleration events. The app itself has no Playwright dependency.

To check the sensor on a phone, open the catalog over HTTPS, enable **Shake to pick** and allow motion access if prompted. Filter to a style with multiple results. A single bump should do nothing. A short back-and-forth shake should pick one match. After a few seconds, shake again to get a different pick. Turn the switch off and confirm that only tapping the record icon starts a spin.
