import unittest
from engine import exit_price, minute, run
from market_case import ReplayCase
from signals import Signal


class Mechanics(unittest.TestCase):
    def test_stop_first(self):
        self.assertEqual(exit_price(1, 98, 104, 100, 106, 97), (98, '止损'))
        self.assertEqual(exit_price(-1, 102, 96, 100, 103, 94), (102, '止损'))

    def test_gap(self):
        self.assertEqual(exit_price(1, 98, 104, 95, 105, 94), (95, '止损'))

    def test_preview_is_read_only(self):
        sig = Signal('rsi', 14)
        for price in range(100, 120):
            sig.update(price, price, price, final=True)
        before = repr(vars(sig))
        self.assertEqual(sig.update(120, 85, 85, final=False), -1)
        self.assertEqual(repr(vars(sig)), before)
        self.assertEqual(sig.update(120, 85, 120, final=True), 0)

    def test_next_minute_and_no_lookahead(self):
        # Two tapes agree through the entry. The second has a different hour close.
        t = minute('2026-10-01')
        opts = dict(strategy='turtle', length=2, mode='preview', end='2026-10-01')
        def first(future):
            rows = []
            for i in range(1440):
                p = 100 if i < 120 else 102 if i < 122 else future
                rows.append((t+i, p, p, p, p, 0))
            return run(opts, rows)['trades'][0]
        a, b = first(90), first(120)
        self.assertEqual(a['opened'], t+121)
        self.assertEqual(a['trigger'], t+120)
        self.assertEqual(a['entry'], b['entry'])
        self.assertEqual(a['opened'], b['opened'])
        self.assertNotEqual(a['reason'], b['reason'])

    def test_bad_dates(self):
        with self.assertRaises(ValueError):
            run(dict(start='2026-10-03',end='2026-10-02'))


class StrategyReplay(ReplayCase):
    def test_rsi_regression(self):
        opts = dict(self.dates, strategy='rsi', length=14)
        closed = run(opts)
        preview = run(dict(opts, mode='preview'))
        self.assertEqual([len(closed['trades']), len(preview['trades'])], self.counts)
        self.assertAlmostEqual(closed['pnl'], self.net[0], places=2)
        self.assertAlmostEqual(preview['pnl'], self.net[1], places=2)
        self.assertEqual(preview['trades'][0]['opened'], self.first_preview)

    def test_ledger(self):
        for name, length in [('turtle',20), ('macd',9), ('rsi',14)]:
            for mode in ('preview','close'):
                r = run(dict(self.dates, strategy=name,length=length,mode=mode))
                self.assertEqual({p['side'] for p in r['trades']}, {-1,1})
                self.assertAlmostEqual(sum(p['net'] for p in r['trades']), r['pnl'])
                self.assertAlmostEqual(r['curve'][-1][1],r['equity'])
                for p in r['trades']:
                    self.assertEqual(p['opened'],p['trigger']+1)
                    self.assertGreaterEqual(p['closed'],p['opened'])
                    if mode == 'close':
                        self.assertEqual(p['opened'] % 60, 0)

    def test_no_double_charging(self):
        r = run(dict(self.dates, side='short', fee=0, slip=0))
        self.assertTrue(r['trades'])
        self.assertEqual(r['fees'], 0.)
        self.assertNotEqual(r['funding'], 0.)
        self.assertTrue(all(p['side']==-1 for p in r['trades']))
        gross = sum((p['entry']-p['price'])*p['qty'] for p in r['trades'])
        self.assertAlmostEqual(r['pnl'], gross-r['funding'])


if __name__ == '__main__':
    unittest.main()
