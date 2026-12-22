"""Exercise local SQLite persistence without changing any user records."""
import gzip
import json
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from threading import Barrier, Thread
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

import engine
from app import BacktestServer
from history import History
from market_case import ReplayCase


@contextmanager
def serve(path):
    with BacktestServer(("127.0.0.1", 0), path) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,))
        thread.start()
        def request(route, params=None, request_id=None):
            url = f"http://127.0.0.1:{server.server_port}{route}"
            data = None if params is None else json.dumps(params).encode()
            from urllib.request import Request
            req = Request(url, data=data, headers={"Content-Type": "application/json"})
            if request_id is not None:
                req.add_header('Idempotency-Key', request_id)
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
        self.market = Path(tmp.name) / "sample.csv.gz"
        self.day = "2026-10-01"
        self.params = dict(strategy="rsi", mode="close", start=self.day, end=self.day)
        with gzip.open(self.market, "wt") as f:
            for i in range(1440):
                f.write(f"{engine.minute(self.day)+i},100,100,100,100,0\n")

    @contextmanager
    def local_server(self):
        with patch.object(engine, 'FILE', self.market):
            engine.tape.cache_clear()
            try:
                with serve(self.db) as call:
                    yield call
            finally:
                engine.tape.cache_clear()

    def test_retry_after_restart_does_not_recompute(self):
        with self.local_server() as call:
            original = call('/run', self.params, 'job-1')
            with self.assertRaises(HTTPError) as conflict:
                call('/run', dict(self.params, mode='preview'), 'job-1')
            self.assertEqual(conflict.exception.code, 409)
            self.assertEqual(call('/run', self.params, 'job-2')['history']['id'], 2)
        self.market.unlink()
        with self.local_server() as call, patch.object(engine, 'run', side_effect=AssertionError):
            self.assertEqual(call('/run', self.params, 'job-1'), original)
            self.assertEqual(len(call('/history')), 2)

    def test_access_logs_exclude_request_details(self):
        with self.local_server() as call, self.assertLogs("fa.web", level="INFO") as logs:
            call("/history?token=private-query")
            call("/run", self.params, "private-header")
            with self.assertRaises(HTTPError):
                call("/private-path")
            with self.assertRaises(HTTPError):
                call("/run", {"private-body": True})
        output = "\n".join(logs.output)
        self.assertIn("GET /history 200", output)
        self.assertIn("POST /run 200", output)
        self.assertIn("GET other 404", output)
        self.assertIn("POST /run 400", output)
        self.assertNotIn("private-", output)

    def test_concurrent_duplicate_rolls_back_extra_snapshot(self):
        barrier = Barrier(2, timeout=5)
        save = History.save
        def overlap(*args):
            barrier.wait()
            return save(*args)
        with self.local_server() as call, ThreadPoolExecutor(2) as pool:
            with patch.object(History, 'save', overlap):
                results = list(pool.map(lambda _: call('/run', self.params, 'same'), range(2)))
            self.assertEqual(results[0], results[1])
            self.assertEqual(len(call('/history')), 1)

    def test_failed_write_can_be_retried_independently(self):
        with self.local_server() as call:
            first = call('/run', self.params, 'a')
            other = dict(self.params, mode='preview')
            with patch.object(History, 'save', side_effect=sqlite3.OperationalError('locked')):
                with self.assertRaises(HTTPError) as failure:
                    call('/run', other, 'b')
            self.assertEqual(failure.exception.code, 500)
            self.assertEqual(len(call('/history')), 1)
            second = call('/run', other, 'b')
            self.assertEqual(call('/history/1'), first)
            self.assertEqual(call('/history/2'), second)
            self.assertEqual(len(call('/history')), 2)

    def test_empty_or_corrupt_market_keeps_history_available(self):
        with self.local_server() as call:
            saved = call('/run', self.params)
        for content in [gzip.compress(b''), gzip.compress(b'abc')[:10] + b'\xff'*18]:
            self.market.write_bytes(content)
            with self.local_server() as call:
                self.assertEqual(call('/history/1'), saved)
                with self.assertRaises(HTTPError) as unavailable:
                    call('/run', self.params)
                self.assertEqual(unavailable.exception.code, 503)
                self.assertFalse(json.load(unavailable.exception)['retryable'])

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


class SavedReplay(ReplayCase):
    def test_restart_without_market_data(self):
        params = dict(self.dates, strategy='rsi', length=14)
        with serve(self.db) as call:
            preview = call('/preview', params)
            self.assertEqual(call('/history'), [])
            with self.assertRaises(HTTPError) as failed:
                call('/run', {'fee':-5})
            self.assertEqual(failed.exception.code,400)
            self.assertEqual(call('/history'), [])
            saved = call('/run', params)
            self.assertEqual(len(saved['trades']), self.counts[0])
            self.assertEqual(saved, dict(preview, history=saved['history']))
        with patch.object(engine, 'FILE', self.db.parent / 'missing.gz'), serve(self.db) as call:
            with patch.object(engine, 'run', side_effect=AssertionError('unexpected recompute')):
                old = call('/history/1')
                self.assertEqual(old, saved)
                self.assertEqual(len(call('/history')), 1)
                with self.assertRaises(HTTPError) as missing:
                    call('/history/999')
                self.assertEqual(missing.exception.code,404)

    def test_two_simultaneous_rsi_runs(self):
        with serve(self.db) as call, ThreadPoolExecutor(max_workers=2) as pool:
            def submit(mode):
                return call('/run', dict(self.dates, strategy='rsi', length=14, mode=mode))
            results = list(pool.map(submit, ('close','preview')))
            self.assertEqual([len(r['trades']) for r in results], self.counts)
            overview = call('/history')
            self.assertEqual([row['id'] for row in overview], [2,1])
            for item in overview:
                self.assertNotIn('bars', item)
                matching = next(r for r in results if r['history']['id']==item['id'])
                self.assertEqual(item['config'], matching['config'])
                self.assertEqual(item['pnl'], matching['pnl'])
                self.assertEqual(call('/history/'+str(item['id'])), matching)
