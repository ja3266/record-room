"""Deploy a working tree over SSH. Only the Pi prompts for the Discogs token."""
import argparse
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
from urllib.request import ProxyHandler, build_opener
import webbrowser

HERE = Path(__file__).resolve().parent
FILES = (
    'install.sh', 'server.py', 'connect.py', 'sync.py', 'import_csv.py',
    'site/index.html', 'site/style.css', 'site/app.js',
    'record-room.service', 'record-room-sync.service', 'record-room-sync.timer',
)


def package(root):
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode='w:gz') as archive:
        for name in FILES:
            path = root/name
            if not path.is_file() or path.is_symlink():
                raise ValueError(f'Missing or invalid deployment file: {name}')
            archive.add(path, arcname=name, recursive=False)
    return payload.getvalue()


def destination(value):
    if not re.fullmatch(r'(?:[A-Za-z0-9_][A-Za-z0-9_.-]*@)?[A-Za-z0-9][A-Za-z0-9.-]*', value):
        raise argparse.ArgumentTypeError('Use [user@]hostname or [user@]IPv4 address.')
    return value


def install(target, switch, payload):
    # Share one SSH authentication between upload and the interactive sudo session.
    with tempfile.TemporaryDirectory(prefix='rr-', dir='/tmp') as temp:
        ssh = ['ssh', '-S', temp+'/ssh', '-o', 'ConnectTimeout=12']
        stage = None
        try:
            result = subprocess.run(
                ssh + ['-T', '-o', 'ControlMaster=auto', '-o', 'ControlPersist=60',
                       target, 'set -eu; d=$(mktemp -d /tmp/record-room.XXXXXXXXXX); '
                       'tar -xzf - -C "$d" || { rm -rf -- "$d"; exit 1; }; echo "$d"'],
                input=payload, stdout=subprocess.PIPE, check=True)
            path = result.stdout.decode().strip().splitlines()[-1:]
            if not path or not re.fullmatch('/tmp/record-room[.][a-zA-Z0-9]{10}', path[0]):
                raise ValueError('Unexpected staging path from the Pi. Installation stopped.')
            stage = path[0]
            command = f'cd {stage} && sudo /bin/sh ./install.sh'
            if switch:
                command += ' --switch-account'
            subprocess.run(ssh + ['-t', target, command], check=True)
        finally:
            if stage:
                subprocess.run(ssh + ['-o', 'BatchMode=yes', target, f'rm -rf -- {stage}'],
                               stdin=subprocess.DEVNULL)
            subprocess.run(ssh + ['-O', 'exit', target], capture_output=True)


def verify(url):
    # Check from the deploying computer as well as from the Pi itself.
    client = build_opener(ProxyHandler({}))
    with client.open(url + 'collection.json', timeout=8) as response:
        data = json.load(response)
        records = data.get('records') if isinstance(data, dict) else None
        if not isinstance(records, list) or not records or data.get('demo'):
            raise ValueError('Expected a nonempty live collection.')
        return len(records)


def main():
    parser = argparse.ArgumentParser(description='Install or update Record Room on Raspberry Pi OS.')
    parser.add_argument('target', type=destination, nargs='?', default='admin@raspberrypi.local')
    parser.add_argument('--switch-account', action='store_true', help='Prompt for a different Discogs token')
    parser.add_argument('--no-open', action='store_true', help='Skip opening the catalog after verification')
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error('Run this in an interactive terminal for the secure SSH prompts.')
    url = 'http://' + args.target.split('@')[-1] + ':8080/'
    print(f'Deploying Record Room to {args.target}…', flush=True)
    install(args.target, args.switch_account, package(HERE))
    try:
        count = verify(url)
    except (OSError, ValueError, KeyError) as exc:
        raise SystemExit(f'The Pi passed its local check, but this computer could not verify {url} '
                         f'({type(exc).__name__}). Check hostname resolution and LAN access.')
    print(f'Ready • {count} records • {url}')
    if not args.no_open:
        webbrowser.open(url)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        sys.exit('Deployment interrupted.')
    except subprocess.CalledProcessError as exc:
        sys.exit(f'Deployment stopped (exit {exc.returncode}). Check the SSH or installer message above.')
    except (ValueError, OSError) as exc:
        sys.exit(f'Deployment stopped: {exc}')
