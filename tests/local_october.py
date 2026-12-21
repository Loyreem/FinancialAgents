"""Opt-in checks against the original BTCUSDT file. No synthetic fallback."""
import test_engine
import test_history
from engine import minute


class October:
    full_market = True
    dates = dict(start='2026-10-01', end='2026-10-31')
    counts = [14, 15]
    net = [24.97, -8.56]
    first_preview = minute('2026-10-02') + 247


class OctoberReplay(October, test_engine.StrategyReplay):
    pass


class OctoberHistory(October, test_history.SavedReplay):
    pass
