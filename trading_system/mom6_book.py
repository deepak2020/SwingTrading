"""
Monthly top-6 momentum PAPER book (no real orders).

Rule (the user's function, no buffer):
  * At the close of the last trading day of each month, score every OMXS30 stock by its 12-1 month
    return (close 21 trading days ago / close 252 trading days ago - 1), keeping only stocks whose
    latest close is above their 200-day average. The 6 highest scores are the target.
  * At the next trading day's open: sell every holding that is no longer in the top 6, then buy the
    new entrants with the cash, split equally (each at most 1/6 of the portfolio). Holdings that stay
    in the top 6 are kept as they are. Fewer than 6 qualifying stocks -> the rest stays in cash.
  * Costs per order: max(value x FEE_PCT, FEE_MIN) + HALF_SPREAD of the value.

Deterministic replay over the dashboard's cached dividend-adjusted daily OHLC from START.
Backtest 2010-2026 (29 OMXS30 stocks, today's members): about 16.9% a year, worst drop -38%,
no better than an equal-weight basket of the same 29 stocks (17.0%).
"""
import datetime as dt
import os

import pandas as pd

import dip_book
from dip_book import next_trading_day, session_open

TZ = dip_book.TZ

TOP_N = int(os.environ.get("MOM6_TOP_N", 6))
CAPITAL = float(os.environ.get("MOM6_CAPITAL", 100_000))
FEE_PCT = float(os.environ.get("MOM6_FEE_PCT", 0.0009))
FEE_MIN = float(os.environ.get("MOM6_FEE_MIN", 1.0))
HALF_SPREAD = float(os.environ.get("MOM6_HALF_SPREAD", 0.0005))
START = os.environ.get("MOM6_START", "2026-12-28")


def fee(v):
    return max(abs(v) * FEE_PCT, FEE_MIN)


def scores(close, upto_i):
    """12-1 month momentum of stocks above their 200-day average, using closes up to row `upto_i`."""
    hist = close.iloc[:upto_i + 1]
    if len(hist) < 252:
        return pd.Series(dtype=float)
    r = hist.iloc[-21] / hist.iloc[-252] - 1
    up = hist.iloc[-1] > hist.iloc[-200:].mean()
    return r.where(up).dropna().sort_values(ascending=False)


def month_end_days(index, now=None):
    """Trading days in `index` that are the last trading day of their month (the final data day only
    once its session has closed and the next trading day falls in a new month)."""
    days = [pd.Timestamp(x).date() for x in index]
    out = set()
    for i, d in enumerate(days):
        if i + 1 < len(days):
            if days[i + 1].month != d.month:
                out.add(d)
        elif next_trading_day(d).month != d.month and not session_open(d, now):
            out.add(d)
    return out


def simulate(close, open_, start=START, names=None, capital=None, top_n=None, now=None):
    names = names or {}
    capital = CAPITAL if capital is None else capital
    top_n = TOP_N if top_n is None else top_n
    close = close.sort_index().ffill(limit=3); open_ = open_.reindex(close.index)
    days = [pd.Timestamp(x).date() for x in close.index]
    mends = month_end_days(close.index, now)
    start_d = pd.Timestamp(start).date()
    cash, hold, trades, curve, rebal_log = capital, {}, [], [], []
    pending = None
    for i, d in enumerate(days):
        if pending is not None and d >= start_d:
            o = open_.iloc[i]
            for t in [t for t in hold if t not in pending["target"]]:           # 1) sells
                px = o.get(t)
                if pd.isna(px):
                    continue
                p = hold.pop(t); v = p["shares"] * px * (1 - HALF_SPREAD)
                cash += v - fee(v)
                trades.append({"date": d, "action": "SELL", "ticker": t, "name": names.get(t, t), "price": round(px, 2),
                               "shares": round(p["shares"], 2), "value": round(v), "pnl": round(v - fee(v) - p["cost"])})
            value = cash + sum(p["shares"] * o.get(t, close.iloc[i - 1][t]) for t, p in hold.items())
            new = [t for t in pending["target"] if t not in hold and pd.notna(o.get(t))]
            for t in new:                                                         # 2) buys
                amt = min(value / top_n, cash / max(1, len(new) - new.index(t))) if cash > 0 else 0
                if amt < 100:
                    continue
                px = o[t] * (1 + HALF_SPREAD); c = fee(amt)
                hold[t] = {"shares": (amt - c) / px, "cost": amt, "date": d, "px": px}
                cash -= amt
                trades.append({"date": d, "action": "BUY", "ticker": t, "name": names.get(t, t), "price": round(o[t], 2),
                               "shares": round((amt - c) / px, 2), "value": round(amt), "pnl": None})
            pending = None
        c = close.iloc[i]
        val = cash + sum(p["shares"] * c[t] for t, p in hold.items() if pd.notna(c.get(t)))
        if d >= start_d:
            curve.append((d, val))
        if d in mends and d >= (start_d - dt.timedelta(days=31)):
            sc = scores(close, i)
            target = list(sc.index[:top_n])
            pending = {"date": d, "target": target}
            if next_trading_day(d) >= start_d:
                rebal_log.append({"date": d, "target": [names.get(t, t) for t in target]})
    last = close.iloc[-1]
    positions = [{"ticker": t, "name": names.get(t, t), "bought": p["date"], "buy_px": round(p["px"], 2), "shares": round(p["shares"], 2),
                  "last": round(float(last[t]), 2), "value": round(p["shares"] * float(last[t])),
                  "ret_pct": round((float(last[t]) / p["px"] - 1) * 100, 2), "pnl": round(p["shares"] * float(last[t]) - p["cost"])}
                 for t, p in hold.items()]
    total = cash + sum(p["value"] for p in positions)
    live_sc = scores(close, len(close) - 1)
    orders = []
    if pending is not None:
        tgt = pending["target"]
        orders = ([{"action": "SELL", "name": names.get(t, t), "why": "dropped out of the top 6"} for t in hold if t not in tgt] +
                  [{"action": "BUY", "name": names.get(t, t), "why": "new in the top 6"} for t in tgt if t not in hold])
    ranking = [{"rank": k + 1, "ticker": t, "name": names.get(t, t), "mom_pct": round(float(v) * 100, 1), "held": t in hold}
               for k, (t, v) in enumerate(live_sc.items())]
    nm = next_trading_day(days[-1])
    while next_trading_day(nm).month == nm.month:
        nm = next_trading_day(nm)
    next_reb = days[-1] if (next_trading_day(days[-1]).month != days[-1].month) else nm
    return {"start": start_d, "as_of": days[-1], "capital": capital, "cash": round(cash), "total": round(total),
            "ret_pct": round((total / capital - 1) * 100, 2), "positions": positions, "trades": trades, "orders": orders,
            "orders_for": next_trading_day(days[-1]) if pending is not None else None,
            "target_next": [names.get(t, t) for t in pending["target"]] if pending is not None else None, "ranking": ranking, "rebalances": rebal_log,
            "next_rebalance": next_reb, "live": session_open(days[-1], now), "curve": curve, "top_n": top_n}
