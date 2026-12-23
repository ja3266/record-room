"""Interactive Discogs setup. The guest website has no setup endpoints."""
import argparse
import getpass
import json
import time
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
from urllib.error import HTTPError
import warnings
import webbrowser
from wsgiref.simple_server import make_server

import sync


def read_token():
    if not sys.stdin.isatty():
        raise ValueError('Open this in an interactive terminal to enter the token.')
    with warnings.catch_warnings():
        warnings.simplefilter('error', getpass.GetPassWarning)
        token = getpass.getpass('Discogs personal token (hidden): ').strip()
    if not re.fullmatch(r'[A-Za-z0-9._~-]+', token):
        raise ValueError('Paste just the personal token from Discogs developer settings.')
    return token


def account(token):
    user = sync.fetch('https://api.discogs.com/oauth/identity', True, token)['username']
    if not isinstance(user, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+', user):
        raise ValueError('Discogs returned an unexpected username.')
    return user


def write_config(path, user, token):
    replace_private(path, f'DISCOGS_USER={user}\nDISCOGS_TOKEN={token}\n'.encode())


def replace_private(path, data):
    # The new file is private from creation, including on first installation.
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='wb', delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


CONFIG = Path('/etc/record-room.conf')
CATALOG = Path('/var/lib/record-room/collection.json')
TIMER = 'record-room-sync.timer'
SERVICE = 'record-room-sync.service'


def systemctl(*args):
    subprocess.run(['systemctl', *args], check=True)


def configure_pi(user, token, records, images):
    # Publish the exact list just validated, without asking Discogs for every page twice.
    previous = CONFIG.read_bytes() if CONFIG.exists() else None
    active = subprocess.run(['systemctl', 'is-active', '--quiet', TIMER]).returncode == 0
    enabled = subprocess.run(['systemctl', 'is-enabled', '--quiet', TIMER]).returncode == 0
    systemctl('stop', TIMER, SERVICE)
    before = CATALOG.stat() if CATALOG.exists() else None
    try:
        subprocess.run(['runuser', '-u', 'record-room', '--', '/usr/bin/python3',
                        '/opt/record-room/sync.py', '--stage'], check=True,
                       input=json.dumps(dict(user=user, records=records, images=images)).encode())
        write_config(CONFIG, user, token)
        systemctl('enable', '--now', TIMER)
        systemctl('start', '--no-block', SERVICE)
        systemctl('is-active', '--quiet', TIMER)
        for _ in range(30):
            if CATALOG.exists() and (not before or CATALOG.stat().st_mtime_ns != before.st_mtime_ns
                                     or not os.path.samestat(CATALOG.stat(), before)):
                break
            time.sleep(1)
        else:
            raise TimeoutError('Initial catalog was not published')
    except (OSError, subprocess.CalledProcessError, KeyboardInterrupt):
        systemctl('stop', TIMER, SERVICE)
        if previous is None:
            CONFIG.unlink(missing_ok=True)
        else:
            replace_private(CONFIG, previous)
        subprocess.run(['runuser', '-u', 'record-room', '--', 'rm', '-f',
                        '/var/lib/record-room/initial.json'], check=True)
        if not enabled:
            systemctl('disable', TIMER)
        if active:
            systemctl('start', TIMER)
        raise
    print('Catalog published. Artwork will fill in automatically.')


def preview(records, images):
    from server import make_app
    stop = threading.Event()
    with tempfile.TemporaryDirectory(prefix='record-room-') as temp:
        state = Path(temp)
        sync.save_list(state, records, pending=True)
        with make_server('127.0.0.1', 0, make_app(state, private=True)) as http:
            url = f'http://127.0.0.1:{http.server_port}/'
            print(f'Private preview on this Mac at {url}', flush=True)
            print('Leave this window open. Press Control-C to stop and clear the temporary catalog.')
            worker = threading.Thread(target=sync.cache_covers, args=(state, records, images, stop))
            worker.start()
            try:
                webbrowser.open(url)
                http.serve_forever()
            finally:
                stop.set()
                worker.join()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--pi', action='store_true', help='Save credentials on the Pi and activate daily sync')
    args = parser.parse_args()
    if args.pi and os.geteuid() != 0:
        raise ValueError('Run sudo /usr/bin/python3 /opt/record-room/connect.py --pi on the Pi.')
    print('The Record Room  /  ' + ('Pi setup' if args.pi else 'Mac preview • token stays in memory'))
    print('https://www.discogs.com/settings/developers')
    if args.pi:
        print('This shares the collection with everyone on the local network, even if private on Discogs.')
    token = read_token()
    user = account(token)
    print(f'Connected to {user}. Checking the collection…', flush=True)
    records, images = sync.collect(user, token, allow_empty=True)
    print(f'{user} has {len(records)} collection items.')
    if not records:
        if args.pi:
            sys.exit('Empty collection. Add a release and try again. No account settings changed.')
        print('Add a release to this Discogs collection and try again. No settings changed.')
        return
    if args.pi:
        if CONFIG.exists() or CATALOG.exists():
            if input(f'Replace the current account with {user}? [y/N] ').lower().strip() not in ('y','yes'):
                sys.exit('Cancelled. Existing account preserved.')
        configure_pi(user, token, records, images)
    else:
        del token
        preview(records, images)


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        if '--pi' in sys.argv:
            sys.exit('\nClosed.')
        print('\nClosed.')
    except HTTPError as e:
        msg = {401: 'Check your personal token.', 403: 'Check the account and collection permissions.',
               429: 'Wait a few minutes before trying again.'}.get(e.code, 'Try again later.')
        sys.exit(f'Discogs returned HTTP {e.code}. {msg}')
    except getpass.GetPassWarning:
        sys.exit('Cannot hide input. Run this from Terminal.')
    except (ValueError, KeyError, TypeError):
        sys.exit('Check that you pasted only the personal token and that the collection finished loading. Try again.')
    except TimeoutError:
        sys.exit('Timed out. Check the network and sudo journalctl -u record-room-sync.service.')
    except (OSError, subprocess.CalledProcessError) as e:
        sys.exit(f'Setup failed ({type(e).__name__}). Check connectivity, the collection and service status.')
