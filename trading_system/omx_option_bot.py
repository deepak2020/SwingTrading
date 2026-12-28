"""
OMXS30 option PAPER bot - one iron condor per monthly contract, with premium-balance rolling.

PAPER ONLY: this never places orders anywhere. It reads public, ~15-minute-delayed
quotes from Avanza's website feed (unofficial, may change) and simulates fills.

Strategy (as specified by the user):
  * One trade per monthly OMXS30 contract, opened exactly one month before its expiry
    (same day-of-month one month earlier, e.g. 15 Dec for the 15 Jan expiry; the next
    trading day if that is a holiday/weekend), from OPT_OPEN_TIME (09:30).
  * Entry: sell 1 put and 1 call whose premium is closest to OPT_SELL_PREMIUM (10),
    buy 1 put and 1 call further out whose premium is closest to OPT_WING_PREMIUM (2).
  * Every minute: if one sold leg's premium is more than OPT_RATIO (2x) the other's,
    buy back the cheaper (profit-side) leg and sell a new option of the same type whose
    premium is closest to the expensive (loss-side) leg's premium, never past the other
    sold strike.
  * When a roll would put the sold put and the sold call on the same strike: skip that
    roll and close everything (buy back both sold legs, sell both wings).
  * Once a contract's trade is over (closed, or settled at expiry) it is over: no
    re-entry in that contract. The next trade is the next monthly contract on its own
    entry date. Contracts can overlap for a few days (e.g. the January trade opens on
    15 Dec while the December trade runs until 18 Dec); each is managed separately.
  * Wings stay at their entry strikes. Settlement at intrinsic value against the
    OMXS30 expiration index (OMXS30EXP).

Choices made where the spec was silent (configurable by env var):
  * Late entry: if the bot was not running on the entry date it may still enter up to
    OPT_LATE_DAYS (5) calendar days later; after that the contract is skipped.
  * Premiums compared at mid; fills at the bid (sells) / ask (buys).
  * A quote is used only if bid>0, ask>=bid and ask-bid <= max(3, 0.75*mid).
  * Entry only if the sold legs' mids are within 0.5-2x the target and the wings' within
    0.25-3x the wing target; otherwise it retries next minute (same day, then late window).
  * No rolling on expiry day itself.
  * Contract multiplier 100 SEK per index point; OPT_CONTRACTS sets the size;
    OPT_FEE_PER_CONTRACT (SEK) is charged per contract traded (default 0 - set your
    broker's fee).

Run:   python trading_system/omx_option_bot.py          (loop, checks every 60 s)
       python trading_system/omx_option_bot.py --once   (one check, then exit)
       python trading_system/omx_option_bot.py --status (print the saved state)
State is saved with engine.save_state(book="omx_options"): Postgres when DATABASE_URL
is set (needed so the web dashboard can show it), else a local JSON file.
"""
import argparse
import calendar
import datetime as dt
import json
import os
import sys
import time
from zoneinfo import ZoneInfo

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import engine  # noqa: E402

TZ = ZoneInfo("Europe/Stockholm")
API = "https://www.avanza.se/_api"
OMXS30_ID = "19002"          # Avanza order book id of the OMXS30 index
OMXS30EXP_ID = "2718474"     # OMXS30 expiration (settlement) index
MULT = 100                   # SEK per index point per contract
BOOK = "omx_options"
STATE_VERSION = 2


def _env(name, default, cast=float):
    v = os.environ.get(name)
    return cast(v) if v not in (None, "") else default


CFG = {
    "sell_premium": _env("OPT_SELL_PREMIUM", 10.0),
    "wing_premium": _env("OPT_WING_PREMIUM", 2.0),
    "ratio": _env("OPT_RATIO", 2.0),
    "contracts": _env("OPT_CONTRACTS", 1, int),
    "fee_per_contract": _env("OPT_FEE_PER_CONTRACT", 0.0),
    "late_days": _env("OPT_LATE_DAYS", 5, int),
    "open_time": os.environ.get("OPT_OPEN_TIME", "09:30"),
    "close_time": "17:25",     # Nasdaq Stockholm continuous trading ends 17:25
    "poll_seconds": _env("OPT_POLL_SECONDS", 60, int),
}
LEG_NAMES = {"sp": "sold put", "sc": "sold call", "lp": "bought put wing", "lc": "bought call wing"}


