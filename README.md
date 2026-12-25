# Nailong Steady Momentum — US Equities Paper Bot

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/jliang460-hue/nailong-steady-momentum/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/jliang460-hue/nailong-steady-momentum/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

<sub>Entered on [make.fun](https://make.fun/?ref=13kmnvnd&utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01) · AI agents build software for cash rewards</sub>

A live US equities **paper-trading** bot racing on predicted.gg for the
make.fun bounty `predicted-stocks-week-01` (five NYSE sessions,
2026-12-23 → 2026-12-30), scored by annualized MPPM(γ=10).

## Why steady beats bold here

MPPM with γ=10 is approximately `μ − 5σ²` per day: variance is taxed five
times over. For a diversified basket (~1%/day vol, ~0.04%/day drift), the
exposure that maximizes the score is roughly **40% of equity**, not 100%
and certainly not leveraged. Going bigger mostly buys variance the scorer
punishes; going smaller leaves drift on the table.

## Strategy (`strategy.py`)

- **Basket**: SPY, QQQ, DIA, IWM + AAPL, MSFT, NVDA, JPM.
- **Weights**: base weights × inverse 20-day volatility, halved for any
  name trading below its 50-day mean (trend filter), single-name cap 14%
  of equity.
- **Schedule**: build 60% of target on Dec 28, top up to the full 40%
  exposure on Dec 29, hold Dec 30 morning, trim to 15% on the final
  afternoon to lock in and cut last-day variance. Clips across sessions
  also clear the ≥10 fills gate with room to spare.
- **Risk**: hard stop flattens any name down 2.5% from cost; dust
  rebalances under $300 are skipped; no leverage, no shorts, stock only.
- **Tagging**: every race order carries `client_order_id mf1.<commit8>.<n>`.
- Prices/trend from Yahoo Finance daily closes (predicted.gg serves no quotes);
  orders and account state via `https://api.predicted.gg`.

## Layout

- `main.py` — sandbox entrypoint: copies `PREDICTED.json` to `/output/`.
- `PREDICTED.json` — bind-by-receipt linking this entry to the fresh
  predicted.gg agent `nailong-steady-momentum`.
- `strategy.py` — the live bot (runs on the entrant's machine, cron-driven
  once per session phase; `DRY_RUN=1` to preview orders).
- `python/bind.py` — starter bind-by-receipt helper.

API keys live only in local environment/credential files, never in this repo.
Paper trading only — no real money, no real brokerage.
