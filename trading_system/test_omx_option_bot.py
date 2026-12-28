"""Offline tests for omx_option_bot (simulated market, no network). Run: python trading_system/test_omx_option_bot.py"""
import datetime as dt
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import omx_option_bot as bot  # noqa: E402

TZ = bot.TZ
DEC, JAN, FEB = dt.date(2026, 12, 18), dt.date(2027, 1, 15), dt.date(2027, 2, 19)


def N(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, v, kind):
    if T <= 0:
        return max(0.0, (K - S) if kind == "put" else (S - K))
    sd = v * math.sqrt(T); d1 = (math.log(S / K) + 0.5 * sd * sd) / sd; d2 = d1 - sd
    return S * N(d1) - K * N(d2) if kind == "call" else K * N(-d2) - S * N(-d1)


class Fake:
    """Black-Scholes market, 15% vol, bid/ask = mid -/+ 0.4 (min 0.05). Option ids carry their expiry."""
    def __init__(self, S, now, closed_days=()):
        self.S, self.now, self.closed = S, now, set(closed_days)
        self._chains = {}

    def market_open_today(self, day): return day.weekday() < 5 and day not in self.closed
    def index_last(self, oid=None): return self.S
    def settlement_value(self, expiry): return self.S, "fake"
    def monthly_expiries(self): return [DEC, JAN, FEB]

    def chain(self, expiry):
        return [{"kind": k, "K": float(K), "id": f"{expiry}|{k}|{K}"} for K in range(2800, 4001, 10) for k in ("put", "call")]

    def quote(self, oid):
        e, kind, K = oid.split("|"); K = float(K)
        T = max((dt.datetime.combine(dt.date.fromisoformat(e), dt.time(17, 30), TZ) - self.now).total_seconds() / 31536000, 0)
        m = bs(self.S, K, T, 0.15, kind)
        return {"bid": max(0.05, round(m - 0.4, 2)), "ask": round(max(m, 0.05) + 0.4, 2), "last": m}


def at(d, hm):
    return dt.datetime.combine(d, dt.time(*map(int, hm.split(":"))), TZ)


def tick(st, md, when, S=None):
    md.now = when
    if S is not None:
        md.S = float(S)
    return bot.step(st, md, when)


