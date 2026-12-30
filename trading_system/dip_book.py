"""
Weekly dip-reversal PAPER book (no real orders).

Rules (backtested Dec 2008 - Nov 2026 on the 29 OMXS30 stocks, see README):
  * Signal: on the last trading day of each week, a stock whose close is at least DIP_THRESHOLD (7%)
    below its close at the end of the previous week.
  * Buy: at the next trading day's open, POSITION_SEK (20,000) per stock, at most MAX_POSITIONS (5)
    at a time; if more stocks signal than there are free slots, the biggest drops are taken first.
  * Sell at the next trading day's open after any close where:
      - the close is above the stock's 10-day average (target), or
      - the close is STOP_LOSS (7%) or more below the buy price (stop), or
      - the position has been held MAX_HOLD_DAYS (10) trading days (time limit).
  * Costs: brokerage max(value x FEE_PCT, FEE_MIN) per order (Nordea online: 0.09%, min 1 kr) plus
    HALF_SPREAD of the value per order.

The book is a deterministic replay over real daily prices from START onwards, so it needs no stored
state: every page load recomputes it from the dividend-adjusted OHLC the dashboard already fetches.
Prices are dividend-adjusted, so ex-dividend drops do not create false signals; shown buy prices
can differ slightly from the raw prices on the day.
"""
import datetime as dt
import os

import pandas as pd
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Stockholm")
CLOSE_TIME = dt.time(17, 30)
DIP_THRESHOLD = float(os.environ.get("DIP_THRESHOLD", 0.07))
STOP_LOSS = float(os.environ.get("DIP_STOP_LOSS", 0.07))
MAX_HOLD_DAYS = int(os.environ.get("DIP_MAX_HOLD_DAYS", 10))
MAX_POSITIONS = int(os.environ.get("DIP_MAX_POSITIONS", 5))
POSITION_SEK = float(os.environ.get("DIP_POSITION_SEK", 20_000))
FEE_PCT = float(os.environ.get("DIP_FEE_PCT", 0.0009))
FEE_MIN = float(os.environ.get("DIP_FEE_MIN", 1.0))
HALF_SPREAD = float(os.environ.get("DIP_HALF_SPREAD", 0.0005))
START = os.environ.get("DIP_START", "2026-12-28")       # paper book start (first possible buy day)
SMA_DAYS = 10


# --------------------------------------------------------------------------- calendar
def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    month = (h + l_ - 7 * m + 114) // 31
    day = ((h + l_ - 7 * m + 114) % 31) + 1
    return dt.date(y, month, day)


def stockholm_holidays(y):
    """Nasdaq Stockholm full-day closures (main ones)."""
    e = _easter(y)
    midsummer_eve = [dt.date(y, 6, d) for d in range(19, 26) if dt.date(y, 6, d).weekday() == 4][0]
    return {dt.date(y, 1, 1), dt.date(y, 1, 6), e - dt.timedelta(days=2), e + dt.timedelta(days=1),
            dt.date(y, 5, 1), e + dt.timedelta(days=39), dt.date(y, 6, 6), midsummer_eve,
            dt.date(y, 12, 24), dt.date(y, 12, 25), dt.date(y, 12, 26), dt.date(y, 12, 31)}


def is_trading_day(d):
    return d.weekday() < 5 and d not in stockholm_holidays(d.year)


def next_trading_day(d):
    d = d + dt.timedelta(days=1)
    while not is_trading_day(d):
        d += dt.timedelta(days=1)
    return d


def _week_key(d):
    iso = d.isocalendar()
    return (iso[0], iso[1])


def session_open(d, now=None):
    """True while `d` is today in Stockholm and the 17:30 close has not happened yet (its bar is live)."""
    now = now or dt.datetime.now(TZ)
    return d == now.date() and now.time() < CLOSE_TIME


def week_end_days(index, now=None):
    """Trading days in `index` that are the last trading day of their week. The final day of the data
    counts only if no later trading day can fall in the same week (holiday-aware) and its session has
    closed: before 17:30 on that day the price is live, not the week's close."""
    days = [pd.Timestamp(x).date() for x in index]
    out = set()
    for i, d in enumerate(days):
        if i + 1 < len(days):
            if _week_key(days[i + 1]) != _week_key(d):
                out.add(d)
        elif _week_key(next_trading_day(d)) != _week_key(d) and not session_open(d, now):
            out.add(d)
    return out


