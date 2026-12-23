# Local settings and previews

This foreground server uses the Python standard library. It syncs at launch and daily while running. A failed refresh keeps the last successful catalog for that account and retries in an hour. Local deployment never invokes SSH, sudo or systemd. It does not install a login item or boot service.

| Local task | Command |
| --- | --- |
| Start or restart | `python3 deploy.py` |
| Change the saved local account or token | `python3 deploy.py --switch-account` |
| Use another port and skip browser launch | `python3 deploy.py --port 8081 --no-open` |
| Try the offline sample without reading saved settings | `python3 deploy.py --sample` |
| See all options | `python3 deploy.py --help` |

Local settings are outside the checkout. On macOS the data folder is `~/Library/Application Support/Record Room/`. On Linux it is `$XDG_DATA_HOME/record-room/`, normally `~/.local/share/record-room/`. The local token is stored unencrypted in an owner-only `account.conf` (mode 0600). Each account has a separate catalog and cover cache. To forget the account, stop the server and remove `account.conf` from the data folder. Old caches remain until removed separately. For a temporary session without saved credentials, use the preview below.

## Try your own collection on the Mac

1. Sign in to [Discogs Developer settings](https://www.discogs.com/settings/developers) and copy your personal access token. Generate one if needed. Keep it out of chat, shell commands and project files.
2. Double-click **scripts/Preview Discogs.command** in Finder or run `python3 -B src/connect.py` in Terminal from this folder.
3. Paste the token at the hidden prompt and press Return. Confirm the printed username and collection count. Your browser opens on a temporary loopback address. The preview uses the token owner's own collection. If it is empty, add a release and try again.
4. Leave Terminal open while browsing. Press Control-C to stop the preview and remove its temporary catalog. This test saves no token and makes no changes to the Pi. Clear your clipboard after pasting.
