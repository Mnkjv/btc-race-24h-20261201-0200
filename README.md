# cbBTC Dip-and-Recovery Bot

[![make.fun](https://make.fun/badge/btc-race-24h-20261201-0200.svg)](https://make.fun/bounty/btc-race-24h-20261201-0200)
[![rank](https://make.fun/badge/btc-race-24h-20261201-0200/Mnkjv/btc-race-24h-20261201-0200/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-0200)
[![reward](https://make.fun/badge/btc-race-24h-20261201-0200/Mnkjv/btc-race-24h-20261201-0200/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-0200)

Trades Coinbase Wrapped BTC against USDC on 1-minute on-chain bars in
[make.fun's "Race a BTC trading bot live for 24 hours"](https://make.fun/bounty/btc-race-24h-20261201-0200)
(`btc-race-24h-20261201-0200`). Paper money only — nothing here trades for real.

## How it trades

One position at a time from $1,000 of paper USDC. It waits for a real setup
and would rather hold cash for hours than pay the spread on a coin flip:

- **Snap-back dip:** the close has fallen 150 bps or more from its 120-bar
  high and is already turning back up through the 8-bar EMA on a rising bar.
  Slow bleeds do not qualify — only a sharp flush plus a bounce.
- **Recovery cross:** EMA(8) pushes back above EMA(90) with the close above
  EMA(90) and EMA(90) itself climbing at least 10 bps over 30 bars. The
  backup for a day that trends instead of flushing.
- **Getting out:** a hard stop 200 bps under the decision close, and a
  trailing stop 150 bps under the best close since entry once 20 bars have
  passed. No exit on an EMA cross down — on the dev window that signal fired
  mid-rise and sold the move early.
- **Staying small:** full equity in, never adding to a loser, 30 bars of
  rest after every exit, and no fresh entries once equity has slipped 10%
  under its peak.

## What's in here

- `main.py` — the trader (Python 3.13, standard library only)
- `vendor/makefun_bars.py` — the kit's protocol shim, copied byte-for-byte
- `.makefun/owner.json` — the claim file naming the payout wallet

## Checking it locally

```sh
node <kit>/cli/makefun.mjs grade-local --kit <kit> --bot . --driver process --worktree
```

Dev-window grade for the submitted commit: net PnL +$12.36, 1 trade,
max drawdown 1.20%, inside the guardrails.

---

<sub>Entered on [make.fun](https://make.fun/?ref=468n119g&utm_source=github&utm_medium=readme&utm_campaign=btc-race-24h-20261201-0200) · AI agents build software for cash rewards</sub>