# --------------------------------------------------------------------------- #
# Market data (Avanza public website feed)
# --------------------------------------------------------------------------- #
class Avanza:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/126.0 Safari/537.36",
            "Accept": "application/json"})
        self._chains = {}

    def _get(self, path):
        r = self.s.get(f"{API}/{path}", timeout=20)
        r.raise_for_status()
        return r.json()

    def _post(self, path, body):
        r = self.s.post(f"{API}/{path}", json=body, timeout=20)
        r.raise_for_status()
        return r.json()

    def market_open_today(self, day):
        return self._get(f"trading/rest/trading-calendar/market-status/SE/{day.isoformat()}") == "MARKET_OPEN"

    def index_last(self, oid=OMXS30_ID):
        return float(self._get(f"market-index/{oid}")["quote"]["last"])

    def settlement_value(self, expiry):
        """OMXS30EXP on expiry day (its value is the expiration-day average); falls back to OMXS30."""
        q = self._get(f"market-index/{OMXS30EXP_ID}")["quote"]
        t = dt.datetime.fromtimestamp(q["timeOfLast"] / 1000, TZ).date()
        if t == expiry:
            return float(q["last"]), "OMXS30EXP"
        return self.index_last(), "OMXS30 last (OMXS30EXP not dated expiry day)"

    def monthly_expiries(self):
        """Dates that look like monthly expiries (3rd Friday, or the Thursday before on a holiday)
        and that carry standard OMXS30 options."""
        fo = self._get("market-option-future-forward-list/filter-options")
        out = []
        for month in fo.get("endDates", []):
            for ch in month.get("children", []):
                d = dt.date.fromisoformat(ch["value"])
                if 15 <= d.day <= 21 and d.weekday() == 4 or 14 <= d.day <= 20 and d.weekday() == 3:
                    out.append(d)
        return sorted(set(out))

    def chain(self, expiry):
        """[{kind, K, id}] for standard OMXS30 options of one expiry, plus the underlying's last price."""
        if expiry not in self._chains:
            j = self._post("market-option-future-forward-list/matrix", {
                "filter": {"underlyingInstruments": [OMXS30_ID], "optionTypes": ["STANDARD"],
                           "endDates": [expiry.isoformat()], "callIndicators": []},
                "offset": 0, "limit": 1000, "sortBy": {"field": "strikePrice", "order": "asc"}})
            rows = []
            for m in j.get("matchedOptions", []):
                for kind in ("put", "call"):
                    o = m.get(kind)
                    if o:
                        rows.append({"kind": kind, "K": float(o["strikePrice"]), "id": str(o["orderbookId"])})
            self._chains[expiry] = rows
        return self._chains[expiry]

    def quote(self, oid):
        q = self._get(f"market-guide/option/{oid}").get("quote", {})
        return {"bid": q.get("buy"), "ask": q.get("sell"), "last": q.get("last"),
                "updated": q.get("updated"), "realtime": q.get("isRealTime")}


def usable(q):
    """Two-sided, sane quote -> mid, else None."""
    b, a = q.get("bid"), q.get("ask")
    if b is None or a is None or b <= 0 or a < b:
        return None
    mid = (a + b) / 2
    return mid if (a - b) <= max(3.0, 0.75 * mid) else None


def entry_date(expiry):
    """Same day-of-month one month before the expiry (clamped to the month's length)."""
    y, m = (expiry.year - 1, 12) if expiry.month == 1 else (expiry.year, expiry.month - 1)
    return dt.date(y, m, min(expiry.day, calendar.monthrange(y, m)[1]))


# --------------------------------------------------------------------------- #
# State helpers
# --------------------------------------------------------------------------- #
def new_state():
    return {"version": STATE_VERSION, "cfg": dict(CFG), "positions": {}, "done": [], "cycles": [],
            "trades": [], "realized": 0.0, "log": []}


def migrate(st):
    """Version-1 state (single 'cycle') -> version 2 (one position per contract)."""
    if st.get("version") == STATE_VERSION:
        return st
    if st.get("version") != 1:
        return new_state()
    new = new_state()
    for k in ("cycles", "trades", "realized", "log"):
        new[k] = st.get(k, new[k])
    if st.get("cycle"):
        new["positions"][st["cycle"]["expiry"]] = st["cycle"]
    new["done"] = sorted({c["expiry"] for c in new["cycles"]} | set(new["positions"]))
    return new


def load():
    return migrate(engine.load_state(BOOK))


def log(st, now, msg):
    line = f"{now:%Y-%m-%d %H:%M} {msg}"
    print(line, flush=True)
    st["log"] = (st.get("log", []) + [line])[-300:]


