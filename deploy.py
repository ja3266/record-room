"""Serve Record Room locally or deploy to an explicitly named SSH destination."""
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
    'Containerfile', '.containerignore', 'infra/pi_runtime.py',
    'infra/quadlet/record-room.container', 'infra/quadlet/record-room-sync.container',
    'install.sh', 'src/server.py', 'src/connect.py', 'src/sync.py', 'src/import_csv.py',
    'src/site/index.html', 'src/site/style.css', 'src/site/app.js',
    'infra/systemd/record-room.service', 'infra/systemd/record-room-sync.service', 'infra/systemd/record-room-sync.timer',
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


def install(target, switch, payload, runtime=None, check=False):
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
            if runtime:
                command += {'quadlet': ' --quadlet', 'native': ' --native'}[runtime]
            if check:
                command += ' --check'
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


def main(argv=None):
    parser = argparse.ArgumentParser(
        description='Run locally and remember your Discogs account on first use. Only an explicit remote target uses SSH.',
        allow_abbrev=False)
    targets = parser.add_mutually_exclusive_group()
    targets.add_argument('--target', metavar='DEST', type=destination,
                         help='local (default) or an SSH destination such as admin@musicroom.local')
    targets.add_argument('host', nargs='?', type=destination, help='Shorthand for --target DEST')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--switch-account', action='store_true',
                       help='Connect or replace the Discogs account on the selected target')
    modes.add_argument('--sample', action='store_true', help='Use the offline sample locally, ignoring saved settings')
    parser.add_argument('--runtime', choices=('quadlet', 'native'),
                        help='Pi only. Migrate to Podman Quadlets or native services. Omit to keep the installed runtime.')
    parser.add_argument('--check', action='store_true',
                        help='With --runtime quadlet, install prerequisites and test the image without activating services')
    parser.add_argument('--port', type=int, help='Local HTTP port (default 8080)')
    parser.add_argument('--no-open', action='store_true', help='Skip opening a browser')
    args = parser.parse_args(argv)
    target = args.target or args.host or 'local'
    if args.check and (args.runtime != 'quadlet' or args.switch_account):
        parser.error('--check requires --runtime quadlet and cannot change accounts.')
    if target == 'local':
        if args.runtime:
            parser.error('--runtime requires an explicit SSH destination.')
        if args.port is not None and not 1 <= args.port <= 65535:
            parser.error('--port must be between 1 and 65535.')
        # The same modules run as standalone scripts in /opt/record-room.
        sys.path.insert(0, str(HERE / 'src'))
        from local_deploy import serve
        return serve(port=args.port or 8080, switch=args.switch_account,
                     sample=args.sample, open_browser=not args.no_open)

    if args.port is not None or args.sample:
        parser.error('--port and --sample are local-only options.')
    if not sys.stdin.isatty():
        parser.error('Run this in an interactive terminal for the secure SSH prompts.')
    url = 'http://' + target.split('@')[-1] + ':8080/'
    print(f'Deploying Record Room to {target}…', flush=True)
    install(target, args.switch_account, package(HERE), args.runtime, args.check)
    if args.check:
        print('Preflight passed. Rerun without --check to activate the Quadlets.')
        return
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
    except (KeyboardInterrupt, EOFError):
        sys.exit('Deployment interrupted.')
    except subprocess.CalledProcessError as exc:
        sys.exit(f'Deployment stopped (exit {exc.returncode}). Check the SSH or installer message above.')
    except (ValueError, OSError) as exc:
        sys.exit(f'Deployment stopped: {exc}')
