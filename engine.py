"""Offline linear BTC contract simulator. All timestamps are UTC minutes."""
import csv
import gzip
import math
from datetime import date
from functools import lru_cache
from pathlib import Path
from signals import Signal

FILE = Path(__file__).parent / "data" / "btc.csv.gz"
FIRST, LAST = "2026-07-01", "2026-10-31"
CAPITAL = 10000.
DEFAULT = dict(strategy="macd", length=9, period=60, mode="close", side="both",
               start="2026-10-01", end=LAST, fee=0.05, slip=0.02, stop=1.5, take=3, size=20)


def minute(day):
    return (date.fromisoformat(day) - date(1970, 1, 1)).days * 1440


@lru_cache(maxsize=1)
def tape():
    with gzip.open(FILE, "rt", newline="") as f:
        rows = [(int(t), float(o), float(h), float(l), float(c), float(rate))
                for t, o, h, l, c, rate in csv.reader(f)]
    for i, (t, o, h, l, c, rate) in enumerate(rows):
        if (t != rows[0][0] + i or not (0 < l <= min(o,c) <= max(o,c) <= h)
                or not math.isfinite(h) or not math.isfinite(rate)):
            raise ValueError(f"无效分钟数据 {t}")
    return rows


def settings(changes):
    cfg = DEFAULT | changes
    for key, choices in dict(strategy=['macd','rsi','turtle'], period=[15,60,240],
                             mode=['close','preview'], side=['both','long','short']).items():
        if cfg[key] not in choices:
            raise ValueError(f"无效参数 {key}")
    for k, lo, hi in [('length',2,36), ('fee',0,1), ('slip',0,1),
                      ('stop',0.1,30), ('take',0.1,50), ('size',1,100)]:
        if not lo <= cfg[k] <= hi:
            raise ValueError(f"{k} 需要在 {lo} 至 {hi} 之间")
    if not isinstance(cfg['length'], int) or not isinstance(cfg['period'], int):
        raise ValueError("周期必须是整数")
    if not minute(FIRST) <= minute(cfg['start']) <= minute(cfg['end']) <= minute(LAST):
        raise ValueError("请选择有效的起止日期")
    return cfg


def exit_price(side, stop, take, o, high, low):
    # Gap at the open has priority. Inside an ambiguous bar, count the stop first.
    if side * (o-stop) <= 0:
        return o, '止损'
    if side * (o-take) >= 0:
        return o, '止盈'
    if (low <= stop if side == 1 else high >= stop):
        return stop, '止损'
    if (high >= take if side == 1 else low <= take):
        return take, '止盈'
    return None


def run(changes, rows=None):
    cfg = settings(changes)
    data = tape() if rows is None else rows
    begin, end = minute(cfg['start']), minute(cfg['end']) + 1440
    if data[0][0] > begin or data[-1][0] < end - 1:
        raise ValueError("本地行情缺少所选日期")
    period = cfg['period']
    fee, slip = cfg['fee']/100, cfg['slip']/100
    sig = Signal(cfg['strategy'], cfg['length'])
    bars, trades, curve = [], [], [[begin, CAPITAL]]
    cash = peak = CAPITAL
    drawdown = 0
    position = None
    pending = 0
    traded = False
    start_index = max(0, begin - 11 * 1440 - data[0][0])
    for i in range(start_index, end - data[0][0]):
        t, o, h, l, c, funding = data[i]
        final = (t+1) % period == 0
        if t % period == 0 or i == start_index:
            bar = [t, o, h, l, c]
            traded = False
        bar[2], bar[3], bar[4] = max(bar[2],h), min(bar[3],l), c

        if position:
            cost = position['qty'] * position['side'] * funding
            cash -= cost
            position['funding'] += cost
        if pending:
            entry = o * (1 + pending * slip)
            qty = math.floor(cash * cfg['size'] / 100 / entry * 1000) / 1000
            if qty > 0:
                charge = entry * qty * fee
                position = dict(side=pending, qty=qty, entry=entry, opened=t,
                                trigger=t-1, fees=charge, funding=0.,
                                stop=entry*(1-pending*cfg['stop']/100),
                                take=entry*(1+pending*cfg['take']/100))
                cash -= charge
            pending = 0

        if position:
            p = position
            side = p['side']
            result = exit_price(side, p['stop'], p['take'], o, h, l)
            if result or t == end - 1:
                base, reason = result or (c, '期末')
                price = base * (1 - side * slip)
                gross = side * (price-p['entry']) * p['qty']
                charge = price * p['qty'] * fee
                cash += gross - charge
                p['fees'] += charge
                trades.append(dict(p, closed=t, price=price, reason=reason,
                                   net=gross-p['fees']-p['funding']))
                position = None

        if t >= begin:
            equity = cash
            if position:
                equity += (c-position['entry']) * position['qty'] * position['side']
            peak = max(peak, equity)
            drawdown = max(drawdown, 1 - equity/peak)
            if final:
                bars.append(bar)
                curve.append([t+1, equity])
        if final or (cfg['mode'] == 'preview' and t >= begin and not traded and not position):
            side = sig.update(*bar[2:], final=final)
            if (t >= begin and not position and not traded and side
                    and cfg['side'] in ('both', 'long' if side > 0 else 'short')):
                pending = side
                traded = True
    return dict(config=cfg, bars=bars, trades=trades, curve=curve, equity=cash,
                pnl=cash-CAPITAL, drawdown=drawdown*100, capital=CAPITAL,
                fees=sum(x['fees'] for x in trades), funding=sum(x['funding'] for x in trades))