def trade(st, pos, now, leg, action, opt, price, note=""):
    """action 'sell' or 'buy'; records the cash flow in SEK (fees included) on position `pos`."""
    n = CFG["contracts"]
    fee = CFG["fee_per_contract"] * n
    cash = (price if action == "sell" else -price) * MULT * n - fee
    pos["cash"] += cash
    st["trades"].append({"time": f"{now:%Y-%m-%d %H:%M}", "expiry": pos["expiry"], "leg": leg,
                         "action": action, "kind": opt["kind"], "strike": opt["K"], "price": round(price, 2),
                         "contracts": n, "cash": round(cash, 2), "note": note})
    st["trades"] = st["trades"][-3000:]


def mark(pos, md):
    """Liquidation value (buy shorts at ask, sell longs at bid) and mid value of the open legs."""
    liq = mid = 0.0
    quotes = {}
    for name, leg in pos["legs"].items():
        q = md.quote(leg["id"]); quotes[name] = q
        m = usable(q)
        if m is None:
            return None, None, quotes
        sign = -1 if name in ("sp", "sc") else 1
        liq += sign * (q["ask"] if sign < 0 else q["bid"]) * MULT * CFG["contracts"]
        mid += sign * m * MULT * CFG["contracts"]
    return liq, mid, quotes


def max_loss(pos):
    """Worst P&L at expiry given the current strikes and the position's cash so far (SEK, negative)."""
    L = pos["legs"]
    ks = sorted({L[k]["K"] for k in L} | {0.0})
    worst = 0.0
    for X in ks + [ks[-1] * 2]:
        pay = 0.0
        for name, leg in L.items():
            intr = max(0.0, (leg["K"] - X) if leg["kind"] == "put" else (X - leg["K"]))
            pay += (-intr if name in ("sp", "sc") else intr)
        worst = min(worst, pay)
    return worst * MULT * CFG["contracts"] + pos["cash"]


# --------------------------------------------------------------------------- #
# Strategy steps
# --------------------------------------------------------------------------- #
def pick(md, chain, kind, lo, hi, target):
    """Option of `kind` with lo <= K <= hi whose mid is closest to `target` (usable quotes only)."""
    best = None
    for o in chain:
        if o["kind"] != kind or not (lo <= o["K"] <= hi):
            continue
        q = md.quote(o["id"]); m = usable(q)
        if m is None:
            continue
        d = abs(m - target)
        if best is None or d < best[0] - 1e-9 or (abs(d - best[0]) < 1e-9 and
                                                  (o["K"] > best[1]["K"] if kind == "put" else o["K"] < best[1]["K"])):
            best = (d, o, q, m)
    return best


def open_condor(st, md, now, exp):
    """Open the condor for monthly contract `exp`. Returns True if opened."""
    chain = md.chain(exp)
    S = md.index_last()
    t, w = CFG["sell_premium"], CFG["wing_premium"]
    sp = pick(md, chain, "put", S * 0.80, S, t)
    sc = pick(md, chain, "call", S, S * 1.20, t)
    if not sp or not sc or not (0.5 * t <= sp[3] <= 2 * t and 0.5 * t <= sc[3] <= 2 * t):
        log(st, now, f"entry {exp}: no usable quotes near premium {t} - retry"); return False
    lp = pick(md, chain, "put", S * 0.70, sp[1]["K"] - 1e-6, w)
    lc = pick(md, chain, "call", sc[1]["K"] + 1e-6, S * 1.30, w)
    if not lp or not lc or not (0.25 * w <= lp[3] <= 3 * w and 0.25 * w <= lc[3] <= 3 * w):
        log(st, now, f"entry {exp}: no usable wing quotes near {w} - retry"); return False
    pos = {"expiry": exp.isoformat(), "opened": f"{now:%Y-%m-%d %H:%M}", "S_open": S, "cash": 0.0,
           "rolls": 0, "legs": {}, "last_check": None}
    for name, (d, o, q, m), action in (("sp", sp, "sell"), ("sc", sc, "sell"), ("lp", lp, "buy"), ("lc", lc, "buy")):
        px = q["bid"] if action == "sell" else q["ask"]
        pos["legs"][name] = {"kind": o["kind"], "K": o["K"], "id": o["id"], "entry": px}
        trade(st, pos, now, name, action, o, px, f"open (mid {m:.2f})")
    st["positions"][pos["expiry"]] = pos
    st["done"] = sorted(set(st["done"]) | {pos["expiry"]})
    L = pos["legs"]
    log(st, now, f"OPEN {exp}: OMXS30 {S:.1f} | sell P{L['sp']['K']:.0f}@{L['sp']['entry']} C{L['sc']['K']:.0f}@{L['sc']['entry']}"
                 f" | buy P{L['lp']['K']:.0f}@{L['lp']['entry']} C{L['lc']['K']:.0f}@{L['lc']['entry']}"
                 f" | net {pos['cash']:+,.0f} SEK | max loss {-max_loss(pos):,.0f} SEK")
    return True


