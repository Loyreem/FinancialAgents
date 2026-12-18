"""Exercise local SQLite persistence without changing any user records."""
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

import engine
from app import BacktestServer
from history import History


@contextmanager
def serve(path):
    with BacktestServer(("127.0.0.1", 0), path) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,))
        thread.start()
        def request(route, params=None):
            url = f"http://127.0.0.1:{server.server_port}{route}"
            data = None if params is None else json.dumps(params).encode()
            from urllib.request import Request
            req = Request(url, data=data, headers={"Content-Type": "application/json"})
            with urlopen(req, timeout=10) as response:
                return json.load(response)
        try:
            yield request
        finally:
            server.shutdown()
            thread.join()


class HistoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "runtime" / "backtests.sqlite"

    def test_empty_run_round_trip(self):
        day = '2026-10-01'
        rows = [(engine.minute(day)+i, 100,100,100,100,0) for i in range(1440)]
        result = engine.run(dict(start=day,end=day), rows)
        meta = History(self.db).save(result, 'dataset1', 'model1')
        result['config']['size'] = 99
        old = History(self.db).load(meta['id'])
        self.assertEqual(old['config']['size'], 20)
        self.assertEqual(old['history'], meta)
        self.assertEqual(old['trades'], [])

    @unittest.skipUnless(engine.FILE.exists(), 'local market data required')
    def test_restart_without_market_data(self):
        with serve(self.db) as call:
            preview = call('/preview', {'strategy':'rsi', 'length':14})
            self.assertEqual(call('/history'), [])
            with self.assertRaises(HTTPError) as failed:
                call('/run', {'fee':-5})
            self.assertEqual(failed.exception.code,400)
            self.assertEqual(call('/history'), [])
            saved = call('/run', {'strategy':'rsi', 'length':14})
            self.assertEqual(saved, dict(preview, history=saved['history']))
        with patch.object(engine, 'FILE', self.db.parent / 'missing.gz'), serve(self.db) as call:
            with patch.object(engine, 'run', side_effect=AssertionError('unexpected recompute')):
                old = call('/history/1')
                self.assertEqual(old, saved)
                self.assertEqual(len(call('/history')), 1)
                with self.assertRaises(HTTPError) as missing:
                    call('/history/999')
                self.assertEqual(missing.exception.code,404)

    @unittest.skipUnless(engine.FILE.exists(), 'local market data required')
    def test_two_simultaneous_rsi_runs(self):
        with serve(self.db) as call, ThreadPoolExecutor(max_workers=2) as pool:
            def submit(mode):
                return call('/run', dict(strategy='rsi', length=14, mode=mode))
            results = list(pool.map(submit, ('close','preview')))
            self.assertEqual([len(r['trades']) for r in results], [14,15])
            overview = call('/history')
            self.assertEqual([row['id'] for row in overview], [2,1])
            for item in overview:
                self.assertNotIn('bars', item)
                matching = next(r for r in results if r['history']['id']==item['id'])
                self.assertEqual(item['config'], matching['config'])
                self.assertEqual(item['pnl'], matching['pnl'])
                self.assertEqual(call('/history/'+str(item['id'])), matching)
