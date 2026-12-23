import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import deploy
import local_deploy
import server


class TargetTests(unittest.TestCase):
    @patch('deploy.subprocess.run')
    @patch('deploy.package')
    @patch('local_deploy.serve')
    def test_local_targets_never_package_or_ssh(self, serve, package, run):
        with patch('sys.stdin.isatty', return_value=False):
            deploy.main([])
            serve.assert_called_once_with(port=8080, switch=False, sample=False, open_browser=True)
            deploy.main(['--target', 'local', '--no-open', '--port', '9191', '--sample'])
            serve.assert_called_with(port=9191, switch=False, sample=True, open_browser=False)
            deploy.main(['--switch-account'])
            serve.assert_called_with(port=8080, switch=True, sample=False, open_browser=True)
        package.assert_not_called()
        run.assert_not_called()

    @patch('sys.stdin.isatty', return_value=True)
    @patch('deploy.verify', return_value=37)
    @patch('deploy.install')
    @patch('local_deploy.serve')
    def test_explicit_remote(self, serve, install, verify, tty):
        with contextlib.redirect_stdout(io.StringIO()):
            for args in (['--target','admin@pi.local'], ['admin@pi.local']):
                deploy.main(args + ['--switch-account', '--no-open'])
                self.assertEqual(install.call_args.args[:2], ('admin@pi.local', True))
                verify.assert_called_with('http://pi.local:8080/')
        self.assertEqual(install.call_count, 2)
        serve.assert_not_called()

    @patch('local_deploy.serve')
    @patch('deploy.install')
    def test_bad_arguments_do_not_deploy(self, install, serve):
        for args in (['--target','a','b'], ['--target',''], ['--port','65536'],
                     ['a','--port','3000'], ['--target','b','--sample'],
                     ['--switch-account','--sample'], ['--target']):
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    deploy.main(args)
                self.assertEqual(error.exception.code,2)
        install.assert_not_called()
        serve.assert_not_called()


class LocalAccountTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/'Record Room'
        self.config = self.root/'account.conf'
        self.stdout = io.StringIO()
        self.enter = contextlib.ExitStack()
        self.addCleanup(self.enter.close)
        self.enter.enter_context(contextlib.redirect_stdout(self.stdout))
        self.read = self.enter.enter_context(patch('connect.read_token', return_value='private-example'))
        self.identity = self.enter.enter_context(patch('connect.account', return_value='AlbumOwner'))
        self.collect = self.enter.enter_context(patch('sync.collect', return_value=([dict(id=11)], {})))

    def test_remember_and_restart_offline(self):
        state, _, _, initial = local_deploy.prepare(self.root, False)
        self.assertEqual(initial[0][0]['id'], 11)
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.root.stat().st_mode & 0o777, 0o700)
        self.assertNotIn('private-example', self.stdout.getvalue())
        self.assertNotIn('private-example', (state/'collection.json').read_text())
        self.collect.side_effect = OSError('offline')
        cached, _, _, initial = local_deploy.prepare(self.root, False)
        self.assertEqual(cached, state)
        self.assertIsNone(initial)
        self.read.assert_called_once()
        self.identity.assert_called_once_with('private-example')
        self.collect.assert_called_with('AlbumOwner','private-example')
        app = server.make_app(state, private=True)
        for path in ['/account.conf','/../account.conf','/collection-AlbumOwner/account.conf']:
            result = app(dict(PATH_INFO=path, REQUEST_METHOD='GET'),
                         lambda status, headers: self.assertTrue(status.startswith('404')))
            self.assertEqual(result, [b'Not found'])

    def test_failed_first_run_does_not_remember_anything(self):
        self.collect.side_effect = ValueError('empty collection')
        with self.assertRaises(SystemExit):
            local_deploy.prepare(self.root, False)
        self.assertFalse(self.config.exists())

    def test_switch_isolated_and_requires_valid_collection(self):
        first, *_ = local_deploy.prepare(self.root, False)
        original = self.config.read_bytes()
        self.identity.return_value = 'AnotherOwner'
        self.read.return_value = 'other-example'
        with patch('builtins.input',return_value='n'), self.assertRaises(SystemExit):
            local_deploy.prepare(self.root, True)
        self.assertEqual(self.config.read_bytes(), original)
        self.collect.side_effect = ValueError('incomplete collection')
        with patch('builtins.input',return_value='y'), self.assertRaises(SystemExit):
            local_deploy.prepare(self.root, True)
        self.assertEqual(self.config.read_bytes(), original)
        self.collect.side_effect = None
        self.collect.return_value = ([dict(id=22)], {})
        with patch('builtins.input',return_value='y'):
            second, *_ = local_deploy.prepare(self.root, True)
        self.assertNotEqual(first, second)
        self.assertEqual(json.loads((first/'collection.json').read_bytes())['records'][0]['id'],11)
        self.assertEqual(local_deploy.read_account(self.config), ('AnotherOwner','other-example'))

    @patch('local_deploy.make_server')
    @patch('local_deploy.webbrowser.open')
    def test_sample_never_reads_account(self, browser, make_server):
        with patch('local_deploy.data_dir') as data_dir:
            deploy.main(['--sample','--no-open'])
            data_dir.assert_not_called()
        make_server.assert_called_once_with('127.0.0.1',8080,None)
        browser.assert_not_called()
        self.read.assert_not_called()
