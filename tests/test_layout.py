"""Keep the SSH archive, installer and container build in sync."""
import io
import tarfile
import unittest

import deploy
from infra import pi_runtime


class LayoutTests(unittest.TestCase):
    def test_remote_bundle_contains_installer_inputs(self):
        with tarfile.open(fileobj=io.BytesIO(deploy.package(deploy.HERE))) as archive:
            paths = set(archive.getnames())
        required = {'install.sh', 'infra/pi_runtime.py', 'Containerfile', '.containerignore',
                    'infra/systemd/' + pi_runtime.TIMER}
        required.update('src/' + name for name in pi_runtime.HOST_FILES)
        for name in pi_runtime.NAMES:
            required.update([f'infra/systemd/{name}.service', f'infra/quadlet/{name}.container'])
        for line in (deploy.HERE/'Containerfile').read_text().splitlines():
            if line.startswith('COPY '):
                required.update(line.split()[1:-1])
        self.assertEqual(paths, required)

    def test_static_routes_resolve_from_source_tree(self):
        import server
        self.assertEqual(server.site, deploy.HERE/'src/site')
        app = server.make_app(server.site)
        for url in ('/', '/collection.json', '/style.css', '/app.js'):
            with self.subTest(url=url):
                data = app({'PATH_INFO':url, 'REQUEST_METHOD':'GET'},
                           lambda status, headers: self.assertEqual(status, '200 OK'))
                self.assertTrue(data[0])
