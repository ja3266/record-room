import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import connect
import deploy
import sync


class LauncherTests(unittest.TestCase):
    def test_bundle(self):
        payload = deploy.package(deploy.HERE)
        with tarfile.open(fileobj=io.BytesIO(payload)) as archive:
            self.assertEqual(set(archive.getnames()), set(deploy.FILES))
            for name in archive.getnames():
                self.assertTrue(archive.getmember(name).isfile())
                self.assertFalse(name.endswith(('.json', '.conf', '.csv', '.env')))
                self.assertNotIn('test_', name)

    @patch('deploy.build_opener')
    def test_lan_verification(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.read.return_value = b'{"records":[{},{}]}'
        self.assertEqual(deploy.verify('http://pi.local:8080/'), 2)
        for invalid in (b'{"records":[]}', b'{"demo":true,"records":[{}]}', b'{}'):
            response.read.return_value = invalid
            with self.assertRaises(ValueError):
                deploy.verify('http://pi.local:8080/')

    def test_invalid_destination(self):
        for target in ['-V', 'user@host;exit', 'host/dir', '', 'two words']:
            with self.assertRaises(argparse.ArgumentTypeError):
                deploy.destination(target)

    @patch('deploy.subprocess.run')
    def test_ssh(self, run):
        stage = b'/tmp/record-room.a0b1c2d3e4\n'
        run.return_value.stdout = stage
        deploy.install('admin@pi.local', True, b'archive')
        upload, setup, cleanup, close = run.call_args_list
        self.assertEqual(upload.kwargs['input'], b'archive')
        self.assertIn('-t', setup.args[0])
        self.assertIn('./install.sh --switch-account', setup.args[0][-1])
        self.assertIn(stage.decode().strip(), cleanup.args[0][-1])
        self.assertIn('exit', close.args[0])

    @patch('deploy.subprocess.run')
    def test_unexpected_remote_output(self, run):
        run.return_value.stdout = b'/tmp/record-room.0123456789; touch bad\n'
        with self.assertRaises(ValueError):
            deploy.install('admin@pi.local', False, b'archive')
        self.assertEqual(run.call_count, 2)
        self.assertIn('exit', run.call_args.args[0])


class SetupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root/'account.conf'
        self.catalog = self.root/'collection.json'
        for obj, attr, value in [(connect,'CONFIG',self.config), (connect,'CATALOG',self.catalog),
                                 (sync,'root',self.root)]:
            change = patch.object(obj, attr, value)
            change.start()
            self.addCleanup(change.stop)
        self.events = []

    def simulate(self, cmd, **kwargs):
        self.events.append(cmd)
        if cmd[-1] == '--stage':
            self.assertNotIn(b'private-example',kwargs['input'])
            sync.stage_initial(self.root, json.loads(kwargs['input']))
        elif cmd[1:3] == ['start','--no-block']:
            with patch.dict(os.environ, DISCOGS_USER='recipient',DISCOGS_TOKEN='private-example'):
                sync.sync()
        elif cmd[-1] == '/var/lib/record-room/initial.json':
            (self.root/'initial.json').unlink(missing_ok=True)
        return subprocess.CompletedProcess(cmd,0)

    def test_switch_reuses_validated_page_once(self):
        connect.write_config(self.config,'old','old-key')
        self.catalog.write_text('old')
        with patch('subprocess.run',side_effect=self.simulate), patch('sync.collect') as collect:
            connect.configure_pi('recipient','private-example',[{'id':71}],{71:None})
            collect.assert_not_called()
            self.assertEqual(json.loads(self.catalog.read_text())['records'][0]['id'],71)
            self.assertNotIn('private-example',self.catalog.read_text())
            self.assertFalse((self.root/'initial.json').exists())
            self.assertIn('recipient',self.config.read_text())
            sync.next_collection(self.root,'recipient','private-example')
            collect.assert_called_once_with('recipient','private-example')
        self.assertIn(['systemctl','enable','--now',connect.TIMER],self.events)

    def test_failure_restores_previous_settings(self):
        connect.write_config(self.config,'old','old-key')
        old = self.config.read_bytes()
        self.catalog.write_text('old catalog')
        def fail(cmd, **kwargs):
            if cmd[1] == 'enable':
                raise subprocess.CalledProcessError(1,cmd)
            return self.simulate(cmd,**kwargs)
        with patch('subprocess.run',side_effect=fail), self.assertRaises(subprocess.CalledProcessError):
            connect.configure_pi('recipient','private-example',[{'id':1}],{})
        self.assertEqual(self.config.read_bytes(),old)
        self.assertEqual(self.catalog.read_text(),'old catalog')
        self.assertFalse((self.root/'initial.json').exists())

    def test_unrelated_staged_data_is_discarded(self):
        sync.stage_initial(self.root,dict(user='someone-else',records=[],images={}))
        with patch('sync.collect') as collect:
            sync.next_collection(self.root,'recipient','example')
            collect.assert_called_once_with('recipient','example')
        self.assertFalse((self.root/'initial.json').exists())
