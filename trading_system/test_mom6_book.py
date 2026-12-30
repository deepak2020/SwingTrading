"""Offline tests for mom6_book (synthetic prices). Run: python trading_system/test_mom6_book.py"""
import datetime as dt
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mom6_book as M  # noqa: E402


def run():
    idx = pd.bdate_range("2025-01-01", "2026-03-31")
    n, tk = len(idx), [f"S{i}" for i in range(9)]
    # S0..S8 trend up at different speeds (S8 fastest); S0 trends DOWN (fails the 200d filter)
    close = pd.DataFrame({t: 100 * np.exp(np.linspace(0, 0.05 * i, n)) for i, t in enumerate(tk)}, index=idx)
    close["S0"] = 100 * np.exp(np.linspace(0, -0.3, n))
    # from February 2026 S2 surges -> enters the top 6, S3 falls back
    feb = idx >= "2026-02-02"
    close.loc[feb, "S2"] *= np.exp(np.linspace(0, 0.8, feb.sum()))
    close.loc[feb, "S3"] *= np.exp(np.linspace(0, -0.5, feb.sum()))
    open_ = close.shift(1).fillna(close)
    late = dt.datetime(2026, 3, 31, 20, 0, tzinfo=M.TZ)
    r = M.simulate(close, open_, start="2026-01-01", capital=100_000, now=late)
    d0 = min(t["date"] for t in r["trades"])
    buys = [t for t in r["trades"] if t["action"] == "BUY" and t["date"] == d0]
    assert sorted(t["ticker"] for t in buys) == ["S3", "S4", "S5", "S6", "S7", "S8"], buys      # first rebalance: top 6, S0 excluded
    assert abs(sum(t["value"] for t in buys) - 100_000) < 10
    swaps = [(t["action"], t["ticker"]) for t in r["trades"] if t["date"] > d0]
    assert ("SELL", "S3") in swaps and ("BUY", "S2") in swaps, swaps                            # out -> sold, new -> bought
    assert all(t not in [x for a, x in swaps if a == "SELL"] for t in ("S7", "S8"))             # stayers are kept
    assert len(r["positions"]) == 6 and r["target_next"] and len(r["target_next"]) == 6           # 31 Mar close -> target for 1 Apr
    assert r["orders_for"] == dt.date(2026, 4, 1)
    mid = dt.datetime(2026, 3, 31, 12, 0, tzinfo=M.TZ)
    assert M.simulate(close, open_, start="2026-01-01", now=mid)["target_next"] is None, "no new target before the month-end close"
    print("rules ok:", swaps, "| total", r["total"], "| orders", r["orders"])
    print("ALL TESTS PASSED")


if __name__ == "__main__":
    run()
