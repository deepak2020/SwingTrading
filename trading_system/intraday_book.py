"""
Intraday gap-down fade PAPER book (no real orders).

Rules (backtested 2009-2026 on the 29 OMXS30 stocks, see README):
  * At the open, a stock whose open is at least GAP_THRESHOLD (2%) below yesterday's close is a buy.
  * Optional market filter (INTRADAY_FILTER):
      none      - every gap-down (default)
      min2      - only on days when at least 2 OMXS30 stocks gap down >= the threshold
      mkt_down  - only when the market opens lower (median opening gap of the 29 stocks < 0)
  * Buy at the open (opening auction), POSITION_SEK (20,000) each, at most MAX_TRADES (5) a day, biggest
    gaps first; sell everything at the close (closing auction) the same day. Nothing is held overnight.
  * Skip a stock that gapped on its OWN news (report that morning, profit warning, downgrade): since 2015
    those gaps have not bounced (this needs a human check; it is not automated here).
  * Costs: brokerage max(value x FEE_PCT, FEE_MIN) per order + HALF_SPREAD of the value per order.

Deterministic replay over the dashboard's cached daily OHLC from START, so nothing is stored.
Today's row is 'live' until the close: P&L is shown at the latest price.
"""
import datetime as dt
import os
from zoneinfo import ZoneInfo

import pandas as pd

GAP_THRESHOLD = float(os.environ.get("INTRADAY_GAP", 0.02))
MAX_TRADES = int(os.environ.get("INTRADAY_MAX_TRADES", 5))
POSITION_SEK = float(os.environ.get("INTRADAY_POSITION_SEK", 20_000))
FILTER = os.environ.get("INTRADAY_FILTER", "none")
FEE_PCT = float(os.environ.get("INTRADAY_FEE_PCT", 0.0009))
FEE_MIN = float(os.environ.get("INTRADAY_FEE_MIN", 1.0))
HALF_SPREAD = float(os.environ.get("INTRADAY_HALF_SPREAD", 0.0005))
START = os.environ.get("INTRADAY_START", "2026-12-28")
TZ = ZoneInfo("Europe/Stockholm")
CLOSE_TIME = dt.time(17, 30)
FILTER_LABELS = {"none": "no filter", "min2": "≥2 stocks gapped", "mkt_down": "market opens lower"}


def fee(value):
    return max(value * FEE_PCT, FEE_MIN)


def _day_context(gaps, threshold):
    g = gaps.dropna()
    return {"n_gapped": int((g <= -threshold).sum()), "median_gap": float(g.median()) if len(g) else 0.0}


def passes(ctx, filt):
    if filt == "min2":
        return ctx["n_gapped"] >= 2
    if filt == "mkt_down":
        return ctx["median_gap"] < 0
    return True


def simulate(close, open_, start=START, names=None, threshold=None, max_trades=None, per=None, filt=None, now=None):
    """Replay from `start`. If the last data day is today and before the close, it is returned as 'live'."""
    threshold = GAP_THRESHOLD if threshold is None else threshold
    max_trades = MAX_TRADES if max_trades is None else max_trades
    per = POSITION_SEK if per is None else per
    filt = FILTER if filt is None else filt
    names = names or {}
    now = now or dt.datetime.now(TZ)
    close = close.sort_index(); open_ = open_.reindex(close.index)
    prev = close.shift(1)
    gaps = open_ / prev - 1
    start_d = pd.Timestamp(start).date()
    trades, live = [], None
    days = list(close.index)
    for i, ts in enumerate(days):
        d = pd.Timestamp(ts).date()
        if d < start_d or i == 0:
            continue
        g = gaps.iloc[i]
        ctx = _day_context(g, threshold)
        is_live = (i == len(days) - 1) and d == now.date() and now.time() < CLOSE_TIME
        cand = g[(g <= -threshold) & open_.iloc[i].notna() & prev.iloc[i].notna()].sort_values()
        picks = list(cand.index[:max_trades]) if passes(ctx, filt) else []
        rows = []
        for t in picks:
            buy = float(open_.iloc[i][t]) * (1 + HALF_SPREAD)
            last = float(close.iloc[i][t])
            sell = last * (1 - HALF_SPREAD)
            r = sell / buy - 1
            v1 = per * (1 + r)
            pnl = per * r - fee(per) - fee(v1)
            rows.append({"date": d, "ticker": t, "name": names.get(t, t), "gap_pct": round(float(g[t]) * 100, 2),
                         "buy_px": round(buy, 2), "last_px": round(last, 2), "ret_pct": round(r * 100, 2), "pnl": round(pnl, 0),
                         "shares": int(per // float(open_.iloc[i][t]))})
        if is_live:
            live = {"date": d, "ctx": ctx, "passes": passes(ctx, filt), "positions": rows, "skipped": [names.get(t, t) for t in cand.index[max_trades:]],
                    "pnl": round(sum(r["pnl"] for r in rows), 0)}
        else:
            trades.extend(rows)
    realized = sum(t["pnl"] for t in trades)
    return {"start": start_d, "as_of": pd.Timestamp(days[-1]).date(), "filter": filt, "trades": trades, "live": live,
            "realized": realized, "won": sum(1 for t in trades if t["pnl"] > 0), "days_traded": len({t["date"] for t in trades}),
            "params": {"threshold_pct": round(threshold * 100, 1), "max_trades": max_trades, "per": per,
                       "fee_pct": round(FEE_PCT * 100, 3), "fee_min": FEE_MIN, "filter_label": FILTER_LABELS.get(filt, filt)}}


def scanner(close, open_, names=None, threshold=None, now=None):
    """Opening gap of every stock for the latest data day (today while the market is open)."""
    threshold = GAP_THRESHOLD if threshold is None else threshold
    names = names or {}
    now = now or dt.datetime.now(TZ)
    close = close.sort_index(); open_ = open_.reindex(close.index)
    d = pd.Timestamp(close.index[-1]).date()
    prev_c, o, last = close.iloc[-2], open_.iloc[-1], close.iloc[-1]
    rows = []
    for t in close.columns:
        if pd.isna(prev_c.get(t)) or pd.isna(o.get(t)):
            continue
        gap = o[t] / prev_c[t] - 1
        rows.append({"ticker": t, "name": names.get(t, t), "prev_close": round(float(prev_c[t]), 2), "open": round(float(o[t]), 2),
                     "gap_pct": round(float(gap) * 100, 2), "last": round(float(last[t]), 2),
                     "since_open_pct": round(float(last[t] / o[t] - 1) * 100, 2), "signal": bool(gap <= -threshold)})
    rows.sort(key=lambda r: r["gap_pct"])
    ctx = _day_context(open_.iloc[-1] / prev_c - 1, threshold)
    return {"date": d, "is_today": d == now.date(), "market_open": d == now.date() and now.time() < CLOSE_TIME, "rows": rows, "ctx": ctx}


def monthly(trades):
    if not trades:
        return []
    df = pd.DataFrame(trades)
    df["m"] = pd.to_datetime(df["date"]).dt.to_period("M")
    g = df.groupby("m").agg(days=("date", "nunique"), trades=("pnl", "size"), won=("pnl", lambda x: int((x > 0).sum())), pnl=("pnl", "sum"))
    return [{"month": str(k), "days": int(r.days), "trades": int(r.trades), "won": int(r.won), "pnl": round(float(r.pnl))} for k, r in g.iterrows()]