def run():
    bot.CFG.update(fee_per_contract=0.0, contracts=1, late_days=5, ratio=2.0, sell_premium=10.0)

    # 0) entry dates: one month before expiry, clamped
    assert bot.entry_date(JAN) == dt.date(2026, 12, 15) and bot.entry_date(FEB) == dt.date(2027, 1, 19)
    assert bot.entry_date(dt.date(2027, 3, 31)) == dt.date(2027, 2, 28)

    # 1) nothing before the entry date / before 09:30; entry exactly on the entry date
    st = bot.new_state(); md = Fake(3300.0, at(dt.date(2026, 11, 17), "10:00"))
    tick(st, md, at(dt.date(2026, 11, 17), "10:00"))
    assert not st["positions"], "Dec contract entry date is 18 Nov"
    tick(st, md, at(dt.date(2026, 11, 18), "09:20"))
    assert not st["positions"], "not before 09:30"
    tick(st, md, at(dt.date(2026, 11, 18), "09:30"))
    assert list(st["positions"]) == ["2026-12-18"], st["positions"]
    p = st["positions"]["2026-12-18"]; L = p["legs"]
    assert L["lp"]["K"] < L["sp"]["K"] < 3300 < L["sc"]["K"] < L["lc"]["K"] and p["cash"] > 0
    print(f"entry ok: Dec contract opened 18 Nov 09:30, P{L['lp']['K']:.0f}/P{L['sp']['K']:.0f} C{L['sc']['K']:.0f}/C{L['lc']['K']:.0f}, credit {p['cash']:.0f}")

    # 2) overlap: Jan contract opens 15 Dec while the Dec contract is still open; Dec settles 18 Dec
    tick(st, md, at(dt.date(2026, 12, 15), "09:30"))
    assert set(st["positions"]) == {"2026-12-18", "2027-01-15"}, st["positions"].keys()
    tick(st, md, at(dt.date(2026, 12, 18), "17:40"))
    assert set(st["positions"]) == {"2027-01-15"} and st["cycles"][-1]["expiry"] == "2026-12-18"
    print(f"overlap ok: Dec and Jan open together 15-18 Dec; Dec settled, P&L {st['cycles'][-1]['pnl']:+.0f}")

    # 3) rally: put rolled up; when the next roll would meet the call strike -> close all, trade over, NO re-entry
    rolls_before = st["positions"]["2027-01-15"]["rolls"]
    S = 3300.0
    for i in range(60):
        S += 10
        tick(st, md, at(dt.date(2026, 12, 21), f"{10 + i // 60}:{i % 60:02d}"), S)
        if "2027-01-15" not in st["positions"]:
            break
        L = st["positions"]["2027-01-15"]["legs"]
        assert L["sp"]["K"] < L["sc"]["K"], "sold strikes must never meet"
    last = st["cycles"][-1]
    assert last["expiry"] == "2027-01-15" and "trade over" in last["how"], last
    assert last["rolls"] > rolls_before
    for d in (dt.date(2026, 12, 22), dt.date(2027, 1, 4), dt.date(2027, 1, 14)):
        tick(st, md, at(d, "10:00"))
        assert not st["positions"], f"no re-entry in the Jan contract ({d})"
    print(f"close-all ok: Jan trade ended '{last['how']}' after {last['rolls']} roll(s), P&L {last['pnl']:+.0f}; no re-entry")

    # 4) next contract (Feb) opens on its own entry date, 19 Jan
    tick(st, md, at(dt.date(2027, 1, 18), "10:00"))
    assert not st["positions"]
    tick(st, md, at(dt.date(2027, 1, 19), "09:35"), 3500)
    assert list(st["positions"]) == ["2027-02-19"], st["positions"].keys()
    print("next contract ok: Feb opened 19 Jan")

    # 5) entry date on a holiday -> next trading day; missed by > late_days -> skipped
    st2 = bot.new_state(); md2 = Fake(3300.0, at(dt.date(2026, 12, 15), "10:00"), closed_days={dt.date(2026, 12, 15)})
    tick(st2, md2, at(dt.date(2026, 12, 15), "10:00")); assert "2027-01-15" not in st2["positions"]
    tick(st2, md2, at(dt.date(2026, 12, 16), "10:00")); assert "2027-01-15" in st2["positions"]
    st3 = bot.new_state(); md3 = Fake(3377.0, at(dt.date(2026, 12, 28), "10:00"))
    tick(st3, md3, at(dt.date(2026, 12, 28), "10:00"))
    assert not st3["positions"] and "2027-01-15" in st3["done"] and "skipped" in st3["cycles"][-1]["how"]
    print("holiday / missed-entry ok: holiday -> next day; 13 days late -> skipped")

    # 6) entry refused when nothing is priced near the target (retries, does not mark done)
    st4 = bot.new_state(); md4 = Fake(3377.0, at(dt.date(2026, 12, 15), "09:40"))
    bot.CFG["sell_premium"] = 500.0
    tick(st4, md4, at(dt.date(2026, 12, 15), "09:40"))
    assert not st4["positions"] and "2027-01-15" not in st4["done"] and "retry" in st4["log"][-1]
    bot.CFG["sell_premium"] = 10.0

    # 7) settlement at intrinsic and max-loss arithmetic
    st5 = bot.new_state()
    st5["positions"]["2027-01-15"] = {"expiry": "2027-01-15", "opened": "x", "S_open": 3377, "cash": 1000.0, "rolls": 0,
                                      "last_check": None, "legs": {
        "sp": {"kind": "put", "K": 3300.0, "id": "2027-01-15|put|3300", "entry": 6},
        "sc": {"kind": "call", "K": 3450.0, "id": "2027-01-15|call|3450", "entry": 6},
        "lp": {"kind": "put", "K": 3100.0, "id": "2027-01-15|put|3100", "entry": 1},
        "lc": {"kind": "call", "K": 3520.0, "id": "2027-01-15|call|3520", "entry": 1}}}
    assert abs(bot.max_loss(st5["positions"]["2027-01-15"]) - (1000 - 200 * 100)) < 1e-6
    md5 = Fake(3250.0, at(JAN, "17:31"))
    tick(st5, md5, at(JAN, "17:31"))
    assert not st5["positions"] and abs(st5["cycles"][-1]["pnl"] - (1000 - 50 * 100)) < 1e-6, st5["cycles"]
    print("settlement ok: put 3300 settled at 3250 -> -5,000 + 1,000 credit = -4,000 SEK")

    # 8) weekend: nothing happens; old version-1 state migrates
    st6 = bot.new_state(); md6 = Fake(3300.0, at(dt.date(2026, 11, 21), "10:00"))
    tick(st6, md6, at(dt.date(2026, 11, 21), "10:00")); assert not st6["positions"]          # Saturday
    old = {"version": 1, "cycle": {"expiry": "2027-01-15", "cash": 5.0}, "cycles": [{"expiry": "2026-12-18", "pnl": 1}],
           "trades": [], "realized": 1.0, "log": []}
    m = bot.migrate(old)
    assert m["version"] == 2 and "2027-01-15" in m["positions"] and set(m["done"]) == {"2026-12-18", "2027-01-15"}
    print("ALL TESTS PASSED")


if __name__ == "__main__":
    run()
