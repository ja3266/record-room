import configparser
import contextlib
import io
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

import deploy
from infra import pi_runtime as pi


class QuadletTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        for attr in ('APP','STATE','UNITS','QUADLETS'):
            folder = self.root/attr
            folder.mkdir()
            stack.enter_context(patch.object(pi, attr, folder))
        (pi.APP/'site').mkdir()
        self.stage = self.root/'stage'
        self.stage.mkdir()
        self.units = self.root/'rendered'
        self.units.mkdir()
        pi.render(self.units,'localhost/record-room:test',123,456)

    def unit(self, name):
        config = configparser.ConfigParser()
        config.read(self.units/(name+'.container'))
        return config

    def test_web_read_only_and_sync_separate(self):
        web = self.unit('record-room')
        sync = self.unit('record-room-sync')
        for unit in (web,sync):
            c = unit['Container']
            self.assertEqual(c['Pull'],'never')
            self.assertEqual(c['User'],'123')
            self.assertEqual(c['Group'],'456')
            self.assertEqual(c['Image'],'localhost/record-room:test')
            self.assertEqual(c['DropCapability'],'all')
            self.assertTrue(c.getboolean('ReadOnly'))
            self.assertTrue(c.getboolean('NoNewPrivileges'))
        self.assertTrue(web['Container']['Volume'].endswith(':ro'))
        self.assertNotIn('EnvironmentFile',web['Container'])
        self.assertEqual(web['Container']['PublishPort'],'0.0.0.0:8080:8080')
        self.assertEqual(web['Install']['WantedBy'],'multi-user.target')
        self.assertTrue(sync['Container']['Volume'].endswith(':rw'))
        self.assertNotIn('PublishPort',sync['Container'])
        self.assertEqual(sync['Container']['EnvironmentFile'],'/etc/record-room.conf')
        self.assertEqual(sync['Service']['Type'],'oneshot')
        self.assertFalse(sync['Service'].getboolean('RemainAfterExit'))

    @patch('infra.pi_runtime.pwd.getpwnam',return_value=Mock(pw_uid=111,pw_gid=222))
    def test_armhf_build(self, pwd):
        image_id = 'a'*64
        (self.stage/'image-id').write_text('sha256:'+image_id)
        with patch.object(pi,'output',side_effect=['v2','armhf']), patch.object(pi,'run') as run, \
             patch.object(pi,'validate_generator') as validate:
            units = pi.prepare_quadlets(self.stage)
        build, tag, probe = (c.args for c in run.call_args_list)
        self.assertEqual(build[build.index('--platform')+1],'linux/arm/v7')
        self.assertEqual(tag[-1],'localhost/record-room:'+image_id[:16])
        self.assertIn('--network=none',probe)
        self.assertIn('111:222',probe)
        self.assertEqual(validate.call_count,2)
        self.assertIn('Image='+tag[-1], (units/'record-room.container').read_text())

    @patch('infra.pi_runtime.output', return_value='v1')
    @patch('infra.pi_runtime.activate')
    def test_incompatible_host_preserves_running_service(self, activate, output):
        with self.assertRaisesRegex(RuntimeError,'cgroup v2'):
            pi.main('quadlet')
        activate.assert_not_called()

    def activate(self, target):
        def show(*cmd):
            return 'loaded' if 'LoadState' in cmd else 'inactive'
        with patch.object(pi,'status',return_value=True), patch.object(pi,'output',side_effect=show), \
             patch.object(pi,'ctl') as ctl, patch.object(pi,'check_web') as check:
            pi.activate(target,self.stage)
        return ctl

    def test_native_to_quadlet_and_back(self):
        self.activate(None)
        self.assertTrue((pi.UNITS/pi.WEB).is_file())
        (pi.STATE/'collection.json').write_text('cached')
        ctl = self.activate(self.units)
        ctl.assert_any_call('disable',pi.WEB)
        self.assertNotIn(unittest.mock.call('enable',pi.WEB),ctl.call_args_list)
        self.assertFalse((pi.UNITS/pi.WEB).exists())
        self.assertTrue((pi.QUADLETS/'record-room.container').is_file())
        self.assertTrue((pi.UNITS/pi.TIMER).is_file())
        ctl = self.activate(None)
        ctl.assert_any_call('enable',pi.WEB)
        self.assertTrue((pi.UNITS/pi.WEB).is_file())
        self.assertFalse((pi.QUADLETS/'record-room.container').exists())
        self.assertEqual((pi.STATE/'collection.json').read_text(),'cached')

    def test_failed_cutover_restores_units(self):
        self.activate(None)
        (pi.UNITS/pi.WEB).write_text('previous web service')
        (pi.APP/'server.py').write_text('previous server')
        # Mock only systemctl calls so install still exercises the real filesystem.
        original = subprocess.run
        def command(args, **kwargs):
            if args[0]=='systemctl':
                return subprocess.CompletedProcess(args,0)
            return original(args, **kwargs)
        with patch.object(pi,'status',return_value=True), patch.object(pi,'output',return_value='loaded'), \
             patch.object(pi,'check_web',side_effect=RuntimeError('bad image')), \
             patch('infra.pi_runtime.subprocess.run',side_effect=command), contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError,'bad image'):
                pi.activate(self.units,self.stage)
        self.assertEqual((pi.UNITS/pi.WEB).read_text(),'previous web service')
        self.assertEqual((pi.APP/'server.py').read_text(),'previous server')
        self.assertFalse(list(pi.QUADLETS.glob('*.container')))

    @patch('deploy.subprocess.run')
    def test_remote_runtime_flags(self, run):
        run.return_value.stdout = b'/tmp/record-room.a0b1c2d3e4\n'
        deploy.install('admin@pi.local', True, b'bundle', 'quadlet')
        self.assertTrue(run.call_args_list[1].args[0][-1].endswith('--switch-account --quadlet'))
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            deploy.main(['--runtime','quadlet'])
        self.assertEqual(run.call_count,4)

    @patch('infra.pi_runtime.activate')
    @patch('infra.pi_runtime.prepare_quadlets')
    def test_check_only_builds(self, prepare, activate):
        pi.main('check')
        prepare.assert_called_once()
        activate.assert_not_called()

    @patch('sys.stdin.isatty',return_value=True)
    @patch('deploy.install')
    @patch('deploy.verify')
    def test_check_skips_live_catalog(self, verify, install, tty):
        with contextlib.redirect_stdout(io.StringIO()):
            deploy.main(['--target','admin@pi.local','--runtime','quadlet','--check'])
        self.assertEqual(install.call_args.args[-2:], ('quadlet', True))
        verify.assert_not_called()

    @unittest.skipUnless(pi.GENERATOR.is_file(), 'Requires Linux with the Podman Quadlet generator')
    def test_real_quadlet_generator(self):
        pi.validate_generator(self.units)
