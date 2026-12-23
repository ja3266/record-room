"""Pi-only installer for system services. Called as root under install.sh's lock."""
import os
from pathlib import Path
import pwd
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parents[1]
UNITS = Path('/etc/systemd/system')
QUADLETS = Path('/etc/containers/systemd')
GENERATOR = Path('/usr/lib/systemd/system-generators/podman-system-generator')
APP = Path('/opt/record-room')
STATE = Path('/var/lib/record-room')
WEB, SYNC, TIMER = 'record-room.service', 'record-room-sync.service', 'record-room-sync.timer'
NAMES = ('record-room', 'record-room-sync')
HOST_FILES = ('server.py', 'sync.py', 'connect.py', 'import_csv.py',
              'site/index.html', 'site/style.css', 'site/app.js')


def run(*cmd, **kwargs):
    return subprocess.run(cmd, check=True, **kwargs)


def output(*cmd):
    return run(*cmd, text=True, stdout=subprocess.PIPE).stdout.strip()


def ctl(*args):
    run('systemctl', *args)


def status(verb, unit):
    return subprocess.run(['systemctl', verb, '--quiet', unit]).returncode == 0


def render(directory, image, uid, gid):
    for name in NAMES:
        filename = name + '.container'
        template = (HERE/'infra/quadlet'/filename).read_text()
        (directory/filename).write_text(template.replace('@IMAGE@', image)
                                       .replace('@UID@', str(uid)).replace('@GID@', str(gid)))


def validate_generator(directory):
    if not GENERATOR.is_file():
        raise RuntimeError('Missing Podman Quadlet generator. Check the installed podman package.')
    generated = run(str(GENERATOR), '--dryrun', env=dict(os.environ, QUADLET_UNIT_DIRS=str(directory)),
                    stdout=subprocess.PIPE, text=True).stdout
    for name in NAMES:
        if name + '.service---' not in generated:
            raise RuntimeError(f'Quadlet did not generate {name}.service')


def prepare_quadlets(staging):
    if output('podman', 'info', '--format', '{{.Host.CgroupsVersion}}') != 'v2':
        raise RuntimeError('Quadlet requires cgroup v2.')
    user = pwd.getpwnam('record-room')
    uid, gid = user.pw_uid, user.pw_gid
    directory = staging/'quadlet'
    directory.mkdir()
    # Exercise the target's own generator before spending time on a build.
    render(directory, 'localhost/record-room:check', uid, gid)
    validate_generator(directory)
    platform = {'armhf': 'linux/arm/v7', 'arm64': 'linux/arm64', 'amd64': 'linux/amd64'}
    arch = output('dpkg', '--print-architecture')
    if arch not in platform:
        raise RuntimeError(f'Unsupported image architecture: {arch}')
    iid = staging/'image-id'
    run('podman', 'build', '--platform', platform[arch], '--pull=missing',
        '--iidfile', str(iid), '-f', str(HERE/'Containerfile'), str(HERE))
    image_id = iid.read_text().strip().removeprefix('sha256:')
    image = 'localhost/record-room:' + image_id[:16]
    run('podman', 'tag', image_id, image)
    # Test without mounting the live collection or exposing a port.
    run('podman', 'run', '--rm', '--pull=never', '--network=none', '--read-only',
        '--user', f'{uid}:{gid}', '--cap-drop=all', '--security-opt=no-new-privileges',
        image, '/usr/bin/python3', '-c',
        'import server, sync, waitress; '
        'assert server.state == sync.root and str(sync.root) == "/var/lib/record-room"; '
        'assert all((server.site/x).read_bytes() for x in ("index.html","app.js","style.css")); '
        'assert server.app(dict(PATH_INFO="/",REQUEST_METHOD="GET"),lambda *a: None)[0].startswith(b"<!doctype")')
    render(directory, image, uid, gid)
    validate_generator(directory)
    print(f'Validated local image {image}', flush=True)
    return directory


