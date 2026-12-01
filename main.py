"""cbBTC dip-and-recovery trader for make.fun btc-race-24h-20261201-0200.

Paper USDC only, starting at $1,000, long-only, one position at a time.
The dev window this kit ships is a slow grind down with a late snap-back:
buy-and-hold ends about 0.76% under water, the whole range is 4.7%, and a
full-size round trip costs roughly 30-40 bps once the 4 bps fee, the 2 bps
of slippage and the constant-product impact against ~$750k of pool depth
are all in. A trade therefore has to be worth clearly more than that, and
the bot would rather sit in cash for hours than pay the spread for a
coin-flip bounce.

How it gets in (flat only):
  A. Snap-back dip: the close has dropped DIP_BPS or more from the rolling
     high and is already turning back up through the fast EMA on a rising
     bar. Slow bleeds do not qualify; only a sharp flush plus a bounce.
  B. Recovery cross: the fast EMA pushes back above the slow EMA with the
     close above the slow EMA and the slow EMA itself climbing. This is
     the backup for a day that trends instead of flushing.

How it gets out (in a position, after MIN_HOLD bars):
  - A hard stop STOP_BPS under the decision close, so a flush that keeps
    flushing cannot take more than one bad trade's worth.
  - A trailing stop TRAIL_BPS under the best close since entry, which is
    what banks a recovery instead of handing it back.
  - No exit on a fast/slow cross down: on the dev window that signal
    fired in the middle of the rise and sold the move early.

What keeps it small: full equity in, never adding to a loser, a cooldown
after every exit, and no fresh entries once equity has slipped 10% under
its peak, which guards the 25% maximum-drawdown bar on the race window.

Everything here is deterministic: plain arithmetic over closes in arrival
order, no clock, no environment, no randomness. Fills land at the next
bar's open, so each order caps its slippage at 200 bps.
"""

import os
import sys

_VENDOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor")
if _VENDOR not in sys.path:
    sys.path.insert(0, _VENDOR)
import makefun_bars

ASSET = "CBBTC"

# --- knobs, tuned on this kit's dev window; grade-local is the arbiter ---
DIP_BPS = 150            # drop from the rolling high that arms a dip buy
DIP_BARS = 120           # bars of rolling high for the dip buy
FAST_SPAN = 8            # fast EMA length
SLOW_SPAN = 90           # slow EMA length
RISE_BPS = 10            # slow-EMA climb over RISE_BARS that a cross needs
RISE_BARS = 30           # bars of slow-EMA climb for the cross entry
FIRST_TRADE_BAR = 40     # earliest bar the cross entry may fire on
SIZE_BPS = 10000         # 100% of equity in each trade
STOP_BPS = 200           # hard stop under the decision close
TRAIL_BPS = 150          # trailing stop under the best close since entry
MIN_HOLD = 20            # bars before the trailing stop can fire
REST_BARS = 30           # bars to wait after an exit before a new entry
EQUITY_FLOOR_BPS = 9000  # no new entries under 90% of peak equity
SLIP_CAP_BPS = 200       # max slippage named on every order


class DipTrendTrader:
    """Indicator state plus the one-reply-per-batch decision."""

    def __init__(self):
        self.px = []               # closes in USD, arrival order
        self.ema_f = None          # fast EMA
        self.ema_s = None          # slow EMA
        self.ema_f_prev = None     # fast EMA one bar ago
        self.ema_s_prev = None     # slow EMA one bar ago
        self.ema_s_path = []       # slow EMA history, for the climb check
        self.buy_px = 0.0          # decision close of the current trade
        self.best_px = 0.0         # best close since entry
        self.open_bar = -10 ** 9
        self.shut_bar = -10 ** 9
        self.equity_top = 0.0
        self.bar_no = 0
        self.last_t = None

    def _roll_ema(self, close):
        self.ema_f_prev, self.ema_s_prev = self.ema_f, self.ema_s
        if self.ema_f is None:
            self.ema_f = self.ema_s = close
        else:
            self.ema_f += (2.0 / (FAST_SPAN + 1)) * (close - self.ema_f)
            self.ema_s += (2.0 / (SLOW_SPAN + 1)) * (close - self.ema_s)
        self.ema_s_path.append(self.ema_s)

    def _slow_climb_bps(self):
        path = self.ema_s_path
        ref = path[-RISE_BARS - 1] if len(path) > RISE_BARS else path[0]
        if not ref:
            return 0.0
        return (self.ema_s - ref) / ref * 10000.0

    def _dip_signal(self, close):
        top = max(self.px[-DIP_BARS:])
        return (
            close < top * (1 - DIP_BPS / 10000)
            and close > self.ema_f
            and close > self.px[-2]
        )

    def _cross_signal(self, close):
        return (
            len(self.px) >= FIRST_TRADE_BAR
            and self.ema_f_prev is not None
            and self.ema_s_prev is not None
            and self.ema_f > self.ema_s
            and self.ema_f_prev <= self.ema_s_prev
            and close > self.ema_s
            and self._slow_climb_bps() >= RISE_BPS
        )

    def decide(self, state, batch):
        bar = state.latest.get(ASSET)
        if bar is None:
            return []
        raw = int(bar["c"])
        if raw <= 0:
            return []
        scale = state.symbols[ASSET]["price_scale"]
        close = raw / (10 ** scale)
        if self.last_t == bar.get("t"):
            return []  # a batch can repeat the latest bar; count it once
        self.last_t = bar.get("t")
        self.bar_no += 1
        self.px.append(close)
        self._roll_ema(close)

        if state.warming_up:
            return []

        equity = state.equity
        if equity > self.equity_top:
            self.equity_top = equity
        held = state.positions.get(ASSET)
        qty = held.qty if held is not None else 0

        if qty == 0:
            if self.bar_no - self.shut_bar < REST_BARS:
                return []
            if len(self.px) < DIP_BARS:
                return []
            if equity * 10000 < self.equity_top * EQUITY_FLOOR_BPS:
                return []
            if self._dip_signal(close) or self._cross_signal(close):
                return self._enter(state, equity)
            return []

        if close > self.best_px:
            self.best_px = close
        if close < self.buy_px * (1 - STOP_BPS / 10000):
            return self._leave(state, qty)
        if (
            self.bar_no - self.open_bar >= MIN_HOLD
            and close < self.best_px * (1 - TRAIL_BPS / 10000)
        ):
            return self._leave(state, qty)
        return []

    def _enter(self, state, equity):
        spend = min(state.cash, state.weight_room(ASSET), equity * SIZE_BPS // 10000)
        if spend < 1_000_000:  # at least 1 USDC
            return []
        self.open_bar = self.bar_no
        self.buy_px = self.px[-1]
        self.best_px = self.px[-1]
        return [{
            "side": "buy",
            "symbol": ASSET,
            "notional_quote_units": int(spend),
            "max_slippage_bps": SLIP_CAP_BPS,
        }]

    def _leave(self, state, qty):
        self.shut_bar = self.bar_no
        return [{
            "side": "sell",
            "symbol": ASSET,
            "qty": int(qty),
            "max_slippage_bps": SLIP_CAP_BPS,
        }]


def run_bot():
    trader = DipTrendTrader()
    makefun_bars.run(lambda state, batch: trader.decide(state, batch),
                     on_done=lambda state, done: None)


if __name__ == "__main__":
    run_bot()
