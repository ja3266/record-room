# The Record Room

Browse a Discogs collection from a phone or computer on your home network. Search by artist, album or year, filter by genre, or pick a random record to play. Open a record to see its pressing on Discogs.

The record view suggests up to four other albums from the full shelf, ranked by shared artist, styles and genres. Release years break ties. Duplicate pressings of the same album are skipped. The suggestions work offline and show why each album matched.

A Raspberry Pi serves the catalog and cached artwork locally. A separate daily sync keeps the last successful snapshot available when the internet goes down. Guests can browse the collection without signing in, and the app never controls audio playback.

## Quick start

Use Python 3.9 or newer. The local demo and tests use only the Python standard library.

    python3 -m unittest -v
    python3 server.py

Open [the sample catalog](http://127.0.0.1:8080/) on the same computer. Press Control-C to stop. No Discogs account is required for the sample.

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

## Install on Raspberry Pi OS

Use a trusted home network. Anyone who can reach port 8080 can browse the catalog. Avoid router port forwarding. Guest Wi-Fi isolation can block access.

From a Git checkout on the same LAN, transfer the committed version with the commands below. Replace `admin@raspberrypi` with your SSH destination if different. If you downloaded a source archive, extract it and copy the extracted folder to `~/record-room` on the Pi instead.

    git archive --format=tar HEAD | ssh admin@raspberrypi 'mkdir -p ~/record-room && tar -xf - -C ~/record-room'
    ssh admin@raspberrypi

On the Pi run

    cd ~/record-room
    sudo sh install.sh
    sudo /usr/bin/python3 /opt/record-room/connect.py --pi

The installer puts the web service on port 8080. The last command connects Discogs and turns on automatic sync. The sample catalog is excluded from the Pi site. For CSV only, skip the last command.

## Automatic updates and switching accounts

Paste the personal token at the hidden prompt in your SSH terminal. The setup checks the token owner's identity and reads the collection before asking to publish it. Confirm the username and item count before typing **y**. Anyone who can reach this web service will see the catalog, even if the account is private. The Pi stores the token in /etc/record-room.conf with root-only file permissions. Only the sync service receives it. No token goes in a web form.

To switch accounts, run the same command again with the new owner's token. A rejected token, empty collection or cancellation leaves the existing configuration alone.

    sudo /usr/bin/python3 /opt/record-room/connect.py --pi
    sudo journalctl -u record-room-sync.service -n 20 --no-pager

The previous collection stays visible until the new list downloads successfully. Check the new list before handing over the device. Cached cover images can remain on disk after switching. For the cleanest handoff, test on the Mac and configure only the recipient's account on the Pi.

Allow about a minute for the list, then about 10–15 minutes for 300 cover images. Artwork fills in automatically. Missing covers use a graphic sleeve. The timer runs daily around 4 a.m. and catches missed runs. Failed list downloads retry hourly. The previous nonempty catalog survives failed or partial refreshes. All collection folders and formats are included. Cached covers persist under /var/lib/record-room/covers.

## One-time CSV alternative

Export Collection from https://www.discogs.com/users/export and unzip the CSV. From the Mac, substitute the actual filename.

    scp ~/Downloads/collection.csv admin@raspberrypi:~/collection.csv

On the Pi run

    sudo systemctl disable --now record-room-sync.timer
    sudo systemctl stop record-room-sync.service
    sudo -u record-room env STATE_DIRECTORY=/var/lib/record-room /usr/bin/python3 /opt/record-room/import_csv.py /dev/stdin < ~/collection.csv

Repeat the transfer and import for changes. CSV mode uses graphic sleeves unless covers were already cached. The genre menu hides when there are no genres. Only the selected catalog fields are served. Keep the original export private. Run the Pi connection command to resume daily sync.

## Verify before gifting

    systemctl is-enabled record-room.service
    systemctl is-active record-room.service
    curl -fsS http://127.0.0.1:8080/collection.json | python3 -c 'import json,sys; print(len(json.load(sys.stdin)["records"]))'

Open http://raspberrypi.local:8080/ on a phone on the same network. Check the count against Discogs, search a known artist and tap Pick a record. Bookmark it. If the hostname fails, try the Pi's current IPv4 address from hostname -I with :8080 appended. If only the IP works, check mDNS support on the client and network.

To test recovery while nobody is browsing, run

    sudo systemctl kill --signal=SIGKILL --kill-who=main record-room.service
    sleep 7
    systemctl is-active record-room.service

At the next convenient cold boot, verify the bookmark works without SSH. With the router running but internet disconnected, the cached catalog should still load. External Discogs links require internet.

## Deploy an update

Transfer the new commit using the same archive command and run `sudo sh install.sh` from `~/record-room` on the Pi. Existing account settings and catalog data are preserved. The installer restarts the web service. You only need to run the connection command again to change credentials.
