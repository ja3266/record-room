import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import sync
import server
import import_csv


class Tests(unittest.TestCase):
    def test_pages(self):
        def page(n):
            return dict(pagination=dict(items=2,page=n,pages=2),
                        releases=[dict(instance_id=n,basic_information=dict(
                            id=7,title='T',artists=[dict(name='A (2)')]))])
        with patch.object(sync.time,'sleep'), patch.object(sync,'fetch',side_effect=[page(1),page(2)]):
            rows,_ = sync.collect('test')
            self.assertEqual([r['artist'] for r in rows],['A','A'])
        with tempfile.TemporaryDirectory() as tmp, patch.object(sync,'root',Path(tmp)), patch.dict(sync.os.environ,DISCOGS_USER='test'), patch.object(sync.time,'sleep'), patch.object(sync,'fetch',side_effect=[page(1),page(1)]):
            saved=Path(tmp)/'collection.json'
            saved.write_text('original')
            with self.assertRaises(ValueError):
                sync.sync()
            self.assertEqual(saved.read_text(),'original')

    def test_pressing_info(self):
        info = dict(id=1, title='T', artists=[dict(name='A')], styles=['Hard Bop'],
                    labels=[dict(name='Example', catno='LP-01')],
                    formats=[dict(name='Vinyl', descriptions=['LP', 'Mono'])])
        page = dict(pagination=dict(page=1,pages=1,items=1),
                    releases=[dict(instance_id=1,basic_information=info)])
        with patch.object(sync, 'fetch', return_value=page):
            rows, _ = sync.collect('test')
        self.assertEqual(rows[0]['format'], 'Vinyl · LP · Mono')
        self.assertEqual(rows[0]['label'], 'Example')
        self.assertEqual(rows[0]['catno'], 'LP-01')
        self.assertEqual(rows[0]['styles'], ['Hard Bop'])

    def test_csv(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(import_csv,'root',Path(tmp)):
            import_csv.convert(io.StringIO('Artist,Title,Released,release_id,Notes\nA,T,1990,123,private'))
            result=(Path(tmp)/'collection.json').read_text()
            self.assertNotIn('private',result)
            self.assertEqual(json.loads(result)['records'][0]['id'],123)

    def test_routes(self):
        for url,method,code in [('/','GET','200'),('/style.css','GET','200'),('/app.js','GET','200'),('/collection.json','GET','200'),('/covers/../server.py','GET','404'),('/','POST','405')]:
            server.app(dict(PATH_INFO=url,REQUEST_METHOD=method),
                       lambda status,h:self.assertEqual(status[:3],code))
