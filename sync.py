import json
import os
import re
import time
import threading
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

root = Path(os.environ.get('STATE_DIRECTORY', '.'))
agent = 'RecordRoom/1.0 (personal home catalog)'


def fetch(url, api=False, token=None):
    request = Request(url, headers={'User-Agent': agent})
    if api and token:
        if not url.startswith('https://api.discogs.com/'):
            raise ValueError('Unexpected Discogs API address')
        # Never forward the credential to a redirected request or a cover host.
        request.add_unredirected_header('Authorization', 'Discogs token=' + token)
    with urlopen(request, timeout=25) as r:
        return json.load(r) if api else r.read(4000001)


def collect(user, token=None, allow_empty=False):
    base = 'https://api.discogs.com/users/' + quote(user, safe='') + '/collection/folders/0/releases'
    records, seen, images = [], set(), {}
    page = 1
    while True:
        result = fetch(f'{base}?per_page=100&page={page}', True, token)
        meta = result['pagination']
        if page == 1:
            total = meta['items']
        if meta['page'] != page or meta['items'] != total:
            raise ValueError('Collection changed during sync')
        for item in result['releases']:
            b = item['basic_information']
            rid = int(b['id'])
            seen.add(item['instance_id'])
            images[rid] = b.get('cover_image') or b.get('thumb')
            labels = b.get('labels') or [{}]
            label = labels[0]
            records.append(dict(id=rid, title=b['title'],
                artist=', '.join(re.sub(r' \(\d+\)$','',a['name']) for a in b['artists']),
                year=b.get('year') or '', genres=b.get('genres', []),
                styles=b.get('styles') or [], label=label.get('name', ''),
                catno=label.get('catno', ''),
                format=' / '.join(' · '.join([f['name'], *(f.get('descriptions') or [])])
                                  for f in b.get('formats', [])),
                added=item.get('date_added','')))
        if page >= meta['pages']:
            break
        page += 1
        time.sleep(3)
    if (not records and not allow_empty) or len(records) != total or len(seen) != total:
        raise ValueError('Empty or incomplete collection. Keeping previous snapshot.')
    return records, images


def publish(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_bytes(data)
    tmp.replace(path)


def save_list(state, records, pending):
    covers = state/'covers'
    covers.mkdir(exist_ok=True)
    for r in records:
        r['cover'] = (covers/f"{r['id']}.jpg").exists()
    publish(state/'collection.json', json.dumps(dict(records=records, pending=pending)).encode())


def cache_covers(state, records, images, stop):
    covers = state/'covers'
    downloaded = 0
    for rid, url in images.items():
        if stop.is_set():
            return
        dest = covers/f'{rid}.jpg'
        if dest.exists() or not url:
            continue
        try:
            parts = urlsplit(url)
            if parts.scheme != 'https' or not (parts.hostname or '').endswith('.discogs.com'):
                continue
            if stop.wait(2):
                return
            data = fetch(url)
            if data.startswith(b'\xff\xd8') and len(data) <= 4000000:
                publish(dest, data)
                downloaded += 1
                if downloaded % 5 == 0:
                    save_list(state, records, pending=True)
        except (OSError, ValueError):
            print('Cover unavailable for', rid)
    save_list(state, records, pending=False)


def stage_initial(state, payload):
    """Run as the service user. Never put the token or private notes in the snapshot."""
    publish(state/'initial.json', json.dumps(payload).encode())


def next_collection(state, user, token):
    initial = state/'initial.json'
    if initial.exists():
        try:
            data = json.loads(initial.read_bytes())
        finally:
            initial.unlink(missing_ok=True)
        if data['user'] == user:
            return data['records'], {int(k): v for k, v in data['images'].items()}
    return collect(user, token)


def sync():
    records, images = next_collection(root, os.environ['DISCOGS_USER'], os.getenv('DISCOGS_TOKEN'))
    save_list(root, records, pending=True)
    cache_covers(root, records, images, threading.Event())
    print('Published', len(records), 'records')


if __name__ == '__main__':
    if sys.argv[1:] == ['--stage']:
        stage_initial(Path('/var/lib/record-room'), json.load(sys.stdin))
    else:
        sync()
