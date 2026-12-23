import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import connect
import server
import sync


class ConnectionTests(unittest.TestCase):
    def test_authorization_only_for_api(self):
        with patch.object(sync, 'urlopen') as open_url:
            open_url.return_value.__enter__.return_value.read.return_value = b'{"username":"A.test"}'
            self.assertEqual(connect.account('example'), 'A.test')
            request = open_url.call_args.args[0]
            self.assertEqual(request.full_url, 'https://api.discogs.com/oauth/identity')
            self.assertEqual(request.get_header('Authorization'), 'Discogs token=example')
            self.assertNotIn('Authorization', request.headers)
            sync.fetch('https://i.discogs.com/example.jpg', token='example')
            self.assertFalse(open_url.call_args.args[0].has_header('Authorization'))
            with self.assertRaises(ValueError):
                sync.fetch('https://api.discogs.com.invalid/', True, 'example')

    def test_account_change(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'config'
            connect.write_config(path, 'first', 'old')
            connect.write_config(path, 'second', 'new')
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.read_text(), 'DISCOGS_USER=second\nDISCOGS_TOKEN=new\n')
            self.assertEqual(list(path.parent.iterdir()), [path])

    @patch('connect.configure_pi')
    @patch('connect.read_token', return_value='example')
    @patch('sys.argv',['connect.py','--pi'])
    @patch('os.geteuid', return_value=0)
    @patch('sys.stdout', new_callable=io.StringIO)
    def test_setup(self, out, uid, read, configure):
        with HTTPError('',401,'',{},None) as error, patch('sync.fetch', side_effect=error):
            with self.assertRaises(HTTPError):
                connect.main()
        configure.assert_not_called()
        with patch('connect.account', return_value='NewUser'), patch('sync.collect') as collect:
            collect.return_value = [], {}
            with self.assertRaises(SystemExit):
                connect.main()
            configure.assert_not_called()
            collect.return_value = [{'id':1}], {}
            with patch.object(Path, 'exists', return_value=True):
                with patch('builtins.input',return_value=''), self.assertRaises(SystemExit):
                    connect.main()
                configure.assert_not_called()
                with patch('builtins.input',return_value='y'):
                    connect.main()
            collect.assert_called_with('NewUser','example',allow_empty=True)
            configure.assert_called_once_with('NewUser','example',[{'id':1}],{})
            configure.reset_mock()
            with patch.object(Path, 'exists', return_value=False), patch('builtins.input') as confirm:
                connect.main()
                confirm.assert_not_called()
                configure.assert_called_once()
        self.assertNotIn('example', out.getvalue())

    def test_preview(self):
        page = dict(pagination=dict(page=1,pages=1,items=1),
            releases=[dict(instance_id=21,notes='personal',basic_information=dict(
                id=100,title='Release',artists=[dict(name='Band')],cover_image='https://i.discogs.com/a.jpg'))])
        with patch.object(sync, 'fetch', return_value=page) as fetch:
            records, images = sync.collect('MyUser','test-secret')
            fetch.assert_called_once_with('https://api.discogs.com/users/MyUser/collection/folders/0/releases?per_page=100&page=1', True, 'test-secret')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            sync.save_list(root,records,True)
            app = server.make_app(root,private=True)
            def read(url):
                def response(status,headers):
                    self.assertIn('no-store',dict(headers)['Cache-Control'])
                return b''.join(app(dict(PATH_INFO=url,REQUEST_METHOD='GET'),response))
            raw = read('/collection.json')
            for secret in (b'personal', b'test-secret', b'i.discogs.com'):
                self.assertNotIn(secret, raw)
            self.assertTrue(json.loads(raw)['pending'])
            self.assertEqual(read('/connect.py'),b'Not found')
            stop = sync.threading.Event()
            with patch.object(stop,'wait',return_value=False), patch.object(sync,'fetch',return_value=b'\xff\xd8image'):
                sync.cache_covers(root,records,images,stop)
            self.assertFalse(json.loads(read('/collection.json'))['pending'])
            self.assertEqual(read('/covers/100.jpg'),b'\xff\xd8image')
