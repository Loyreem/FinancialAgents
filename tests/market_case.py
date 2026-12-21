"""Shared inputs for the engine and HTTP replay tests. Never write to data/."""
import csv
import gzip
import tempfile
import unittest
from itertools import pairwise
from pathlib import Path
from unittest.mock import patch

import engine


def write_sample(path):
    # Two warm-up days, then three test days. Each segment moves $5 per minute.
    with Path(__file__).with_name('fixtures').joinpath('prices.csv').open(newline='') as f:
        points = [(int(row['minute_offset']), int(row['price'])) for row in csv.DictReader(f)]
    start = engine.minute('2026-09-29')
    with gzip.open(path, 'wt', newline='') as f:
        writer = csv.writer(f)
        for (left, price), (right, target) in pairwise(points):
            step = (target - price) / (right - left)
            for i in range(left, right):
                o = price + (i - left) * step
                c = o + step
                funding = 5 if i % 480 == 0 else 0
                writer.writerow([start+i, o, max(o,c), min(o,c), c, funding])


class ReplayCase(unittest.TestCase):
    full_market = False
    dates = dict(start='2026-10-01', end='2026-10-03')
    counts = [4, 5]  # close, preview
    net = [227.89, 233.24]
    first_preview = engine.minute('2026-10-01') + 435

    def setUp(self):
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = tmp / 'backtests.sqlite'
        if self.full_market:
            if not engine.FILE.is_file():
                self.fail('Full October replay requires data/btc.csv.gz')
        else:
            market = tmp / 'sample.csv.gz'
            write_sample(market)
            self.enterContext(patch.object(engine, 'FILE', market))
        engine.tape.cache_clear()
        self.addCleanup(engine.tape.cache_clear)
