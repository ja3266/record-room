# The Record Room

Turn your Discogs collection into a catalog guests can browse on their phones. Search by artist or album, pick a record at random, or find similar records already on your shelf. Guests can browse without signing in or changing your collection.

## Try it without an account

You need **Python 3.9 or newer** on macOS or Linux. The local app uses the Python standard library.

1. [Download the project ZIP](https://github.com/ja3266/record-room/archive/refs/heads/main.zip) or choose a [release](https://github.com/ja3266/record-room/releases).
2. Unzip it and open Terminal in the extracted folder.
3. Start the sample catalog.

```sh
python3 deploy.py --sample
```

Your browser opens at [127.0.0.1:8080](http://127.0.0.1:8080/). Try **Pick a record**. Leave Terminal open while browsing and press **Control-C** to stop.

## Browse your records

Copy your **personal access token** from [Discogs developer settings](https://www.discogs.com/settings/developers). Your collection needs at least one record. Stop the sample server, then run

```sh
python3 deploy.py
```

Paste the token at the hidden prompt and press Return. The app remembers your account and downloads artwork in the background. It stores the token unencrypted in an owner-only file. [Local settings and temporary previews](docs/local.md) explains where it lives and how to preview without saving it.

## Share on your home network

Local mode is visible only on your computer. To share the catalog, enable SSH on a Raspberry Pi and replace the example destination with your Pi’s user and hostname.

```sh
python3 deploy.py --target admin@raspberrypi.local
```

The Pi asks for its own token. Anyone who can reach the Pi on port 8080 can browse the catalog, even if your Discogs collection is private. Keep it on a trusted network. The Pi refreshes daily and can serve cached records and artwork offline.

[Pi setup and Podman Quadlets](docs/deployment.md) · [Development](docs/development.md) · [Releases](docs/releases.md)
