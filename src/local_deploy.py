"""Foreground deployment for the current computer, independent of SSH and systemd."""
import getpass
import json
import os
from pathlib import Path
import sys
import threading
from urllib.error import HTTPError
import webbrowser
from wsgiref.simple_server import make_server

import connect
import server
import sync


def data_dir():
    if sys.platform == 'darwin':
        return Path.home()/'Library'/'Application Support'/'Record Room'
    base = Path(os.environ.get('XDG_DATA_HOME', ''))
    return (base if base.is_absolute() else Path.home()/'.local'/'share')/'record-room'


def read_account(config):
    try:
        data = json.loads(config.read_bytes())
        user, token = data['user'], data['token']
        if not isinstance(user, str) or not user or '/' in user or not isinstance(token, str) or not token:
            raise ValueError
        return user, token
    except (KeyError, TypeError, ValueError) as exc:
        raise SystemExit('Invalid saved account. Run python3 deploy.py --switch-account to reconnect.') from exc


def new_account(config):
    print('Copy your Discogs personal token from https://www.discogs.com/settings/developers')
    print(f'This computer will save it in {config} (owner-only, unencrypted).', flush=True)
    try:
        token = connect.read_token()
        user = connect.account(token)
    except getpass.GetPassWarning:
        raise SystemExit('Cannot hide input. Run this in Terminal.')
    except HTTPError as exc:
        raise SystemExit(f'Discogs account check failed (HTTP {exc.code}). Saved settings unchanged.')
    except (KeyError, TypeError):
        raise SystemExit('Discogs did not return a valid identity. Saved settings unchanged.')
    if config.exists() and input(f'Switch the local collection to {user}? [y/N] ').strip().lower() not in ('y', 'yes'):
        raise SystemExit('Cancelled. Saved settings unchanged.')
    return user, token


def prepare(root, switch):
    config = root/'account.conf'
    setup = switch or not config.exists()
    user, token = new_account(config) if setup else read_account(config)
    print(f'Loading the local collection for {user}…', flush=True)
    # Only reuse a snapshot belonging to an already validated account.
    state = root/('collection-' + user)
    try:
        records, images = sync.collect(user, token)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        if setup or not (state/'collection.json').is_file():
            reason = f'HTTP {exc.code}' if isinstance(exc, HTTPError) else type(exc).__name__
            raise SystemExit(f'Could not load a complete, nonempty Discogs collection ({reason}). '
                             'Check your token and connection. Saved settings unchanged.')
        print('Sync unavailable. Serving the last saved catalog. Use --switch-account to replace a token.')
        return state, user, token, None
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    state.mkdir(mode=0o700, exist_ok=True)
    sync.save_list(state, records, pending=True)
    if setup:
        connect.replace_private(config, json.dumps(dict(user=user, token=token)).encode())
    return state, user, token, (records, images)


def refresh(state, user, token, initial, stop):
    """Fill in covers, then refresh daily while the local process remains open."""
    delay = 24*3600 if initial else 3600
    if initial:
        sync.cache_covers(state, *initial, stop)
    while not stop.wait(delay):
        try:
            records, images = sync.collect(user, token)
            if stop.is_set():
                return
            sync.save_list(state, records, pending=True)
            sync.cache_covers(state, records, images, stop)
            delay = 24*3600
        except (OSError, ValueError, KeyError, TypeError):
            print('Catalog refresh failed. Retrying in an hour.', file=sys.stderr)
            delay = 3600


def serve(*, port, switch, sample, open_browser):
    # Bind first so an occupied port never changes account settings.
    with make_server('127.0.0.1', port, None) as http:
        stop = threading.Event()
        if sample:
            http.set_app(server.make_app(server.site, private=True))
            print('Using the offline sample collection.')
        else:
            state, user, token, initial = prepare(data_dir(), switch)
            http.set_app(server.make_app(state, private=True))
            worker = threading.Thread(target=refresh, args=(state, user, token, initial, stop), daemon=True)
            worker.start()
        url = f'http://127.0.0.1:{http.server_port}/'
        print(f'Record Room on this computer • {url} • Control-C to stop', flush=True)
        try:
            if open_browser:
                webbrowser.open(url)
            http.serve_forever()
        except KeyboardInterrupt:
            print('\nStopped.')
        finally:
            stop.set()
