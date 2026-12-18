"""Local backtest snapshots. Each row represents one completed run."""
import gzip
import hashlib
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path


DB = Path(__file__).parent / "runtime" / "backtests.sqlite"
SOURCE = "Binance BTCUSDT · 1m"


def file_hash(*files):
    digest = hashlib.sha256()
    for path in files:
        digest.update(path.read_bytes())
    return digest.hexdigest()


class History:
    def __init__(self, path=DB):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY,
                    created_utc TEXT NOT NULL,
                    source TEXT NOT NULL,
                    data_hash TEXT NOT NULL,
                    code_hash TEXT NOT NULL,
                    strategy TEXT NOT NULL,
                    config TEXT NOT NULL,
                    trade_count INTEGER NOT NULL,
                    capital REAL NOT NULL,
                    pnl REAL NOT NULL,
                    drawdown REAL NOT NULL,
                    fees REAL NOT NULL,
                    funding REAL NOT NULL,
                    snapshot BLOB NOT NULL
                )
            """)

    def connect(self):
        # The HTTP server uses separate threads. Never share an open connection.
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def save(self, result, data_hash, code_hash):
        raw = json.dumps(result, allow_nan=False, separators=(",", ":")).encode()
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        values = (stamp, SOURCE, data_hash, code_hash, result["config"]["strategy"],
                  json.dumps(result["config"]), len(result["trades"]), result["capital"],
                  result["pnl"], result["drawdown"], result["fees"], result["funding"],
                  gzip.compress(raw, compresslevel=3))
        with closing(self.connect()) as db, db:
            key = db.execute("""
                INSERT INTO runs (created_utc, source, data_hash, code_hash, strategy,
                    config, trade_count, capital, pnl, drawdown, fees, funding, snapshot)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, values).lastrowid
        return dict(id=key, created_utc=stamp, source=SOURCE,
                    data_hash=data_hash, code_hash=code_hash)

    def summaries(self):
        # Listing experiments does not need to open any charts or ledgers.
        with closing(self.connect()) as db:
            rows = db.execute("""
                SELECT id, created_utc, source, data_hash, code_hash, config,
                       trade_count, capital, pnl, drawdown, fees, funding
                FROM runs ORDER BY id DESC
            """)
            return [dict(row, config=json.loads(row["config"])) for row in rows]

    def load(self, key):
        with closing(self.connect()) as db:
            row = db.execute("""
                SELECT id, created_utc, source, data_hash, code_hash, snapshot
                FROM runs WHERE id = ?
            """, (key,)).fetchone()
        if row is None:
            return None
        meta = dict(row)
        result = json.loads(gzip.decompress(meta.pop("snapshot")))
        return dict(result, history=meta)
