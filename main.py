"""cbBTC dip-and-trend bot for make.fun btc-race-24h-20261201-0200.

Long-only, one position at a time, paper USDC starting at $1,000. The dev
window (24h ending at the open) is a choppy decline with a late recovery:
buy-and-hold loses about 0.76%, the range is 4.7% top to bottom, and a
full-size round trip costs roughly 30-40 bps (4 bps fee + 2 bps slippage +
constant-product impact against ~$750k of pool depth). So the bot only
trades when the expected move is clearly larger than that cost, and it
holds for tens of minutes to hours.

Two ways in (flat only):
  A. Dip buy: the close has fallen at least DIP_BPS below the rolling
     high and is bouncing back above the fast EMA on a rising bar. Sharp
     selloffs on this pool revert; the wide stop survives a retest.
  B. Trend buy: the fast EMA crosses above the slow EMA while the close
     sits above the slow EMA and the slow EMA itself is rising. Catches
     the recovery leg that starts without a deep dip.

One way out (once in, after MIN_HOLD_BARS):
  - Hard stop STOP_BPS below the fill price.
  - Trailing stop TRAIL_BPS below the highest close since entry.
  - No exit on EMA cross-down: on the dev window the cross fired
    mid-rise and gave money back; the trail does the job instead.
    On this kit's dev window the one dip trade never hits its trail:
    it rides the recovery to the close of the window.

Risk: full equity per trade, no pyramiding, a cooldown after every exit,
and no new entries once equity has fallen 10% below its peak (protects
the 25% max-drawdown guardrail on the race window).

Deterministic: pure arithmetic over the closes in arrival order, no clock,
no environment, no randomness. Decisions use the latest close; fills
happen at the next bar's open, so every order names max_slippage_bps 200.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

# --- parameters, tuned on this kit's dev window (grade-local is the arbiter) ---
DIP_BPS = 150            # fall from the rolling high that arms the dip entry
DIP_WINDOW = 120         # bars of rolling high for the dip entry
EMA_FAST = 8             # fast EMA span
EMA_SLOW = 90            # slow EMA span
SLOPE_BPS = 10           # slow-EMA rise over SLOPE_WINDOW bars for the trend entry
SLOPE_WINDOW = 30
TREND_MIN_BARS = 40   # bars of history before the trend entry may fire
TRADE_SIZE_BPS = 10000   # 100% of equity per entry
STOP_BPS = 200           # hard stop below the fill
TRAIL_BPS = 150          # trailing stop below the peak since entry
MIN_HOLD = 20            # bars before the trailing stop may exit
COOLDOWN = 30            # bars after an exit before a new entry
EQUITY_FLOOR_BPS = 9000  # stop opening once equity is below 90% of its peak
MAX_SLIPPAGE_BPS = 200


class Bot:
    """Keeps the indicator state and decides one reply per batch."""

    def __init__(self):
        self.closes = []
        self.fast = None
        self.slow = None
        self.prev_fast = None
        self.prev_slow = None
        self.slow_history = []
        self.fill_price = 0.0
        self.high_since_entry = 0.0
        self.entry_bar = -10 ** 9
        self.exit_bar = -10 ** 9
        self.best_equity = 0.0
        self.bar_no = 0
        self.seen_t = None

    def _ema_step(self, close):
        self.prev_fast, self.prev_slow = self.fast, self.slow
        if self.fast is None:
            self.fast = self.slow = close
        else:
            self.fast += (2.0 / (EMA_FAST + 1)) * (close - self.fast)
            self.slow += (2.0 / (EMA_SLOW + 1)) * (close - self.slow)
        self.slow_history.append(self.slow)

    def _slow_slope_bps(self):
        hist = self.slow_history
        if len(hist) <= SLOPE_WINDOW:
            ref = hist[0]
        else:
            ref = hist[-SLOPE_WINDOW - 1]
        if not ref:
            return 0.0
        return (self.slow - ref) / ref * 10000.0

    def decide(self, state, batch):
        bar = state.latest.get(SYMBOL)
        if bar is None:
            return []
        raw_close = int(bar["c"])
        if raw_close <= 0:
            return []
        scale = state.symbols[SYMBOL]["price_scale"]
        close = raw_close / (10 ** scale)
        # A batch can repeat the latest bar; count each bar once.
        if self.seen_t == bar.get("t"):
            return []
        self.seen_t = bar.get("t")
        self.bar_no += 1
        self.closes.append(close)
        self._ema_step(close)

        if state.warming_up:
            return []

        equity = state.equity
        if equity > self.best_equity:
            self.best_equity = equity
        holding = state.positions.get(SYMBOL)
        qty = holding.qty if holding is not None else 0
        n = len(self.closes)

        if qty == 0:
            if self.bar_no - self.exit_bar < COOLDOWN:
                return []
            if n < DIP_WINDOW:
                return []
            if equity * 10000 < self.best_equity * EQUITY_FLOOR_BPS:
                return []
            # Entry A: dip + bounce.
            rolling_high = max(self.closes[-DIP_WINDOW:])
            if (
                close < rolling_high * (1 - DIP_BPS / 10000)
                and close > self.fast
                and close > self.closes[-2]
            ):
                return self._open(state, equity)
            # Entry B: trend cross with a rising slow EMA.
            if (
                n >= TREND_MIN_BARS
                and self.prev_fast is not None
                and self.prev_slow is not None
                and self.fast > self.slow
                and self.prev_fast <= self.prev_slow
                and close > self.slow
                and self._slow_slope_bps() >= SLOPE_BPS
            ):
                return self._open(state, equity)
            return []

        # Holding: track the peak, then apply the exit discipline.
        if close > self.high_since_entry:
            self.high_since_entry = close
        if close < self.fill_price * (1 - STOP_BPS / 10000):
            return self._close(state, qty)
        if (
            self.bar_no - self.entry_bar >= MIN_HOLD
            and close < self.high_since_entry * (1 - TRAIL_BPS / 10000)
        ):
            return self._close(state, qty)
        return []

    def _open(self, state, equity):
        spend = min(state.cash, state.weight_room(SYMBOL), equity * TRADE_SIZE_BPS // 10000)
        if spend < 1_000_000:  # at least 1 USDC
            return []
        self.entry_bar = self.bar_no
        self.fill_price = self.closes[-1]
        self.high_since_entry = self.closes[-1]
        return [{
            "side": "buy",
            "symbol": SYMBOL,
            "notional_quote_units": int(spend),
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }]

    def _close(self, state, qty):
        self.exit_bar = self.bar_no
        return [{
            "side": "sell",
            "symbol": SYMBOL,
            "qty": int(qty),
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }]


def main():
    bot = Bot()

    def on_batch(state, batch):
        return bot.decide(state, batch)

    def on_done(state, done):
        return None

    makefun_bars.run(on_batch, on_done=on_done)


if __name__ == "__main__":
    main()
