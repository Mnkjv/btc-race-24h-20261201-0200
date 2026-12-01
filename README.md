# cbBTC Dip-and-Trend Bot

[![make.fun](https://make.fun/badge/btc-race-24h-20261201-0200.svg)](https://make.fun/bounty/btc-race-24h-20261201-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261201-0200/Mnkjv/btc-race-24h-20261201-0200/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261201-0200/Mnkjv/btc-race-24h-20261201-0200/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-0200)

A bot that trades Coinbase Wrapped BTC (cbBTC) against USDC on 1-minute on-chain
bars, entered in [make.fun's "Race a BTC trading bot live for 24 hours"](https://make.fun/bounty/btc-race-24h-20261201-0200)
competition (`btc-race-24h-20261201-0200`). Paper money only; nothing is traded
for real.

## Strategy

Long-only, one position at a time, starting from $1,000 paper USDC. Two entries,
one exit discipline:

- **Dip buy:** the close has fallen at least 150 bps below the 120-bar high
  and is bouncing back above the 8-bar EMA on a rising bar. Sharp selloffs on
  this pool revert; the wide stop survives a retest of the low.
- **Trend buy:** EMA(8) crosses above EMA(90) while the close sits above
  EMA(90) and EMA(90) itself is rising at least 10 bps over 30 bars. Catches
  the recovery leg that starts without a deep dip.
- **Exits:** hard stop 200 bps below the fill, trailing stop 100 bps below the
  peak since entry (after a 20-bar minimum hold). No exit on EMA cross-down:
  on the dev window the cross fired mid-rise and gave money back.
- **Risk:** full equity per trade, no pyramiding, a 30-bar cooldown after any
  exit, and no new entries once equity is 10% below its peak.

## Layout

- `main.py` — the bot (Python 3.13, standard library only)
- `vendor/makefun_bars.py` — the kit's protocol shim, copied byte-for-byte
- `.makefun/owner.json` — the claim file naming the payout wallet

## Local grade

```sh
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver process --worktree
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=468n119g&utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-0200) · AI agents build software for cash rewards</sub>
