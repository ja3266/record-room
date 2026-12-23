# The Record Room

Browse a Discogs collection from a phone or computer on your home network. Search by artist, album or year, filter by genre, or pick a random record to play. Open a record to see its pressing on Discogs.

The record view suggests up to four other albums from the full shelf, ranked by shared artist, styles and genres. Release years break ties. Duplicate pressings of the same album are skipped. The suggestions work offline and show why each album matched.

A Raspberry Pi serves the catalog and cached artwork locally. A separate daily sync keeps the last successful snapshot available when the internet goes down. Guests can browse the collection without signing in, and the app never controls audio playback.

[Deploy to a Raspberry Pi](docs/deployment.md) · [Preview your own collection](#try-your-own-collection-on-the-mac)

## Run locally

From the project directory on macOS or Linux with Python 3.9 or newer, run

    python3 deploy.py

The default target is always this computer. The first run prompts for your [Discogs personal access token](https://www.discogs.com/settings/developers) with input hidden. Record Room checks your identity and downloads a complete, nonempty collection before saving the account. Subsequent launches reuse that account. The website opens at [127.0.0.1:8080](http://127.0.0.1:8080/) and is available only on this computer. Leave the terminal open while using it. Press Control-C to stop.

This foreground server uses the Python standard library. It syncs at launch and daily while running. A failed refresh keeps the last successful catalog for that account and retries in an hour. Local deployment never invokes SSH, sudo or systemd. It does not install a login item or boot service.

| Local task | Command |
| --- | --- |
| Start or restart | `python3 deploy.py` |
| Change the saved local account or token | `python3 deploy.py --switch-account` |
| Use another port and skip browser launch | `python3 deploy.py --port 8081 --no-open` |
| Try the offline sample without reading saved settings | `python3 deploy.py --sample` |
| See all options | `python3 deploy.py --help` |

Local settings are outside the checkout. On macOS the data folder is `~/Library/Application Support/Record Room/`. On Linux it is `$XDG_DATA_HOME/record-room/`, normally `~/.local/share/record-room/`. The local token is stored unencrypted in an owner-only `account.conf` (mode 0600). Each account has a separate catalog and cover cache. To forget the account, stop the server and remove `account.conf` from the data folder. Old caches remain until removed separately. For a temporary session without saved credentials, use the preview below.

## Repository layout

| Path | Purpose |
| --- | --- |
| `deploy.py` | Local and remote command-line entry point |
| `src/` | Server, Discogs sync, account setup and CSV import |
| `src/site/` | Browser interface and offline sample |
| `infra/` | Pi runtime installer, native systemd units and Quadlet templates |
| `tests/` | Unit tests and deployment checks |
| `scripts/` | Mac preview shortcut |
| `docs/` | [Pi installation, migration and recovery](docs/deployment.md) |

## Development

- Edit `src/site/index.html`, `src/site/style.css` and `src/site/app.js` for the mobile interface. Reload the page to see changes.
- `src/site/sample.json` contains ten example records with original placeholder sleeves. Keep real exports, cached covers and tokens out of Git.
- `src/server.py` serves the read-only website. `src/sync.py` retrieves catalog data and cover art.
- `src/connect.py` handles interactive account setup and local previews. `src/import_csv.py` supports offline imports.
- Run `python3 -m unittest -v` before committing. Tests use simulated API responses.

## Try your own collection on the Mac

1. Sign in to [Discogs Developer settings](https://www.discogs.com/settings/developers) and copy your personal access token. Generate one if needed. Keep it out of chat, shell commands and project files.
2. Double-click **scripts/Preview Discogs.command** in Finder or run `python3 -B src/connect.py` in Terminal from this folder.
3. Paste the token at the hidden prompt and press Return. Confirm the printed username and collection count. Your browser opens on a temporary loopback address. The preview uses the token owner's own collection. If it is empty, add a release and try again.
4. Leave Terminal open while browsing. Press Control-C to stop the preview and remove its temporary catalog. This test saves no token and makes no changes to the Pi. Clear your clipboard after pasting.
