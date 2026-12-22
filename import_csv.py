"""Convert a Discogs collection export without publishing private fields."""
import csv
import json
import sys
from sync import root, publish


def convert(stream):
    records = []
    for row in csv.DictReader(stream):
        rid = int(row['release_id'])
        if not row['Artist'] or not row['Title']:
            raise ValueError('Missing artist or title')
        records.append(dict(id=rid, artist=row['Artist'], title=row['Title'],
                            year=int(row['Released']) if row['Released'].isdigit() else '',
                            added=row.get('Date Added',''), format=row.get('Format',''),
                            genres=[], cover=(root/'covers'/f'{rid}.jpg').exists()))
    if not records:
        raise ValueError('Empty CSV')
    publish(root/'collection.json', json.dumps(dict(records=records)).encode())


if __name__ == '__main__':
    with open(sys.argv[1], encoding='utf-8-sig', newline='') as stream:
        convert(stream)
