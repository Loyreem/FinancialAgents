"""Local-only backtest demo. No exchange connection or AI credentials."""
import json
import re
import sqlite3
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import engine
from history import DB, History, file_hash

STATIC = Path(__file__).parent / 'static'
CODE_HASH = file_hash(Path(engine.__file__), Path(__file__).with_name("signals.py"))


class BacktestServer(ThreadingHTTPServer):
    def __init__(self, address, database=DB):
        self.history = History(database)
        self.data_hash = None
        if engine.FILE.is_file():
            try:
                self.data_hash = file_hash(engine.FILE)
                engine.tape()
            except (OSError, ValueError, EOFError):
                self.data_hash = None
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    def send_json(self, value, code=200):
        self.respond(json.dumps(value, allow_nan=False).encode(), 'application/json', code)

    def respond(self, content, mime, code=200):
        self.send_response(code)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        path = urlsplit(self.path).path
        try:
            if path == "/history":
                return self.send_json(self.server.history.summaries())
            match = re.fullmatch(r"/history/([1-9][0-9]{0,17})", path)
            if match:
                result = self.server.history.load(int(match[1]))
                if result is None:
                    return self.send_json({"error": "找不到该次回测"}, 404)
                return self.send_json(result)
        except (sqlite3.Error, OSError, ValueError, EOFError):
            return self.send_json({"error": "无法读取历史记录，请检查本地数据库"}, 500)
        files = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
                 '/history.css': ('history.css', 'text/css'),
                 '/style.css': ('style.css', 'text/css')}
        resource = files.get(path)
        if not resource:
            return self.send_error(404)
        name, mime = resource
        self.respond((STATIC / name).read_bytes(), mime)

    def do_POST(self):
        if self.path not in ('/run', '/preview') or self.headers.get_content_type() != 'application/json':
            return self.send_error(400)
        if self.server.data_hash is None:
            return self.send_json({"error": "本地行情不可用，可继续查看历史。恢复行情后请重启服务。"}, 503)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 1 <= size <= 4096:
                raise ValueError("请求大小错误")
            request = json.loads(self.rfile.read(size))
            if not isinstance(request, dict) or set(request) - set(engine.DEFAULT):
                raise ValueError("未知参数")
            result = engine.run(request)
            if self.path == '/run':
                result['history'] = self.server.history.save(result, self.server.data_hash, CODE_HASH)
            self.send_json(result)
        except sqlite3.Error:
            self.send_json({"error": "回测未保存，请检查本地数据库和剩余磁盘空间"}, 500)
        except (TypeError, KeyError, ValueError, AttributeError, OverflowError) as exc:
            self.send_json(dict(error=str(exc)), 400)


if __name__ == '__main__':
    try:
        server = BacktestServer(('127.0.0.1', 8721))
    except OSError:
        server = BacktestServer(('127.0.0.1', 0))
    with server:
        url = 'http://127.0.0.1:%d/' % server.server_port
        print('FA -', url, '  Ctrl+C to stop', flush=True)
        if '--no-browser' not in sys.argv:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
