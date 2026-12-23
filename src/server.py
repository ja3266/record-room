import os
import re
import sys
from pathlib import Path

site = Path(__file__).resolve().parent / 'site'
state = Path(os.getenv('STATE_DIRECTORY', site))


def make_app(state, private=False):
    catalog = site/'sample.json' if state == site else state/'collection.json'
    routes = {'/': (site/'index.html', 'text/html; charset=utf-8'),
              '/style.css': (site/'style.css', 'text/css; charset=utf-8'),
              '/app.js': (site/'app.js', 'text/javascript; charset=utf-8'),
              '/collection.json': (catalog, 'application/json')}

    def app(env, respond):
        url = env['PATH_INFO']
        method = env['REQUEST_METHOD']
        status, mime, data = '404 Not Found', 'text/plain', b'Not found'
        target = routes.get(url)
        if re.fullmatch(r'/covers/[0-9]+\.jpg', url):
            target = (state/url[1:], 'image/jpeg')
        if method not in ('GET', 'HEAD'):
            status, data = '405 Method Not Allowed', b'Read only'
        elif target and target[0].is_file():
            data = target[0].read_bytes()
            mime, status = target[1], '200 OK'
        respond(status, [('Content-Type', mime), ('Content-Length', str(len(data))),
                         ('Cache-Control', 'no-store' if private else 'max-age=86400' if mime == 'image/jpeg' else 'no-cache'),
                         ('X-Content-Type-Options', 'nosniff'), ('Referrer-Policy','no-referrer')])
        return [] if method == 'HEAD' else [data]

    return app


app = make_app(state)


if __name__ == '__main__':
    if '--pi' in sys.argv:
        from waitress import serve
        serve(app, host='0.0.0.0', port=8080, threads=4, max_request_body_size=1024)
    else:
        from wsgiref.simple_server import make_server
        make_server('127.0.0.1', 8080, app).serve_forever()
