"""Offline tests for intraday_book (synthetic prices). Run: python trading_system/test_intraday_book.py"""
import datetime as dt
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import intraday_book as I  # noqa: E402


def run():
    idx = pd.bdate_range("2026-12-01", "2026-12-04")         # Tue..Fri: 4 days
    tk = [f"S{i}" for i in range(8)]
    close = pd.DataFrame(100.0, index=idx, columns=tk)
    open_ = pd.DataFrame(100.0, index=idx, columns=tk)
    # day 2 (Wed 2 Dec): 7 stocks gap down -3%..-9%, all recover to 99 by the close
    for j, t in enumerate(tk[:7]):
        open_.loc[idx[1], t] = 97 - j
        close.loc[idx[1], t] = 99.0
    close.loc[idx[1], "S7"] = 100.0
    # day 3 (Thu 3 Dec): only S7 gaps down (-5%) and closes lower (stock news)
    open_.loc[idx[2], "S7"] = 95.0; close.loc[idx[2], "S7"] = 93.0
    late = dt.datetime(2026, 12, 4, 20, 0, tzinfo=I.TZ)
    r = I.simulate(close, open_, start="2026-12-01", filt="none", now=late)
    day2 = [t for t in r["trades"] if t["date"] == dt.date(2026, 12, 2)]
    assert [t["ticker"] for t in day2] == ["S6", "S5", "S4", "S3", "S2"], [t["ticker"] for t in day2]   # biggest 5 gaps
    assert all(t["pnl"] > 0 for t in day2)
    assert any(t["date"] == dt.date(2026, 12, 3) and t["ticker"] == "S7" and t["pnl"] < 0 for t in r["trades"])
    print("rules ok:", len(r["trades"]), "trades, realized", r["realized"])
    # filter min2 skips the single-stock day, mkt_down too (median gap 0 on day 3)
    r2 = I.simulate(close, open_, start="2026-12-01", filt="min2", now=late)
    assert not any(t["date"] == dt.date(2026, 12, 3) for t in r2["trades"]) and len(r2["trades"]) == 5
    r3 = I.simulate(close, open_, start="2026-12-01", filt="mkt_down", now=late)
    assert not any(t["date"] == dt.date(2026, 12, 3) for t in r3["trades"]) and len(r3["trades"]) == 5
    print("filters ok")
    # live day: Fri 4 Dec at 11:00 with a gap-down -> live positions, not booked as closed trades
    open_.loc[idx[3], "S0"] = 96.0; close.loc[idx[3], "S0"] = 97.5          # 'close' = latest price during the day
    mid = dt.datetime(2026, 12, 4, 11, 0, tzinfo=I.TZ)
    r4 = I.simulate(close, open_, start="2026-12-01", now=mid)
    assert r4["live"] and [p["ticker"] for p in r4["live"]["positions"]] == ["S0"] and r4["live"]["pnl"] > 0
    assert not any(t["date"] == dt.date(2026, 12, 4) for t in r4["trades"])
    s = I.scanner(close, open_, now=mid)
    assert s["market_open"] and s["rows"][0]["ticker"] == "S0" and s["rows"][0]["signal"] and s["ctx"]["n_gapped"] == 1
    print("live/scanner ok:", r4["live"]["positions"][0])
    assert I.monthly(r["trades"])[0]["trades"] == len(r["trades"])
    print("ALL TESTS PASSED")


if __name__ == "__main__":
    run()
