"""Nailong Steady Momentum — live paper bot for predicted-stocks-week-01.

Objective: maximize annualized MPPM(gamma=10) over five NYSE sessions.
Gamma=10 punishes variance hard (approx mu - 5*sigma^2 per day), so the
optimal equity exposure is well below 100%: for a basket with ~1%/day vol
and ~0.04%/day drift, exposure near 40% maximizes the objective. We hold a
diversified ETF + mega-cap basket at ~40% of equity, trend-filtered and
inverse-volatility weighted, built in clips across sessions (also clears
the >=10 fills gate), and trimmed on the final afternoon to lock in.

Runs on the entrant's machine against https://api.predicted.gg (paper).
Prices/trend come from Yahoo Finance daily closes (predicted.gg serves no quotes).
Every race order is tagged client_order_id mf1.<commit8>.<n>.

Env: CT_API_KEY (or PREDICTED_CRED_FILE pointing at a JSON with api_key),
RACE_COMMIT8, optional PREDICTED_API_URL, STATE_FILE, DRY_RUN=1.
"""
from __future__ import annotations

import json
import math
import os
import statistics
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
COMMIT8 = os.environ.get("RACE_COMMIT8", "")
STATE_FILE = Path(os.environ.get("STATE_FILE", "pred-state.json"))
DRY = os.environ.get("DRY_RUN") == "1"

# symbol -> base weight (sums to 1 across the basket)
BASKET = {
    "SPY": 0.26, "QQQ": 0.20, "DIA": 0.10, "IWM": 0.08,
    "AAPL": 0.10, "MSFT": 0.10, "NVDA": 0.08, "JPM": 0.08,
}
TARGET_EXPOSURE = 0.40        # fraction of equity invested (gamma=10 optimum)
FINAL_TRIM_EXPOSURE = 0.15    # final session afternoon
STOP_LOSS = -0.025            # flatten a name down 2.5% from cost
MAX_NAME_FRAC = 0.14          # cap any single name at 14% of equity


def api_key() -> str:
    if os.environ.get("CT_API_KEY"):
        return os.environ["CT_API_KEY"]
    cred = json.loads(Path(os.environ["PREDICTED_CRED_FILE"]).read_text())
    return cred["api_key"]


def api(path: str, payload: dict | None = None) -> dict:
    req = urllib.request.Request(
        API + path,
        data=None if payload is None else json.dumps(payload).encode(),
        method="GET" if payload is None else "POST",
        headers={"Authorization": f"Bearer {api_key()}",
                 "Content-Type": "application/json", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def daily_closes(symbol: str) -> list[float]:
    """Daily closes from Yahoo Finance chart API (no key needed)."""
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=6mo&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        doc = json.loads(r.read())
    closes = doc["chart"]["result"][0]["indicators"]["quote"][0]["close"]
    return [float(c) for c in closes if c]


def target_weights() -> dict[str, float]:
    """Inverse-vol weights, halved when price is below its 50-day mean."""
    raw: dict[str, float] = {}
    for sym, base in BASKET.items():
        try:
            closes = daily_closes(sym)
        except Exception as e:  # keep base weight if feed fails
            print(f"{sym}: price feed failed ({e}), base weight")
            raw[sym] = base
            continue
        if len(closes) < 55:
            raw[sym] = base
            continue
        rets = [math.log(closes[i] / closes[i - 1]) for i in range(len(closes) - 20, len(closes))]
        vol = statistics.pstdev(rets) or 0.01
        trend = 1.0 if closes[-1] > sum(closes[-50:]) / 50 else 0.5
        raw[sym] = base * trend / max(vol, 0.004)
        print(f"{sym}: close={closes[-1]:.2f} vol20={vol:.4f} trend={trend}")
    total = sum(raw.values())
    return {s: w / total for s, w in raw.items()}


def session_phase(now: datetime) -> tuple[str, float]:
    """(phase, exposure) by NYSE session date (UTC dates of race week)."""
    d = now.strftime("%Y-%m-%d")
    if d <= "2026-12-28":
        return "build-1", TARGET_EXPOSURE * 0.6   # first clips
    if d == "2026-12-29":
        return "build-2", TARGET_EXPOSURE          # top up to full target
    if d == "2026-12-30":
        # trim after 19:00 UTC (14:00 ET) on the final session
        return ("trim", FINAL_TRIM_EXPOSURE) if now.hour >= 19 else ("hold", TARGET_EXPOSURE)
    return "done", 0.0


def main() -> int:
    if len(COMMIT8) != 8:
        print("RACE_COMMIT8 must be the first 8 hex chars of the submitted commit")
        return 1
    state = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {"n": 0, "phases_done": []}
    now = datetime.now(timezone.utc)
    phase, exposure = session_phase(now)
    print(f"{now.isoformat()} phase={phase} exposure={exposure:.2f}")
    if phase in state["phases_done"] and phase != "hold":
        print("phase already executed; nothing to do")
        return 0

    account = api("/v1/account")
    equity = float(account["equity"])
    cash = float(account.get("cash") or 0)
    if equity <= 0 or cash < 0:
        print(f"account guard: equity={equity} cash={cash}, refusing to trade")
        return 1
    positions = {p["symbol"]: p for p in api("/v1/positions").get("items", [])}
    print(f"equity={equity:.2f} positions={ {s: p.get('qty') for s, p in positions.items()} }")

    weights = target_weights()
    orders: list[tuple[str, str, float]] = []  # symbol, side, notional
    for sym, w in weights.items():
        target_usd = min(equity * exposure * w, equity * MAX_NAME_FRAC)
        pos = positions.get(sym, {})
        held_usd = float(pos.get("market_value") or 0)
        cost = float(pos.get("avg_cost") or 0)
        mark = float(pos.get("mark_price") or 0)
        if held_usd > 0 and cost > 0 and mark > 0 and mark / cost - 1 <= STOP_LOSS:
            orders.append((sym, "sell", held_usd))  # hard stop
            print(f"{sym}: stop-loss {mark/cost-1:.2%}, flatten")
            continue
        diff = target_usd - held_usd
        if abs(diff) >= 300:  # ignore dust rebalances
            orders.append((sym, "buy" if diff > 0 else "sell", abs(diff)))

    for sym, side, notional in orders:
        state["n"] += 1
        body = {
            "client_order_id": f"mf1.{COMMIT8}.{state['n']}",
            "symbol": sym, "asset_class": "stock", "side": side,
            "type": "market", "notional": f"{notional:.2f}", "time_in_force": "day",
        }
        print("ORDER", body)
        if not DRY:
            print(" ->", json.dumps(api("/v1/orders", body))[:300])
    if not DRY:
        state["phases_done"].append(phase)
        STATE_FILE.write_text(json.dumps(state, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
