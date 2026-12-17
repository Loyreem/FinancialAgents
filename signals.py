"""Signals only. A preview never changes the state of completed bars."""
from collections import deque


class Signal:
    def __init__(self, name, length):
        self.name = name
        self.length = length
        self.highs = deque(maxlen=length)
        self.lows = deque(maxlen=length)
        self.close = None
        self.fast = self.slow = self.gap = self.gain = self.loss = 0.
        self.count = 0

    def update(self, high, low, close, *, final):
        def ema(old, value, period):
            return old + 2 / (period + 1) * (value - old)

        n = self.length
        prev = self.close if self.close is not None else close
        fast = ema(self.fast, close, 12) if self.count else close
        slow = ema(self.slow, close, 26) if self.count else close
        gap = ema(self.gap, fast - slow, n)
        diff = fast - slow - gap
        prior = self.fast - self.slow - self.gap
        # Wilder's smoothed average, seeded with the first n price changes.
        k = max(1, min(n, self.count))
        gain = self.gain + (max(close - prev, 0) - self.gain) / k
        loss = self.loss + (max(prev - close, 0) - self.loss) / k

        def rsi(g, l):
            return 100 * g / (g + l) if g + l else 50

        side = 0
        if self.name == 'macd' and self.count >= 26 + n:
            side = 1 if prior <= 0 < diff else -1 if prior >= 0 > diff else 0
        elif self.name == 'rsi' and self.count > n:
            last, value = rsi(self.gain, self.loss), rsi(gain, loss)
            side = 1 if last <= 30 < value else -1 if last >= 70 > value else 0
        elif self.name == 'turtle' and self.count >= n:
            side = 1 if close > max(self.highs) else -1 if close < min(self.lows) else 0

        if final:
            self.fast, self.slow, self.gap = fast, slow, gap
            self.gain, self.loss = gain, loss
            self.close = close
            self.highs.append(high)
            self.lows.append(low)
            self.count += 1
        return side