# --------------------------------------------------------------------------- engine
def fee(value):
    return max(value * FEE_PCT, FEE_MIN)


def simulate(close, open_, start=START, names=None, threshold=None, stop=None, max_pos=None, per=None,
             max_hold=None, now=None):
    """Replay the rules over daily close/open DataFrames (columns = tickers) from `start`.
    Returns a dict: trades, open positions (marked at the last close), orders for the next open, summary."""
    threshold = DIP_THRESHOLD if threshold is None else threshold
    stop = STOP_LOSS if stop is None else stop
    max_pos = MAX_POSITIONS if max_pos is None else max_pos
    per = POSITION_SEK if per is None else per
    max_hold = MAX_HOLD_DAYS if max_hold is None else max_hold
    names = names or {}
    close = close.sort_index(); open_ = open_.reindex(close.index)
    sma = close.rolling(SMA_DAYS).mean()
    idx = list(close.index)
    days = [pd.Timestamp(x).date() for x in idx]
    wends = week_end_days(idx, now)
    start_d = pd.Timestamp(start).date()
    prev_wend_close = None
    pos, trades, pend_buy, pend_sell = {}, [], [], {}
    last_signal = {"date": None, "drops": {}}
    for i, d in enumerate(days):
        c_row, o_row = close.iloc[i], open_.iloc[i]
        trading = d >= start_d
        # 1) executions at today's open
        if trading:
            for t, why in list(pend_sell.items()):
                if t in pos and pd.notna(o_row.get(t)):
                    p = pos.pop(t)
                    px = float(o_row[t]) * (1 - HALF_SPREAD)
                    v1 = p["shares"] * px
                    cost = fee(v1)
                    pnl = v1 - cost - p["cost_basis"]
                    trades.append({"ticker": t, "name": names.get(t, t), "bought": p["date"], "buy_px": round(p["px"], 2),
                                   "sold": d, "sell_px": round(px, 2), "days": i - p["i0"], "reason": why,
                                   "ret_pct": round((px / p["px"] - 1) * 100, 2), "pnl": round(pnl, 0)})
                    del pend_sell[t]
            for t, drop in pend_buy:
                if t not in pos and len(pos) < max_pos and pd.notna(o_row.get(t)) and o_row[t] > 0:
                    px = float(o_row[t]) * (1 + HALF_SPREAD)
                    shares = per / px
                    pos[t] = {"date": d, "i0": i, "px": px, "shares": shares, "cost_basis": per + fee(per), "drop": drop}
            pend_buy = []
        # 2) exit checks at today's close
        if trading:
            for t, p in pos.items():
                c = c_row.get(t)
                if pd.isna(c) or t in pend_sell:
                    continue
                held = i - p["i0"]
                if pd.notna(sma.iloc[i].get(t)) and c > sma.iloc[i][t]:
                    pend_sell[t] = "target: close above 10-day average"
                elif c <= p["px"] * (1 - stop):
                    pend_sell[t] = f"stop: close {stop * 100:.0f}% below buy"
                elif held >= max_hold:
                    pend_sell[t] = f"time: {max_hold} trading days"
        # 3) weekly signal at the week's last trading day
        if d in wends:
            if prev_wend_close is not None and trading:
                drops = (c_row / prev_wend_close - 1).dropna()
                sig = drops[drops <= -threshold].sort_values()
                free = max_pos - (len(pos) - len(pend_sell))
                pend_buy = [(t, float(v)) for t, v in sig.items() if t not in pos][:max(free, 0)]
                last_signal = {"date": d, "drops": {t: float(v) for t, v in sig.items()},
                               "taken": [t for t, _ in pend_buy]}
            prev_wend_close = c_row
    last_d = days[-1]
    nxt = next_trading_day(last_d)
    open_rows = []
    for t, p in pos.items():
        c = float(close.iloc[-1][t]); s10 = sma.iloc[-1].get(t)
        val = p["shares"] * c
        open_rows.append({"ticker": t, "name": names.get(t, t), "bought": p["date"], "buy_px": round(p["px"], 2),
                          "last": round(c, 2), "ret_pct": round((c / p["px"] - 1) * 100, 2),
                          "pnl": round(val - fee(val) - p["cost_basis"], 0), "sma10": None if pd.isna(s10) else round(float(s10), 2),
                          "stop_px": round(p["px"] * (1 - stop), 2), "days": len(days) - 1 - p["i0"],
                          "sell_next_open": pend_sell.get(t)})
    buys = []
    for t, drop in pend_buy:
        c = float(close.iloc[-1][t])
        buys.append({"ticker": t, "name": names.get(t, t), "drop_pct": round(drop * 100, 1), "last": round(c, 2),
                     "approx_shares": int(per // c) if c > 0 else 0})
    realized = sum(x["pnl"] for x in trades)
    unreal = sum(x["pnl"] for x in open_rows)
    return {"start": start_d, "as_of": last_d, "next_open": nxt, "trades": trades, "open": open_rows,
            "sell_orders": [{"ticker": t, "name": names.get(t, t), "reason": r} for t, r in pend_sell.items() if t in pos],
            "buy_orders": buys, "last_signal": last_signal, "realized": realized, "unrealized": unreal,
            "capital_in_use": round(sum(p["shares"] * float(close.iloc[-1][t]) for t, p in pos.items())),
            "params": {"threshold": threshold, "stop": stop, "max_pos": max_pos, "per": per, "max_hold": max_hold,
                       "fee_pct": FEE_PCT, "fee_min": FEE_MIN}}


def monthly(trades):
    """P&L by month of sale."""
    if not trades:
        return []
    df = pd.DataFrame(trades)
    df["m"] = pd.to_datetime(df["sold"]).dt.to_period("M")
    g = df.groupby("m").agg(trades=("pnl", "size"), won=("pnl", lambda x: int((x > 0).sum())), pnl=("pnl", "sum"))
    return [{"month": str(k), "trades": int(r.trades), "won": int(r.won), "pnl": round(float(r.pnl))} for k, r in g.iterrows()]


def week_last_trading_day(d):
    """Last trading day of d's week (holiday-aware)."""
    last = d
    x = d
    while True:
        x = next_trading_day(x)
        if _week_key(x) != _week_key(d):
            return last
        last = x


def watchlist(close, held=(), names=None, threshold=None, now=None):
    """How close each stock is to a weekly dip signal.
    If the latest data day ends its week, the list is for the NEXT week (base = that close)."""
    threshold = DIP_THRESHOLD if threshold is None else threshold
    names = names or {}
    close = close.sort_index()
    days = [pd.Timestamp(x).date() for x in close.index]
    wends = week_end_days(close.index, now)
    last = days[-1]
    if last in wends:                       # week complete -> next week's triggers
        base_i, latest_i = len(days) - 1, len(days) - 1
        decision = week_last_trading_day(next_trading_day(last))
        mode = "next week"
    else:
        prev = [i for i, d in enumerate(days[:-1]) if d in wends]
        base_i, latest_i = prev[-1], len(days) - 1
        decision = week_last_trading_day(last)
        mode = "this week"
    base, latest = close.iloc[base_i], close.iloc[latest_i]
    rows = []
    for t in close.columns:
        b, c = base.get(t), latest.get(t)
        if pd.isna(b) or pd.isna(c) or b <= 0:
            continue
        wtd = c / b - 1
        trig = b * (1 - threshold)
        status = ("held" if t in held else "SIGNAL if the week closed now" if wtd <= -threshold
                  else "close (down ≥3.5%)" if wtd <= -threshold / 2 else "")
        rows.append({"ticker": t, "name": names.get(t, t), "base": round(float(b), 2), "last": round(float(c), 2),
                     "wtd_pct": round(float(wtd) * 100, 1), "trigger": round(float(trig), 2),
                     "to_trigger_pct": round(float(trig / c - 1) * 100, 1), "status": status})
    rows.sort(key=lambda r: r["wtd_pct"])
    return {"mode": mode, "live": session_open(last, now), "base_date": days[base_i], "as_of": last, "decision_day": decision,
            "buy_day": next_trading_day(decision), "rows": rows}
