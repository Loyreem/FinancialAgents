"""Local-only backtest demo. No exchange connection or AI credentials."""
import json
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import engine

STATIC = Path(__file__).parent / 'static'


class Handler(BaseHTTPRequestHandler):
    def respond(self, content, mime, code=200):
        self.send_response(code)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        files = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
                 '/style.css': ('style.css', 'text/css')}
        resource = files.get(urlsplit(self.path).path)
        if not resource:
            return self.send_error(404)
        name, mime = resource
        self.respond((STATIC / name).read_bytes(), mime)

    def do_POST(self):
        if self.path != '/run' or self.headers.get_content_type() != 'application/json':
            return self.send_error(400)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 1 <= size <= 4096:
                raise ValueError("请求大小错误")
            request = json.loads(self.rfile.read(size))
            if not isinstance(request, dict) or set(request) - set(engine.DEFAULT):
                raise ValueError("未知参数")
            result = engine.run(request)
            self.respond(json.dumps(result, allow_nan=False).encode(), 'application/json')
        except (TypeError, KeyError, ValueError, AttributeError, OverflowError) as exc:
            self.respond(json.dumps(dict(error=str(exc))).encode(), 'application/json', 400)


if __name__ == '__main__':
    engine.tape()
    try:
        server = ThreadingHTTPServer(('127.0.0.1', 8721), Handler)
    except OSError:
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    with server:
        url = 'http://127.0.0.1:%d/' % server.server_port
        print('FA -', url, '  Ctrl+C to stop', flush=True)
        if '--no-browser' not in sys.argv:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
