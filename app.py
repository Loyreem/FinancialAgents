"""Local-only backtest demo. No exchange connection or AI credentials."""
import json
import logging
import re
import sqlite3
import sys
import webbrowser
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import engine
from history import History, file_hash
from settings import DB_FILE, ROOT, STATIC_DIR, log_level

LOG = logging.getLogger("fa.web")
LOG.addHandler(logging.NullHandler())
CODE_HASH = file_hash(Path(engine.__file__), ROOT / "signals.py")


class BacktestServer(ThreadingHTTPServer):
    def __init__(self, address, database=DB_FILE):
        self.history = History(database)
        self.data_hash = None
        if engine.FILE.is_file():
            try:
                digest = file_hash(engine.FILE)
                if engine.tape():
                    self.data_hash = digest
            except (OSError, ValueError, EOFError, zlib.error):
                self.data_hash = None
        super().__init__(address, Handler)


class Handler(BaseHTTPRequestHandler):
    def log_request(self, code="-", size="-"):
        # Never print raw request lines, query strings, headers or request bodies.
        method = self.command if self.command in ("GET", "POST") else "OTHER"
        path = getattr(self, "path", "").partition("?")[0]
        route = path if path in ("/", "/run", "/preview", "/history") else "other"
        if path.startswith("/history/"):
            route = "/history/*"
        level = logging.INFO
        if isinstance(code, int) and code >= 400:
            level = logging.ERROR if code >= 500 else logging.WARNING
        LOG.log(level, "%s %s %s", method, route, code)

    def log_error(self, format, *args):
        # send_error also calls log_request with the status code.
        pass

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
        except (sqlite3.Error, OSError, ValueError, EOFError, zlib.error):
            return self.send_json({"error": "无法读取历史记录，请检查本地数据库"}, 500)
        files = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'),
                 '/history.css': ('history.css', 'text/css'),
                 '/style.css': ('style.css', 'text/css')}
        resource = files.get(path)
        if not resource:
            return self.send_error(404)
        name, mime = resource
        self.respond((STATIC_DIR / name).read_bytes(), mime)

    def replay(self, request_id, request):
        saved = self.server.history.for_request(request_id)
        if saved is None:
            return False
        if saved["config"] != engine.settings(request):
            self.send_json({"error": "同一请求编号不能用于不同的回测参数"}, 409)
        else:
            self.send_json(saved)
        return True

    def do_POST(self):
        if self.path not in ('/run', '/preview') or self.headers.get_content_type() != 'application/json':
            return self.send_error(400)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 1 <= size <= 4096:
                raise ValueError("请求大小错误")
            request = json.loads(self.rfile.read(size))
            if not isinstance(request, dict) or set(request) - set(engine.DEFAULT):
                raise ValueError("未知参数")
            request_id = self.headers.get("Idempotency-Key")
            if request_id is not None:
                if self.path != '/run' or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", request_id):
                    raise ValueError("无效回测请求编号")
                if self.replay(request_id, request):
                    return
            if self.server.data_hash is None:
                return self.send_json({"error": "本地行情不可用，可继续查看历史。恢复行情后请重启服务。",
                                       "retryable": False}, 503)
            result = engine.run(request)
            if self.path == '/run':
                try:
                    result['history'] = self.server.history.save(
                        result, self.server.data_hash, CODE_HASH, request_id)
                except sqlite3.IntegrityError:
                    # A concurrent copy may have committed between lookup and save.
                    if request_id and self.replay(request_id, request):
                        return
                    raise
            self.send_json(result)
        except sqlite3.Error:
            self.send_json({"error": "无法确认保存结果，请检查本地数据库和剩余磁盘空间"}, 500)
        except (TypeError, KeyError, ValueError, AttributeError, OverflowError) as exc:
            self.send_json(dict(error=str(exc)), 400)


if __name__ == '__main__':
    logging.basicConfig(level=log_level(), format="%(asctime)s %(levelname)s %(name)s %(message)s")
    try:
        server = BacktestServer(('127.0.0.1', 8721))
    except OSError:
        server = BacktestServer(('127.0.0.1', 0))
    with server:
        url = 'http://127.0.0.1:%d/' % server.server_port
        print('FA -', url, '  Ctrl+C to stop', flush=True)
        if server.data_hash is None:
            LOG.warning("Market data unavailable. Saved history remains accessible.")
        if '--no-browser' not in sys.argv:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
