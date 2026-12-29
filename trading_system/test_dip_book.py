"""Offline tests for dip_book (synthetic prices). Run: python trading_system/test_dip_book.py"""
import datetime as dt
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dip_book as D  # noqa: E402


def trading_days(a, b):
    d, out = a, []
    while d <= b:
        if D.is_trading_day(d):
            out.append(pd.Timestamp(d))
        d += dt.timedelta(days=1)
    return pd.DatetimeIndex(out)


def make(idx, paths):
    close = pd.DataFrame({t: p for t, p in paths.items()}, index=idx)
    open_ = close.shift(1).fillna(close)            # open = previous close (no gaps)
    return close, open_


def run():
    # calendar
    assert D._easter(2027) == dt.date(2027, 3, 28) and D._easter(2026) == dt.date(2026, 4, 5)
    assert not D.is_trading_day(dt.date(2026, 12, 24)) and not D.is_trading_day(dt.date(2026, 12, 25))
    assert D.next_trading_day(dt.date(2026, 12, 23)) == dt.date(2026, 12, 28)
    idx = trading_days(dt.date(2026, 11, 2), dt.date(2026, 12, 23))
    w = D.week_end_days(idx)
    assert dt.date(2026, 12, 23) in w, "Wed 23 Dec is the week's last trading day (24-25 Dec closed)"
    assert dt.date(2026, 12, 18) in w and dt.date(2026, 12, 17) not in w
    print("calendar ok")

    n = len(idx)
    flat = np.full(n, 100.0)
    i_fri = list(idx).index(pd.Timestamp("2026-11-20"))      # signal week ends Fri 20 Nov
    def drop_then(after):
        p = flat.copy()
        p[i_fri - 4:i_fri + 1] = np.linspace(98, 90, 5)       # -10% over the week
        p[i_fri + 1:] = after(np.arange(1, n - i_fri))
        return p
    paths = {
        "REBOUND": drop_then(lambda k: 90 + 3 * k),                    # bounces above its 10-day average fast
        "FALL": drop_then(lambda k: 90 - 2.5 * k),                    # keeps falling -> 7% stop
        "DRIFT": drop_then(lambda k: 90 - 0.05 * k),                  # stays low -> time limit
        "SMALL": np.where(np.arange(n) >= i_fri - 4, 96.0, 100.0),    # -4%: no signal
    }
    for j in range(4):                                                # 4 more -10% names: 7 signals > 5 slots
        paths[f"X{j}"] = drop_then(lambda k, j=j: 90 - 0.02 * k - 0.001 * j)
    paths["X0"][i_fri] = 88.0                                         # biggest drop (-12%) -> must be taken
    close, open_ = make(idx, paths)
    r = D.simulate(close, open_, start="2026-11-02")
    first = [t for t in r["trades"] if t["bought"] == dt.date(2026, 11, 23)] + \
            [p for p in r["open"] if p["bought"] == dt.date(2026, 11, 23)]
    tr = {t["ticker"]: t for t in first if "reason" in t}
    bought = {t["ticker"] for t in first}
    assert len(bought) == 5 and "X0" in bought and "SMALL" not in bought, bought      # 7 signals, 5 slots, biggest drop taken
    assert min(t["bought"] for t in r["trades"]) == dt.date(2026, 11, 23), "first buys at Monday's open"
    assert any(t["ticker"] == "FALL" and t["bought"] > dt.date(2026, 11, 23) for t in r["trades"]), "re-entry on a new weekly signal"
    assert tr["REBOUND"]["reason"].startswith("target") and tr["REBOUND"]["pnl"] > 0, tr["REBOUND"]
    assert tr["FALL"]["reason"].startswith("stop") and tr["FALL"]["pnl"] < 0, tr["FALL"]
    assert tr["DRIFT"]["reason"].startswith("time") and tr["DRIFT"]["days"] == 11, tr["DRIFT"]
    print("rules ok:", {t: (x["reason"].split(":")[0], x["days"], x["pnl"]) for t, x in tr.items()})

    # paper start after the signal: nothing traded before the start date
    r2 = D.simulate(close, open_, start="2026-12-01")
    assert all(t["bought"] >= dt.date(2026, 12, 1) for t in r2["trades"] + r2["open"]), "nothing bought before the start date"
    assert "REBOUND" not in {t["ticker"] for t in r2["trades"] + r2["open"]}
    # orders for the next open are produced at the end of the data
    idx2 = trading_days(dt.date(2026, 11, 2), dt.date(2026, 12, 18))
    p = np.full(len(idx2), 100.0); p[-5:] = np.linspace(98, 91, 5)
    c2, o2 = make(idx2, {"A": p, "B": np.full(len(idx2), 50.0)})
    r3 = D.simulate(c2, o2, start="2026-11-02", names={"A": "Alpha"})
    assert r3["next_open"] == dt.date(2026, 12, 21) and [b["name"] for b in r3["buy_orders"]] == ["Alpha"], r3["buy_orders"]
    assert r3["buy_orders"][0]["approx_shares"] == int(20000 // 91)
    print("orders ok:", r3["buy_orders"], "for", r3["next_open"])
    print("ALL TESTS PASSED")


if __name__ == "__main__":
    run()