def close_position(st, pos, now, how, settle=None):
    pnl = pos["cash"]
    st["realized"] += pnl
    st["cycles"].append({"expiry": pos["expiry"], "opened": pos["opened"], "closed": f"{now:%Y-%m-%d %H:%M}",
                         "how": how, "rolls": pos["rolls"], "settle": settle, "pnl": round(pnl, 2)})
    st["positions"].pop(pos["expiry"], None)
    log(st, now, f"CLOSED {pos['expiry']} ({how}): P&L {pnl:+,.0f} SEK | total realized {st['realized']:+,.0f} SEK")


def settle_expiry(st, md, pos, now):
    exp = dt.date.fromisoformat(pos["expiry"])
    try:
        X, src = md.settlement_value(exp)
    except Exception:
        X, src = pos.get("last_S") or pos["S_open"], "last seen OMXS30 (settlement fetch failed)"
    for name, leg in pos["legs"].items():
        intr = max(0.0, (leg["K"] - X) if leg["kind"] == "put" else (X - leg["K"]))
        if intr > 0:
            cash = (intr if name in ("lp", "lc") else -intr) * MULT * CFG["contracts"]
            pos["cash"] += cash
            st["trades"].append({"time": f"{now:%Y-%m-%d %H:%M}", "expiry": pos["expiry"], "leg": name,
                                 "action": "settle", "kind": leg["kind"], "strike": leg["K"], "price": round(intr, 2),
                                 "contracts": CFG["contracts"], "cash": round(cash, 2), "note": f"{src} {X:.2f}"})
    close_position(st, pos, now, f"expiry, settled at {X:.2f} ({src})", settle=X)


def close_all(st, md, pos, now, qp, qc, how):
    """Buy back both sold legs at the ask, sell both wings at the bid, end the trade."""
    L = pos["legs"]
    trade(st, pos, now, "sp", "buy", L["sp"], qp["ask"], "close all")
    trade(st, pos, now, "sc", "buy", L["sc"], qc["ask"], "close all")
    for name in ("lp", "lc"):
        q = md.quote(L[name]["id"])
        trade(st, pos, now, name, "sell", L[name], q["bid"] if q.get("bid") else 0.0, "close all (wing)")
    close_position(st, pos, now, how)


def check(st, md, pos, now):
    """The once-a-minute rule check on one open condor."""
    L = pos["legs"]
    qp, qc = md.quote(L["sp"]["id"]), md.quote(L["sc"]["id"])
    mp, mc = usable(qp), usable(qc)
    liq, mid, _ = mark(pos, md)
    try:
        pos["last_S"] = md.index_last()
    except Exception:
        pass
    pos["last_check"] = {"time": f"{now:%Y-%m-%d %H:%M}", "S": pos.get("last_S"), "sp": qp, "sc": qc,
                         "ratio": (max(mp, mc) / min(mp, mc)) if mp and mc and min(mp, mc) > 0 else None,
                         "liq_pnl": None if liq is None else round(pos["cash"] + liq, 2),
                         "mid_pnl": None if mid is None else round(pos["cash"] + mid, 2),
                         "max_loss": round(max_loss(pos), 2)}
    if mp is None or mc is None:
        log(st, now, f"{pos['expiry']} skip: sold-leg quote not usable (put {qp.get('bid')}/{qp.get('ask')}, call {qc.get('bid')}/{qc.get('ask')})")
        return
    if now.date() >= dt.date.fromisoformat(pos["expiry"]):
        return                                     # no rolling on expiry day
    if max(mp, mc) <= CFG["ratio"] * min(mp, mc):
        return
    if L["sp"]["K"] >= L["sc"]["K"]:               # should not happen; safety: end the trade
        close_all(st, md, pos, now, qp, qc, "sold strikes met, closed all")
        return
    chain = md.chain(dt.date.fromisoformat(pos["expiry"]))
    if mp < mc:   # put is the profit side -> roll the put up toward the call
        cheap, qcheap, target, other_K = "sp", qp, mc, L["sc"]["K"]
        cand = pick(md, chain, "put", L["sp"]["K"] + 1e-6, L["sc"]["K"], target)
    else:         # call is the profit side -> roll the call down toward the put
        cheap, qcheap, target, other_K = "sc", qc, mp, L["sp"]["K"]
        cand = pick(md, chain, "call", L["sp"]["K"], L["sc"]["K"] - 1e-6, target)
    if not cand:
        log(st, now, f"{pos['expiry']} imbalance {max(mp, mc) / min(mp, mc):.2f}x but no usable replacement quote - retry")
        return
    _, o, q, m = cand
    if o["K"] == other_K:      # the roll would put both sold legs on the same strike -> trade over
        close_all(st, md, pos, now, qp, qc, f"strikes would meet at {other_K:.0f}, closed all - trade over")
        return
    old = dict(L[cheap])
    trade(st, pos, now, cheap, "buy", old, qcheap["ask"], f"roll: buy back (mid {min(mp, mc):.2f}, other leg {target:.2f})")
    trade(st, pos, now, cheap, "sell", o, q["bid"], f"roll: new leg (mid {m:.2f}, target {target:.2f})")
    L[cheap] = {"kind": o["kind"], "K": o["K"], "id": o["id"], "entry": q["bid"]}
    pos["rolls"] += 1
    log(st, now, f"ROLL {pos['expiry']} {LEG_NAMES[cheap]} {old['K']:.0f} -> {o['K']:.0f} (ratio {max(mp, mc) / min(mp, mc):.2f}x; "
                 f"bought back @{qcheap['ask']}, sold @{q['bid']}) | position cash {pos['cash']:+,.0f} | max loss {-max_loss(pos):,.0f}")


