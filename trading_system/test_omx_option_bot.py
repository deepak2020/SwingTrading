"""Offline tests for omx_option_bot (simulated market, no network). Run: python trading_system/test_omx_option_bot.py"""
import datetime as dt
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import omx_option_bot as bot  # noqa: E402

TZ = bot.TZ
EXP = dt.date(2027, 1, 15)


def N(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs(S, K, T, v, kind):
    if T <= 0:
        return max(0.0, (K - S) if kind == "put" else (S - K))
    sd = v * math.sqrt(T); d1 = (math.log(S / K) + 0.5 * sd * sd) / sd; d2 = d1 - sd
    return S * N(d1) - K * N(d2) if kind == "call" else K * N(-d2) - S * N(-d1)


class Fake:
    """Black-Scholes market, 15% vol, bid/ask = mid -/+ 0.4 (min bid 0.05)."""
    def __init__(self, S, now):
        self.S, self.now, self.open = S, now, True
        self.ids = {}
        self._chains = {}
        self.ks = range(2800, 4001, 10)

    def market_open_today(self, day): return self.open
    def index_last(self, oid=None): return self.S
    def settlement_value(self, expiry): return self.S, "fake"
    def monthly_expiries(self): return [dt.date(2026, 12, 18), EXP, dt.date(2027, 2, 19)]
    def chain(self, expiry):
        return [{"kind": k, "K": float(K), "id": f"{expiry}|{k}|{K}"} for K in self.ks for k in ("put", "call")]

    def quote(self, oid):
        if "|" not in oid:
            oid = f"{EXP}|{'put' if oid.startswith('put') else 'call'}|{oid.lstrip('putcal')}"
        e, kind, K = oid.split("|"); K = float(K)
        T = max((dt.datetime.combine(dt.date.fromisoformat(e), dt.time(17, 30), TZ) - self.now).total_seconds() / 31536000, 1e-6)
        m = bs(self.S, K, T, 0.15, kind)
        return {"bid": max(0.05, round(m - 0.4, 2)), "ask": round(max(m, 0.05) + 0.4, 2), "last": m}


def at(d, hm):
    return dt.datetime.combine(d, dt.time(*map(int, hm.split(":"))), TZ)


def run():
    bot.CFG.update(fee_per_contract=0.0, contracts=1, min_days=14)
    st = bot.new_state()
    now = at(dt.date(2026, 12, 28), "09:31")
    md = Fake(3377.0, now)

    # 1) entry
    bot.step(st, md, now)
    c = st["cycle"]; L = c["legs"]
    assert c and c["expiry"] == "2027-01-15", c
    for k in ("sp", "sc"):
        assert abs(bot.usable(md.quote(L[k]["id"])) - 10) < 3, (k, L[k])
    assert L["lp"]["K"] < L["sp"]["K"] < 3377 < L["sc"]["K"] < L["lc"]["K"], L
    assert c["cash"] > 0
    print(f"entry ok: P{L['lp']['K']:.0f}/P{L['sp']['K']:.0f} | C{L['sc']['K']:.0f}/C{L['lc']['K']:.0f}, credit {c['cash']:.0f} SEK, max loss {bot.max_loss(c):.0f}")

    # 2) no action when balanced
    n0 = len(st["trades"]); now = at(dt.date(2026, 12, 28), "09:32"); md.now = now
    bot.step(st, md, now); assert len(st["trades"]) == n0

    # 3R) DEFAULT rule ("reenter"): rally -> put rolled up; when the next roll would meet the call strike,
    #     close everything and open a new condor immediately (strikes never become equal)
    bot.CFG["on_meet"] = "reenter"
    stR = bot.new_state(); mdR = Fake(3377.0, at(dt.date(2026, 12, 28), "09:31"))
    bot.step(stR, mdR, at(dt.date(2026, 12, 28), "09:31"))
    path = [3377 + 12 * i for i in range(1, 40)]
    for i, S in enumerate(path):
        now = at(dt.date(2026, 12, 29), f"{10 + i // 60}:{i % 60:02d}"); mdR.now, mdR.S = now, float(S)
        bot.step(stR, mdR, now)
        if stR["cycle"]:
            assert stR["cycle"]["legs"]["sp"]["K"] < stR["cycle"]["legs"]["sc"]["K"], "strikes must never meet"
        if stR["cycles"]:
            break
    assert stR["cycles"] and "strikes would meet" in stR["cycles"][0]["how"], stR["cycles"]
    assert stR["cycle"] is not None and stR["cycle"]["opened"] == stR["cycles"][0]["closed"], "must re-enter at once"
    assert stR["cycle"]["expiry"] == "2027-01-15" and stR.get("flat_until") is None
    print(f"re-enter ok: cycle 1 closed '{stR['cycles'][0]['how']}' after {stR['cycles'][0]['rolls']} rolls, "
          f"P&L {stR['cycles'][0]['pnl']:+.0f}; new condor opened at once around OMXS30 {mdR.S:.0f}")

    # 3) "wait" mode (first version): rally -> put rolled UP, never above the call
    bot.CFG["on_meet"] = "wait"
    rolls = 0
    for i, S in enumerate([3410, 3440, 3470, 3500, 3530, 3560, 3600]):
        now = at(dt.date(2026, 12, 29), f"10:{i:02d}"); md.now, md.S = now, float(S)
        before = dict(st["cycle"]["legs"]["sp"]) if st["cycle"] else None
        bot.step(st, md, now)
        if st["cycle"] is None:
            break
        L = st["cycle"]["legs"]
        assert L["sp"]["K"] <= L["sc"]["K"], L
        if L["sp"]["K"] != before["K"]:
            rolls += 1
            assert L["sp"]["K"] > before["K"], "put must roll up in a rally"
            assert L["sc"]["K"] == 3377 or L["sc"]["K"] >= L["sp"]["K"]
    print(f"rally ok: {rolls} put roll(s); log tail: {st['log'][-2:]}")
    assert rolls >= 1

    # 4) wait mode: straddle + imbalance closes everything and waits for the expiry
    if st["cycle"] is not None:
        L = st["cycle"]["legs"]; L["sp"].update(K=L["sc"]["K"], id=f"{EXP}|put|{int(L['sc']['K'])}")
        now = at(dt.date(2026, 12, 30), "10:00"); md.now, md.S = now, L["sc"]["K"] + 120
        bot.step(st, md, now)
    assert st["cycle"] is None and st["flat_until"] == "2027-01-15", st["cycles"][-1:]
    assert st["cycles"][-1]["how"].startswith("straddle imbalance")
    now = at(dt.date(2027, 1, 4), "10:00"); md.now = now
    bot.step(st, md, now); assert st["cycle"] is None, "must stay flat until the expiry passes"
    print(f"wait-mode close ok: cycle P&L {st['cycles'][-1]['pnl']:+.0f} SEK")

    # 5) after the expiry a new cycle opens on the next monthly (Feb) expiry
    now = at(dt.date(2027, 1, 18), "09:45"); md.now, md.S = now, 3500.0
    bot.step(st, md, now); assert st["cycle"] and st["cycle"]["expiry"] == "2027-02-19", st["cycle"]
    assert all(st["cycle"]["legs"][k]["entry"] > 4 for k in ("sp", "sc")), st["cycle"]["legs"]
    # 5b) entry refused when nothing is priced near the target
    st4 = bot.new_state(); md4 = Fake(3377.0, at(dt.date(2026, 12, 28), "09:40"))
    bot.CFG["sell_premium"] = 500.0
    bot.step(st4, md4, at(dt.date(2026, 12, 28), "09:40")); assert st4["cycle"] is None and "retry" in st4["log"][-1]
    bot.CFG["sell_premium"] = 10.0

    bot.CFG["on_meet"] = "reenter"

    # 6) settlement at intrinsic, P&L = cash + payoff
    st2 = bot.new_state()
    st2["cycle"] = {"expiry": "2027-01-15", "opened": "x", "S_open": 3377, "cash": 1000.0, "rolls": 0, "legs": {
        "sp": {"kind": "put", "K": 3300.0, "id": "put3300", "entry": 6},
        "sc": {"kind": "call", "K": 3450.0, "id": "call3450", "entry": 6},
        "lp": {"kind": "put", "K": 3100.0, "id": "put3100", "entry": 1},
        "lc": {"kind": "call", "K": 3520.0, "id": "call3520", "entry": 1}}}
    assert abs(bot.max_loss(st2["cycle"]) - (1000 - 200 * 100)) < 1e-6, bot.max_loss(st2["cycle"])
    md2 = Fake(3250.0, at(EXP, "17:31"))
    bot.step(st2, md2, at(EXP, "17:31"))
    assert st2["cycle"] is None and abs(st2["cycles"][-1]["pnl"] - (1000 - 50 * 100)) < 1e-6, st2["cycles"]
    print("settlement ok: put 3300 settled at 3250 -> -5,000 + 1,000 credit = -4,000 SEK")

    # 7) closed market / weekend: nothing happens
    st3 = bot.new_state(); md3 = Fake(3377.0, at(dt.date(2027, 1, 2), "10:00"))
    bot.step(st3, md3, at(dt.date(2027, 1, 2), "10:00")); assert st3["cycle"] is None   # Saturday
    md3.open = False
    bot.step(st3, md3, at(dt.date(2027, 1, 4), "10:00")); assert st3["cycle"] is None   # holiday
    print("ALL TESTS PASSED")


if __name__ == "__main__":
    run()
