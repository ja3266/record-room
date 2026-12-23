# The Record Room

Browse a Discogs collection from a phone or computer on your home network. Search by artist, album or year, filter by genre, or pick a random record to play. Open a record to see its pressing on Discogs.

The record view suggests up to four other albums from the full shelf, ranked by shared artist, styles and genres. Release years break ties. Duplicate pressings of the same album are skipped. The suggestions work offline and show why each album matched.

A Raspberry Pi serves the catalog and cached artwork locally. A separate daily sync keeps the last successful snapshot available when the internet goes down. Guests can browse the collection without signing in, and the app never controls audio playback.

[Deploy to a Raspberry Pi](#deploy-to-a-raspberry-pi) · [Preview your own collection](#try-your-own-collection-on-the-mac)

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

## Development

- Edit `site/index.html`, `site/style.css` and `site/app.js` for the mobile interface. Reload the page to see changes.
- `site/sample.json` contains ten example records with original placeholder sleeves. Keep real exports, cached covers and tokens out of Git.
- `server.py` serves the read-only website. `sync.py` retrieves catalog data and cover art.
- `connect.py` handles interactive account setup and local previews. `import_csv.py` supports offline imports.
- Run `python3 -m unittest -v` before committing. Tests use simulated API responses.

## Try your own collection on the Mac

1. Sign in to [Discogs Developer settings](https://www.discogs.com/settings/developers) and copy your personal access token. Generate one if needed. Keep it out of chat, shell commands and project files.
2. Double-click **Preview Discogs.command** in Finder or run `python3 -B connect.py` in Terminal from this folder.
3. Paste the token at the hidden prompt and press Return. Confirm the printed username and collection count. Your browser opens on a temporary loopback address. The preview uses the token owner's own collection. If it is empty, add a release and try again.
4. Leave Terminal open while browsing. Press Control-C to stop the preview and remove its temporary catalog. This test saves no token and makes no changes to the Pi. Clear your clipboard after pasting.

## Deploy to a Raspberry Pi

For containers, see [Podman Quadlets on the Pi](#podman-quadlets-on-the-pi). Always name the SSH destination for a remote deployment. Replace the example with your Pi’s user and hostname. The Pi prompts for its own token, separate from your saved local account.

    python3 deploy.py --target admin@raspberrypi.local

The shorter form `python3 deploy.py admin@raspberrypi.local` also works. No target is remembered for future commands.

The Pi needs Raspberry Pi OS, SSH, a user with sudo, and internet access for the initial installation. Use a trusted home network. Everyone who can reach the Pi on port 8080 can browse the collection, even if the Discogs account is private. Keep it off the public internet.

1. Have the collection owner copy their [Discogs personal access token](https://www.discogs.com/settings/developers). Use a nonempty collection. An application consumer key will not work.
2. Run the command above. Verify the Pi's SSH fingerprint on the first connection and enter the Pi password if SSH or sudo requests it.
3. On a fresh Pi, paste the token **only** at the hidden Discogs prompt and press Return. Setup detects the username and publishes that account's collection. No web form, username entry or separate SSH session is needed.
4. The browser opens after both the Pi and your computer have checked the catalog. Verify the account name in Terminal and the record count on the site before gifting. Cover art fills in while the catalog is usable.

The deployment script transfers only the required application files from this working directory, including local edits. It excludes Git history, sample records, credentials and caches. The token stays on the Pi in root-owned `/etc/record-room.conf` with mode 0600. The guest site does not receive it. Never pass a token in a command or commit it to Git.

### Podman Quadlets on the Pi

Keep using `python3 deploy.py` for local development. On a Pi, choose the runtime explicitly the first time. Omitting `--runtime` keeps the installed runtime and selects native systemd on a fresh Pi.

**Preflight** is optional. It installs required packages, creates the unprivileged service account if missing, and builds and tests a local image. It runs the Pi's [Quadlet generator](https://docs.podman.io/en/v5.4.2/markdown/podman-systemd.unit.5.html) in isolation. It leaves the website, timer, catalog and credentials alone. Allow internet access for APT, Docker Hub and the Debian packages inside the image.

    python3 deploy.py --target admin@raspberrypi.local --runtime quadlet --check

**Install or migrate** with the following command. On a fresh device enter the Discogs token at the hidden prompt. For existing accounts the same credentials, cached covers and catalog are reused.

    python3 deploy.py --target admin@raspberrypi.local --runtime quadlet

**Update** with the usual command. The installer detects the installed Quadlet and rebuilds the local image. To return to native services, use the second command instead.

    python3 deploy.py --target admin@raspberrypi.local
    python3 deploy.py --target admin@raspberrypi.local --runtime native

The installer targets Raspberry Pi OS Trixie with cgroup v2 and Podman 5.4. It selects linux/arm/v7 on armhf, linux/arm64 on arm64 and linux/amd64 on amd64. A build or generator failure stops deployment before switching services. During activation the installer backs up app files and service definitions. It attempts to restore them if systemd startup or the local website check fails. This rollback covers service activation, not subsequent account setup or LAN connectivity. Returning to native services leaves Podman and local images installed.

- The system-wide Quadlets live in `/etc/containers/systemd/`. Podman runs under the system manager. Both application processes use the numeric UID and GID of the host's `record-room` user, with read-only root filesystems and all capabilities dropped.
- `record-room.service` publishes TCP 8080, mounts `/var/lib/record-room` read-only and has no Discogs credentials.
- The existing `record-room-sync.timer` triggers `record-room-sync.service` as a one-shot container. Only this container gets `/etc/record-room.conf` as its environment file and a writable catalog mount. Host-side account setup and CSV import remain available.
- Both units reference the same locally tagged image and set `Pull=never`. Keep that image on disk. The Pi can serve cached data at boot without contacting a registry. Updates are manual and old image tags may consume storage.
- The web unit starts through the Quadlet's Install section. On the Pi, check the generated paths and running container using the following commands. The sync container exits after each run.

    systemctl show record-room.service record-room-sync.service -p FragmentPath
    systemctl list-timers record-room-sync.timer
    sudo podman ps
    sudo podman images localhost/record-room

### Updates and other recipients

| Task | Run from this folder |
| --- | --- |
| Update software and keep the Pi account | `python3 deploy.py --target admin@raspberrypi.local` |
| Target another Pi | `python3 deploy.py --target admin@musicroom.local` |
| Use an IPv4 address if mDNS fails | `python3 deploy.py --target admin@192.168.1.50` |
| Replace the Pi account or rotate a token | `python3 deploy.py --target admin@raspberrypi.local --switch-account` |
| Configure a different Pi without opening a browser | `python3 deploy.py --target admin@musicroom.local --switch-account --no-open` |

When replacing a collection, verify the detected username and type **y**. A rejected token, empty collection or declined switch leaves the existing account and catalog intact. The previous list can remain visible during setup, and old cover files can remain cached on the Pi. Switch on your trusted network before handing the Pi over. If two Pis are on the same network, give each a unique hostname or use its IP address.

A normal update keeps the existing collection and sync settings, including manual CSV mode. The installer restarts the Record Room website and resumes any active sync. Raspotify and ALSA stay on the host and neither container needs access to audio devices. The daily timer runs around 4 a.m. and catches missed runs. Failed list downloads retry hourly. All collection folders and formats are included.

### Troubleshooting

If deployment fails, rerun the same command with its explicit SSH target after resolving the issue. For SSH errors check the target and credentials. For a local success followed by a failed LAN check, try the Pi's IPv4 address and check Wi-Fi client isolation. Check service logs on the Pi with the following commands.

    sudo journalctl -u record-room.service -n 30 --no-pager
    sudo journalctl -u record-room-sync.service -n 30 --no-pager

## One-time CSV alternative

Export Collection from https://www.discogs.com/users/export and unzip the CSV. From the Mac, substitute the actual filename.

    scp ~/Downloads/collection.csv admin@raspberrypi:~/collection.csv

From the extracted project folder on the Pi run

    sudo ./install.sh --csv
    sudo -u record-room env STATE_DIRECTORY=/var/lib/record-room /usr/bin/python3 /opt/record-room/import_csv.py /dev/stdin < ~/collection.csv

Repeat the transfer and import for changes. CSV mode uses graphic sleeves unless covers were already cached. The genre menu hides when there are no genres. Only the selected catalog fields are served. Keep the original export private. Use `python3 deploy.py --target admin@raspberrypi.local --switch-account` from the Mac to resume daily sync.

## Verify before gifting

    systemctl is-enabled record-room.service  # Native reports enabled, Quadlet reports generated
    systemctl is-active record-room.service
    curl -fsS http://127.0.0.1:8080/collection.json | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["records"]))'

Open http://raspberrypi.local:8080/ on a phone on the same network. Check the count against Discogs, search a known artist and tap Pick a record. Bookmark it. If the hostname fails, try the Pi's current IPv4 address from hostname -I with :8080 appended. If only the IP works, check mDNS support on the client and network.

To test recovery while nobody is browsing, run

    sudo systemctl kill --signal=SIGKILL --kill-who=main record-room.service
    sleep 7
    systemctl is-active record-room.service

At the next convenient cold boot, verify the bookmark works without SSH. With the router running but internet disconnected, the cached catalog should still load. External Discogs links require internet.