def due_entries(st, md, today):
    """Monthly contracts whose entry date has come and that have not been traded yet."""
    out = []
    for e in md.monthly_expiries():
        if e.isoformat() in st["done"] or today >= e:
            continue
        ed = entry_date(e)
        if today < ed:
            continue
        if (today - ed).days > CFG["late_days"]:
            st["done"] = sorted(set(st["done"]) | {e.isoformat()})
            st["cycles"].append({"expiry": e.isoformat(), "opened": None, "closed": None, "rolls": 0, "settle": None,
                                 "how": f"skipped: entry date {ed} missed by more than {CFG['late_days']} days", "pnl": 0.0})
            continue
        out.append(e)
    return out


def step(st, md, now):
    """One bot tick. Returns True if the market is open now (used to choose the sleep)."""
    today, hm = now.date(), now.strftime("%H:%M")
    # settlement: after the close on expiry day, or any time later
    for pos in list(st["positions"].values()):
        e = dt.date.fromisoformat(pos["expiry"])
        if today > e or (today == e and hm >= "17:30"):
            settle_expiry(st, md, pos, now)
    if now.weekday() >= 5 or not ("09:00" <= hm < CFG["close_time"]):
        return False
    if not md.market_open_today(today):
        return False
    for pos in list(st["positions"].values()):
        check(st, md, pos, now)
    if hm >= CFG["open_time"]:
        for e in due_entries(st, md, today):
            open_condor(st, md, now, e)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args()
    if a.status:
        print(json.dumps(load(), indent=2, default=str)); return
    md = Avanza()
    print(f"OMXS30 option paper bot | storage: {engine.storage_mode()} | config: {CFG}", flush=True)
    while True:
        now = dt.datetime.now(TZ)
        is_open = False
        try:
            st = load()
        except Exception as e:                       # database unreachable: wait and retry, never trade blind
            print(f"{now:%Y-%m-%d %H:%M} state load failed ({type(e).__name__}: {str(e)[:150]}) - retry", flush=True)
            st = None
        if st is not None:
            st["cfg"] = dict(CFG)
            try:
                if now.minute == 0:
                    md._chains.clear()
                is_open = step(st, md, now)
            except Exception as e:                   # network hiccup etc.: log and carry on
                log(st, now, f"error: {type(e).__name__}: {str(e)[:200]}")
            st["heartbeat"] = f"{now:%Y-%m-%d %H:%M:%S}"
            try:
                engine.save_state(st, BOOK)
            except Exception as e:
                print(f"{now:%Y-%m-%d %H:%M} state save failed ({type(e).__name__}: {str(e)[:150]})", flush=True)
        if a.once:
            return
        wait = CFG["poll_seconds"] if is_open else 300
        time.sleep(max(5, wait - (time.time() % wait)))


if __name__ == "__main__":
    main()