def check_web(quadlet):
    for unit in (WEB, SYNC):
        path = output('systemctl', 'show', '-p', 'FragmentPath', '--value', unit)
        expected = path.startswith('/run/systemd/generator') if quadlet else path == str(UNITS/unit)
        if not expected:
            raise RuntimeError(f'Unexpected source for {unit}: {path}. Check systemd overrides.')
    for _ in range(30):
        if status('is-active', WEB) and subprocess.run(
            ['curl', '--noproxy', '*', '-fs', '--max-time', '2', 'http://127.0.0.1:8080/'],
            stdout=subprocess.DEVNULL
        ).returncode == 0:
            break
        time.sleep(1)
    else:
        raise RuntimeError('Web startup failed. Check journalctl -u record-room.service')
    for asset in ('app.js', 'style.css'):
        run('curl', '--noproxy', '*', '-fsS', '--max-time', '5',
            'http://127.0.0.1:8080/' + asset, stdout=subprocess.DEVNULL)


def activate(quadlets, backup):
    # Keep the service names stable for the timer, account setup and journal.
    native = [UNITS/(name+'.service') for name in NAMES]
    containers = [QUADLETS/(name+'.container') for name in NAMES]
    files = {APP/name: HERE/'src'/name for name in HOST_FILES}
    files[UNITS/TIMER] = HERE/'infra/systemd'/TIMER
    if quadlets:
        QUADLETS.mkdir(parents=True, exist_ok=True)
        files.update({path: quadlets/path.name for path in containers})
        obsolete = native
    else:
        files.update({path: HERE/'infra/systemd'/path.name for path in native})
        obsolete = containers

    saved = {}
    for index, path in enumerate([*files, *obsolete]):
        if path.is_symlink():
            raise RuntimeError(f'Unexpected symlink at {path}. Check existing installation.')
        if path.exists():
            saved[path] = backup/str(index)
            shutil.copy2(path, saved[path])

    was_native = native[0] in saved
    enabled = was_native and status('is-enabled', WEB)
    existing = [unit for unit in (TIMER, SYNC, WEB)
                if UNITS/unit in saved or QUADLETS/Path(unit).with_suffix('.container') in saved]
    running = [unit for unit in existing if status('is-active', unit)]
    # Only stop services managed by this installation, including a sync in progress.
    resume_sync = SYNC in existing and output(
        'systemctl', 'show', '-p', 'ActiveState', '--value', SYNC) in ('active', 'activating')

    try:
        if existing:
            ctl('stop', *existing)
        if enabled and quadlets:
            ctl('disable', WEB)
        for path in obsolete:
            path.unlink(missing_ok=True)
        for dest, source in files.items():
            run('install', '-m644', str(source), str(dest))
        ctl('daemon-reload')
        if not quadlets:
            ctl('enable', WEB)
        for unit in (WEB, SYNC):
            if output('systemctl', 'show', '-p', 'LoadState', '--value', unit) != 'loaded':
                raise RuntimeError(f'{unit} did not load')
        ctl('start', WEB)
        check_web(bool(quadlets))
        if TIMER in running:
            ctl('start', TIMER)
        if resume_sync:
            ctl('start', '--no-block', SYNC)
    except (Exception, KeyboardInterrupt):
        print('Activation failed. Restoring previous services…', file=sys.stderr)
        for unit in (TIMER, SYNC, WEB):
            subprocess.run(['systemctl', 'stop', unit], stderr=subprocess.DEVNULL)
        if not quadlets:
            subprocess.run(['systemctl', 'disable', WEB])
        for path in [*files, *obsolete]:
            if path in saved:
                shutil.copy2(saved[path], path)
            else:
                path.unlink(missing_ok=True)
        ctl('daemon-reload')
        if enabled:
            ctl('enable', WEB)
        for unit in running:
            ctl('start', '--no-block', unit)
        if resume_sync and SYNC not in running:
            ctl('start', '--no-block', SYNC)
        raise


def main(runtime):
    with tempfile.TemporaryDirectory(prefix='record-room-') as tmp:
        staging = Path(tmp)
        quadlets = prepare_quadlets(staging) if runtime in ('quadlet', 'check') else None
        if runtime == 'check':
            return
        activate(quadlets, staging)
        print(f'Record Room runtime: {runtime}', flush=True)


if __name__ == '__main__':
    if os.geteuid() != 0 or sys.argv[1:] not in (['native'], ['quadlet'], ['check']):
        sys.exit('Use install.sh on the Pi.')
    try:
        main(sys.argv[1])
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(f'Runtime installation failed: {error}')
