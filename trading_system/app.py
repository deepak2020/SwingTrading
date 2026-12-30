"""
Portfolio dashboard — a small local web app for the OMXS30 momentum system.

Reads the paper book (state.json), pulls live prices, and renders:
  - account value, cash, invested, exposure, total P/L vs starting capital
  - a positions table: shares, entry, now, peak, P/L, trailing-stop level + distance
  - this week's signal (top-N buy / buffer hold) with your holdings marked
  - an equity curve that accumulates one point per day the dashboard is opened

Run:  cd trading_system && python app.py     then open http://127.0.0.1:5000
It is read-only: it never places orders. Use run.py for rebalance/stops.
"""

import json
import os
import time
from datetime import date

import pandas as pd
import requests
from flask import Flask, Response, jsonify, redirect, render_template_string, request

import config
import engine
import sr_book
import strategy

app = Flask(__name__)

EQUITY_HISTORY_FILE = os.path.join(config.DATA_DIR, "equity_history.json")

# ---- optional password gate (required when hosting online) ----
# Set DASHBOARD_PASSWORD in the host's env to require a login. If unset (local
# use) the dashboard is open. Served over HTTPS by the host, so basic-auth
# credentials are encrypted in transit.
DASHBOARD_PASSWORD = os.environ.get("DASHBOARD_PASSWORD", "")

# Log the storage mode at import (shows in Render logs under gunicorn too).
print(f"[dashboard] storage mode: {engine.storage_mode()}"
      f"{'  (edits persist)' if engine.storage_mode() == 'postgres' else '  (EPHEMERAL — set DATABASE_URL to persist edits)'}",
      flush=True)


@app.before_request
def _require_auth():
    if request.path == "/healthz":
        return  # keep-awake ping: no auth, no heavy work
    if not DASHBOARD_PASSWORD:
        return  # no password configured -> open (local dev)
    auth = request.authorization
    if not auth or auth.password != DASHBOARD_PASSWORD:
        return Response("Login required", 401,
                        {"WWW-Authenticate": 'Basic realm="Portfolio"'})


@app.route("/healthz")
def healthz():
    # Cheap liveness endpoint for an external uptime pinger to hit every ~10 min,
    # keeping a free-tier host from sleeping. Deliberately does NOT fetch prices.
    # 'storage' tells you whether edits persist: "postgres" = safe across
    # restarts; "file" = ephemeral on free hosts (set DATABASE_URL to fix).
    return {"status": "ok", "storage": engine.storage_mode()}, 200

# In-memory price cache so a page refresh doesn't re-fetch 29 tickers every time.
_CACHE = {"prices": None, "ohlc": None, "index": None, "ts": 0.0}
_CACHE_TTL = 300  # 5 minutes — matches the page's 5-min auto-refresh

# Manual data-provider override. "auto" = Yahoo, falling back to Stooq only on
# a hard failure per ticker. "stooq" = skip Yahoo entirely -- for the case
# Yahoo can't self-detect: a feed-wide outage where it still returns 200 OK
# with stale data, which doesn't look like a failure to the auto path.
_PROVIDER = {"value": "auto"}

# Separate cache for the Nifty 50 book (fetched lazily when /nifty is opened,
# so the main dashboard never waits on 50 extra tickers).
_NIFTY_CACHE = {"ohlc": None, "ts": 0.0}

_INDEX_TICKER = "^OMX"   # OMXS30 index on Yahoo


def _fetch_index():
    """Daily closes of the OMXS30 index (~1y) for the market-context card."""
    from urllib.parse import quote
    hosts = ["query1.finance.yahoo.com", "query2.finance.yahoo.com"]
    sess = requests.Session()
    sess.headers.update({"User-Agent": "Mozilla/5.0"})
    for attempt in range(4):
        try:
            r = sess.get(f"https://{hosts[attempt % 2]}/v8/finance/chart/{quote(_INDEX_TICKER)}",
                         params={"range": "1y", "interval": "1d"}, timeout=30)
            if r.status_code == 200:
                res = r.json()["chart"]["result"][0]
                idx = pd.to_datetime(res["timestamp"], unit="s").normalize()
                close = res["indicators"]["quote"][0]["close"]
                return pd.Series(close, index=idx, dtype=float).dropna()
        except Exception:
            time.sleep(0.3 * (attempt + 1))
    return None


def _try_fetch_prices(provider):
    """Try one provider end-to-end (OHLC, then close-only). Returns (prices,
    ohlc) -- ohlc may be None even on success (close-only fallback), and both
    are None if this provider produced nothing usable."""
    ohlc = None
    try:
        ohlc = strategy.fetch_ohlc(config.TICKERS, years=config.SR_HISTORY_YEARS, provider=provider)
    except Exception:
        ohlc = None
    if ohlc is not None and not ohlc["close"].empty:
        return ohlc["close"], ohlc
    try:
        prices = strategy.fetch_prices(config.TICKERS, provider=provider)
    except Exception:
        prices = None
    if prices is not None and not prices.empty:
        return prices, None
    return None, None


def get_prices(force=False):
    """Refresh the shared cache once per TTL. Pulls daily OHLC (used by both the
    momentum book's closes and the S/R paper book); falls back to close-only if
    the OHLC fetch fails so the momentum book always works."""
    if force or _CACHE["prices"] is None or (time.time() - _CACHE["ts"]) > _CACHE_TTL:
        provider = _PROVIDER["value"]
        prices, ohlc = _try_fetch_prices(provider)
        if prices is None and provider != "auto":
            # The forced/non-default provider came back with nothing at all
            # (e.g. Stooq unreachable from this host) -- fall back to auto
            # (Yahoo) rather than serve a blank dashboard, and un-stick the
            # override so future loads don't keep hitting the same dead end.
            _PROVIDER["value"] = "auto"
            prices, ohlc = _try_fetch_prices("auto")
        if prices is not None:
            _CACHE["ohlc"] = ohlc
            _CACHE["prices"] = prices
            _CACHE["index"] = _fetch_index()
            _CACHE["ts"] = time.time()
        # else: every provider came back empty (e.g. no network at all) --
        # keep serving whatever was cached before rather than blank it out.
    return _CACHE["prices"]


def index_snapshot():
    """Level, day change, and 20-week-SMA regime for the OMXS30 index (or None)."""
    ix = _CACHE.get("index")
    if ix is None or len(ix) < 2:
        return None
    level = float(ix.iloc[-1])
    chg = (level / float(ix.iloc[-2]) - 1) * 100
    weekly = ix.resample("W-FRI").last().dropna()
    sma = weekly.rolling(config.TREND_SMA_WEEKS).mean().iloc[-1] if len(weekly) >= config.TREND_SMA_WEEKS else None
    vs_sma = (level / float(sma) - 1) * 100 if sma is not None and pd.notna(sma) else None
    return {
        "level": round(level, 1),
        "chg": round(chg, 2),
        "vs_sma": round(vs_sma, 1) if vs_sma is not None else None,
        "regime": ("uptrend" if vs_sma >= 0 else "downtrend") if vs_sma is not None else "n/a",
    }


def _load_equity_history():
    if os.path.exists(EQUITY_HISTORY_FILE):
        try:
            with open(EQUITY_HISTORY_FILE) as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return []
    return []


def _log_equity(value):
    """Record one equity point per calendar day (last write of the day wins)."""
    hist = _load_equity_history()
    today = date.today().isoformat()
    if hist and hist[-1]["date"] == today:
        hist[-1]["value"] = round(value, 2)
    else:
        hist.append({"date": today, "value": round(value, 2)})
    with open(EQUITY_HISTORY_FILE, "w") as f:
        json.dump(hist, f, indent=2)
    return hist


def build_snapshot(force=False):
    prices = get_prices(force=force)
    px = strategy.latest_prices(prices)
    prev_px = prices.ffill().iloc[-2] if len(prices) > 1 else px   # previous close, for today's change
    state = engine.load_state()
    sig = strategy.weekly_signal(prices)
    held = set(state["positions"])

    # --- positions ---
    positions = []
    invested = 0.0
    for tkr, pos in state["positions"].items():
        now = float(px.get(tkr, pos["entry"]))
        # Peak = highest close since entry (derived live), so the trailing stop
        # ratchets up as the stock rises. The stored peak alone goes stale because
        # nothing bumps it between CLI runs.
        peak = float(pos.get("peak", pos["entry"]))
        since = pos.get("since")
        try:
            if since and tkr in prices.columns:
                hist_peak = prices[tkr].loc[since:].max()
                if pd.notna(hist_peak):
                    peak = max(peak, float(hist_peak))
        except Exception:
            pass
        peak = max(peak, now, float(pos["entry"]))
        prev = float(prev_px.get(tkr, now))
        value = pos["shares"] * now
        invested += value
        stop_price = peak * (1 - config.TRAIL_STOP_PCT)
        positions.append({
            "ticker": tkr,
            "name": strategy.NAMES.get(tkr, tkr),
            "shares": pos["shares"],
            "entry": round(pos["entry"], 2),
            "now": round(now, 2),
            "peak": round(peak, 2),
            "day_chg": round((now / prev - 1) * 100, 1) if prev else None,
            "day_sek": round(pos["shares"] * (now - prev), 0) if prev else None,
            "value": round(value, 2),
            "pl_pct": round((now / pos["entry"] - 1) * 100, 1),
            "pl_sek": round(pos["shares"] * (now - pos["entry"]), 0),
            "stop_price": round(stop_price, 2),
            "stop_dist_pct": round((now / stop_price - 1) * 100, 1) if stop_price else None,
            "since": pos.get("since", ""),
        })
    positions.sort(key=lambda p: p["value"], reverse=True)
    for p in positions:
        p["weight"] = round(p["value"] / invested * 100, 1) if invested else 0.0

    # --- recommended actions: cross-reference holdings with this week's signal ---
    target = sig["target"]                      # top-N names to own
    hold_ok = sig["hold_ok"]                    # top-(N+buffer) names ok to keep
    rank_of = {t: i + 1 for i, (t, _, _) in enumerate(sig["ranking"])}
    buf = config.TOP_N + config.RANK_BUFFER

    def _fee(notional):
        return round(max(notional * config.COMMISSION_PCT, config.COMMISSION_MIN))

    sell, hold = [], []
    for p in positions:
        t, now, stop = p["ticker"], p["now"], p["stop_price"]
        if stop and now <= stop:
            p["action"] = "SELL"
            p["action_reason"] = f"{config.TRAIL_STOP_PCT:.0%} trailing stop hit"
        elif t not in hold_ok:
            p["action"] = "SELL"
            p["action_reason"] = (f"fell to rank {rank_of[t]} (outside top {buf})"
                                  if t in rank_of else "lost its uptrend (below 20-week SMA)")
        else:
            p["action"] = "HOLD"
            p["action_reason"] = f"rank {rank_of.get(t, '-')} — inside top {buf}"
        (sell if p["action"] == "SELL" else hold).append(
            {"ticker": t, "name": p["name"], "reason": p["action_reason"],
             "fee": _fee(p["value"])})

    slots = max(0, config.TOP_N - len(hold))    # open slots after keeping the holds
    alloc = (state["cash"] + invested) * config.MAX_EXPOSURE / config.TOP_N
    buy = []
    for t, m, _ in sig["ranking"]:
        if len(buy) >= slots:
            break
        if t in target and t not in held:
            buy.append({"ticker": t, "name": strategy.NAMES.get(t, t),
                        "mom": round(m * 100, 1), "rank": rank_of[t], "fee": _fee(alloc)})
    actions = {"sell": sell, "buy": buy, "hold": hold,
               "fee_total": sum(a["fee"] for a in sell) + sum(a["fee"] for a in buy)}

    signal_list = []
    for i, (t, m, _) in enumerate(sig["ranking"][:buf]):
        core = i < config.TOP_N
        act = ("OWN — core" if t in held else "BUY now") if core else \
              ("keep (buffer)" if t in held else "watch")
        signal_list.append({"rank": i + 1, "ticker": t, "name": strategy.NAMES.get(t, t),
                            "mom": round(m * 100, 1), "action": act, "held": t in held})

    account_value = engine.portfolio_value(state, px)
    hist = _log_equity(account_value)

    # P/L is measured against NET CONTRIBUTIONS (what you actually put in), not a
    # fixed 100k — so SIP top-ups (recorded via "Set cash") don't count as profit.
    deposited = float(state.get("deposited", config.CAPITAL))
    total_pl = account_value - deposited
    # Brokerage paid = the larger of what we've tracked on app trades and the
    # brokerage implied by the positions currently held (each was bought once).
    # This keeps the figure honest for holdings entered before fee-tracking, via
    # "Save" corrections, or on a fresh database — it never shows 0 while you hold.
    implied_entry_fees = sum(
        max(p["shares"] * p["entry"] * config.COMMISSION_PCT, config.COMMISSION_MIN)
        for p in positions)
    fees_paid = max(state.get("fees_paid", 0.0), implied_entry_fees)
    gross_pl = total_pl + fees_paid                    # profit before brokerage
    fee_drag_pct = round(fees_paid / gross_pl * 100, 1) if gross_pl > 0 else None
    return {
        "as_of": sig["asof"],
        "updated": time.strftime("%Y-%m-%d %H:%M", time.localtime(_CACHE["ts"])),
        "account_value": round(account_value, 0),
        "cash": round(state["cash"], 0),
        "deposited": round(deposited, 0),
        "invested": round(invested, 0),
        "exposure_pct": round(invested / account_value * 100, 1) if account_value else 0.0,
        "start_capital": config.CAPITAL,
        "total_pl": round(total_pl, 0),
        "total_pl_pct": round(total_pl / deposited * 100, 1) if deposited else 0.0,
        "n_positions": len(positions),
        "top_n": config.TOP_N,
        "trail_pct": int(config.TRAIL_STOP_PCT * 100),
        "fees_paid": round(fees_paid),
        "fee_drag_pct": fee_drag_pct,
        "brokerage_min": config.COMMISSION_MIN,
        "brokerage_pct": config.COMMISSION_PCT * 100,
        "positions": positions,
        "actions": actions,
        "signal": signal_list,
        "index": index_snapshot(),
        "equity_history": hist,
        "sr": _sr_snapshot(),
    }


def _sr_snapshot():
    """The editable Trailing-S/R paper book: your recorded S/R positions evaluated
    against the live signal (buy/sell). None if the OHLC feed was unavailable."""
    ohlc = _CACHE.get("ohlc")
    if not ohlc:
        return None
    try:
        state = engine.load_state("sr")
        if sr_book.sync_monthly_sip(state, config.SR_SIP_MONTHLY):
            engine.save_state(state, "sr")
        data = sr_book.live_book(ohlc, state)
        if data is not None:
            data["sip_monthly"] = config.SR_SIP_MONTHLY
        return data
    except Exception:
        return None


PAGE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Portfolio — Trailing S/R</title>
<style>
  :root {
    --bg:#0b0f17; --card:#141b2b; --card2:#1b2436; --line:#26324a;
    --text:#e6ebf5; --muted:#8b98b0; --accent:#3b82f6; --pos:#22c55e; --neg:#ef4444;
  }
  @media (prefers-color-scheme: light) {
    :root { --bg:#f4f6fb; --card:#ffffff; --card2:#f0f3f9; --line:#e2e8f0;
            --text:#111827; --muted:#6b7280; }
  }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--text);
    font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif; }
  .wrap { max-width:1000px; margin:0 auto; padding:20px 16px 60px; }
  header { display:flex; flex-wrap:wrap; align-items:baseline; gap:8px 14px; margin-bottom:6px; }
  h1 { font-size:20px; margin:0; font-weight:650; }
  .sub { color:var(--muted); font-size:13px; }
  .refresh { margin-left:auto; }
  a.btn { text-decoration:none; background:var(--accent); color:#fff; padding:7px 14px;
    border-radius:8px; font-size:13px; font-weight:600; }
  .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr));
    gap:12px; margin:16px 0 22px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px 16px; }
  .card .label { color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.04em; }
  .card .val { font-size:24px; font-weight:680; margin-top:4px; }
  .pos { color:var(--pos); } .neg { color:var(--neg); }
  h2 { font-size:15px; margin:26px 0 10px; font-weight:640; }
  table { width:100%; border-collapse:collapse; background:var(--card);
    border:1px solid var(--line); border-radius:12px; overflow:hidden; }
  th,td { padding:9px 12px; text-align:right; border-bottom:1px solid var(--line); white-space:nowrap; }
  th:first-child,td:first-child { text-align:left; }
  th { color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.03em; font-weight:600; }
  tr:last-child td { border-bottom:none; }
  tbody tr:hover { background:var(--card2); }
  .tag { display:inline-block; font-size:11px; padding:1px 7px; border-radius:99px;
    background:var(--card2); color:var(--muted); border:1px solid var(--line); }
  .tag.held { background:rgba(34,197,94,.15); color:var(--pos); border-color:transparent; }
  .tag.buy { background:rgba(59,130,246,.15); color:var(--accent); border-color:transparent; }
  .bar { height:6px; background:var(--card2); border-radius:99px; overflow:hidden; min-width:60px; }
  .bar > span { display:block; height:100%; background:var(--accent); }
  .empty { background:var(--card); border:1px dashed var(--line); border-radius:12px;
    padding:26px; text-align:center; color:var(--muted); }
  .tablescroll { overflow-x:auto; }
  svg { width:100%; height:auto; display:block; }
  .foot { color:var(--muted); font-size:12px; margin-top:26px; }
  code { background:var(--card2); padding:1px 6px; border-radius:5px; font-size:13px; }
  a.btn.ghost { background:transparent; color:var(--accent); border:1px solid var(--accent); }
  input, select { background:var(--card2); border:1px solid var(--line); color:var(--text);
    padding:8px 10px; border-radius:8px; font-size:15px; min-width:0; }
  input { width:100px; }
  label { display:inline-flex; flex-direction:column; gap:4px; font-size:11px;
    text-transform:uppercase; letter-spacing:.03em; color:var(--muted); }
  button { background:var(--accent); color:#fff; border:none; padding:9px 16px; border-radius:8px;
    font-weight:600; cursor:pointer; font-size:14px; }
  button.danger { background:transparent; color:var(--neg); border:1px solid var(--neg); }
  .editcard { background:var(--card); border:1px solid var(--line); border-radius:12px;
    padding:14px 16px; margin-bottom:10px; }
  .editcard .ename { font-weight:640; margin-bottom:10px; }
  .frow { display:flex; flex-wrap:wrap; gap:10px 14px; align-items:flex-end; }
  .frow form { display:flex; flex-wrap:wrap; gap:10px 12px; align-items:flex-end; }
  .hint { color:var(--muted); font-size:12px; margin:2px 0 14px; }
  .actions { background:var(--card); border:1px solid var(--line); border-radius:12px; overflow:hidden; }
  .act { display:flex; align-items:center; gap:10px; padding:11px 14px; border-bottom:1px solid var(--line); }
  .act:last-child { border-bottom:none; }
  .pill { font-size:11px; font-weight:700; padding:2px 9px; border-radius:99px;
    letter-spacing:.03em; white-space:nowrap; }
  .pill.sell { background:rgba(239,68,68,.16); color:var(--neg); }
  .pill.buy { background:rgba(59,130,246,.16); color:var(--accent); }
  .pill.hold { background:var(--card2); color:var(--muted); }
  .summary { color:var(--muted); font-size:13px; margin:2px 0 12px; }
</style>
</head>
<body><div class="wrap">
  <header>
    <h1>Portfolio</h1>
    <span class="sub">Trailing S/R · buy the dip, {{d.sr.trail_pct if d.sr else 20}}% trailing stop · week ending {{d.as_of}}</span>
    <span class="refresh">
      <a class="btn ghost" href="/nifty">🇮🇳 Nifty</a>
      <a class="btn ghost" href="/dip">📉 Dip</a>
      <a class="btn ghost" href="/intraday">⚡ Intraday</a>
      <a class="btn ghost" href="/mom6">🏆 Top 6</a>
      <a class="btn ghost" href="/options">🧾 Options</a>
      <a class="btn ghost" href="/backtest">📊 Backtest</a>
      {% if edit %}<a class="btn" href="/">✓ Done</a>
      {% else %}<a class="btn ghost" href="?edit=1">✎ Edit</a>
      <a class="btn" href="?refresh=1">↻ Refresh</a>{% endif %}
    </span>
  </header>

  {% if d.positions %}
  <div class="warn" style="background:rgba(245,158,11,.12);border:1px solid #f59e0b;border-radius:12px;padding:12px 16px;margin:14px 0;font-size:13.5px">
    ⚠ <strong>{{d.n_positions}} old momentum position(s) still need moving.</strong>
    Tap <strong>✎ Edit</strong>, scroll to <strong>Momentum cleanup</strong> below, and use
    <strong>→ Move to S/R</strong> on each one to transfer it into this book as-is (same shares, same entry
    price — not a sell/rebuy).
  </div>
  {% endif %}

  {% if d.sr %}
  <div class="cards">
    <div class="card"><div class="label">S/R value</div>
      <div class="val">{{ "{:,.0f}".format(d.sr.account_value) }} <span class="sub">SEK</span></div></div>
    <div class="card"><div class="label">S/R P/L <span class="sub">net</span></div>
      <div class="val {{ 'pos' if d.sr.total_pl>=0 else 'neg' }}">
        {{ '+' if d.sr.total_pl>=0 else '' }}{{ "{:,.0f}".format(d.sr.total_pl) }}
        <span class="sub">({{ '+' if d.sr.total_pl_pct>=0 else '' }}{{d.sr.total_pl_pct}}%)</span></div>
      <div class="sub">on {{ "{:,.0f}".format(d.sr.deposited) }} put in · after fees</div></div>
    <div class="card"><div class="label">S/R cash</div>
      <div class="val">{{ "{:,.0f}".format(d.sr.cash) }}</div></div>
    <div class="card"><div class="label">S/R exposure</div>
      <div class="val">{{d.sr.exposure_pct}}% <span class="sub">{{d.sr.n_positions}}/{{d.sr.max_pos}}</span></div></div>
    <div class="card"><div class="label">Today's P/L</div>
      <div class="val {{ 'pos' if d.sr.today_pl>=0 else 'neg' }}">
        {{ '+' if d.sr.today_pl>=0 else '' }}{{ "{:,.0f}".format(d.sr.today_pl) }} <span class="sub">SEK</span></div></div>
    <div class="card"><div class="label">Brokerage paid</div>
      <div class="val">{{ "{:,.0f}".format(d.sr.fees_paid) }}
        <span class="sub">SEK · {{d.sr.brokerage_min}}/trade</span></div></div>
  </div>

  <div class="summary">Sell {{d.sr.sell_signals|length}} · Buy {{d.sr.buy_signals|length}}{% if d.sr.topup_suggestions %} · Top-up {{d.sr.topup_suggestions|length}}{% endif %}
    {% if not d.sr.sell_signals and not d.sr.buy_signals and not d.sr.topup_suggestions %}— nothing to do.{% endif %}
    <br><span class="sub">BUY confirmed at the Friday close of {{d.sr.signal_week}} (stable all week — buy Monday).
    SELL checked live ({{d.sr.as_of}}).{% if d.sr.topup_suggestions %} TOP-UP: all 6 slots full — idle SIP cash split equally across all 6 holdings.{% endif %}</span></div>
  {% if d.sr.sell_signals or d.sr.buy_signals or d.sr.topup_suggestions %}
  <div class="actions">
    {% for a in d.sr.sell_signals %}
    <div class="act"><span class="pill sell">SELL</span>
      <strong>{{a.name}}</strong> <span class="sub">{{a.ticker}} · {{a.reason}} · {{a.shares}} sh @ ~{{a.price}}</span></div>
    {% endfor %}
    {% for a in d.sr.buy_signals %}
    <div class="act"><span class="pill buy">BUY</span>
      <strong>{{a.name}}</strong> <span class="sub">{{a.ticker}} · <strong>~{{ "{:,.0f}".format(a.alloc_sek) }} SEK (~{{a.sugg_shares}} sh)</strong>
      · now {{a.now}} (<span class="{{ 'neg' if a.stale else '' }}">{{ '+' if a.moved_pct>=0 else '' }}{{a.moved_pct}}% since signal</span>){% if a.stale %} ⚠ ran away{% endif %}</span></div>
    {% endfor %}
    {% for a in d.sr.topup_suggestions %}
    <div class="act"><span class="pill buy">TOP-UP</span>
      <strong>{{a.name}}</strong> <span class="sub">{{a.ticker}} · P/L <span class="{{ 'pos' if a.gain_pct>=0 else 'neg' }}">{{ '+' if a.gain_pct>=0 else '' }}{{a.gain_pct}}%</span> · <strong>~{{ "{:,.0f}".format(a.alloc_sek) }} SEK (~{{a.sugg_shares}} sh)</strong>
      · now {{a.now}}</span></div>
    {% endfor %}
  </div>
  {% endif %}

  <h2>S/R holdings</h2>
  {% if edit %}
  <p class="hint">Record your real S/R fills. The stop level and peak are computed from
    live prices — you only enter shares, price, and (optionally) the buy date.</p>
  {% for p in d.sr.positions %}
  <div class="editcard">
    <div class="ename"><span class="pill {{p.action|lower}}">{{p.action}}</span>
      {{p.name}} <span class="sub">{{p.ticker}} · now {{p.now}}{% if p.day_chg_pct is not none %} · today <span class="{{ 'pos' if p.day_chg_pct>=0 else 'neg' }}">{{ '+' if p.day_chg_pct>=0 else '' }}{{p.day_chg_pct}}%</span>{% endif %} · stop {{p.stop_price}}
      · P/L</span> <span class="{{ 'pos' if p.pl_pct>=0 else 'neg' }}">{{ '+' if p.pl_pct>=0 else '' }}{{p.pl_pct}}%</span></div>
    <div class="frow">
      <form method="post" action="/sr/position/update">
        <input type="hidden" name="ticker" value="{{p.ticker}}">
        <label>Shares<input type="number" name="shares" value="{{p.shares}}" min="1" step="1" inputmode="numeric"></label>
        <label>Entry price<input type="number" name="price" value="{{p.entry}}" min="0" step="0.01" inputmode="decimal"></label>
        <label>Buy date<input type="date" name="since" value="{{p.since}}"></label>
        <button>Save</button>
      </form>
      <form method="post" action="/sr/position/sell" onsubmit="return confirm('Sell all {{p.shares}} {{p.ticker}} from the S/R book?');">
        <input type="hidden" name="ticker" value="{{p.ticker}}">
        <label>Sell @<input type="number" name="price" value="{{p.now}}" min="0" step="0.01" inputmode="decimal"></label>
        <button class="danger">Sell</button>
      </form>
    </div>
  </div>
  {% endfor %}
  <div class="editcard">
    <div class="ename">＋ Add S/R position</div>
    <form class="frow" method="post" action="/sr/position/add">
      <label>Stock<select name="ticker">
        {% for t, n in universe %}<option value="{{t}}">{{n}} ({{t}})</option>{% endfor %}
      </select></label>
      <label>Shares<input type="number" name="shares" min="1" step="1" inputmode="numeric" required></label>
      <label>Price<input type="number" name="price" min="0" step="0.01" inputmode="decimal" required></label>
      <label>Buy date<input type="date" name="since"></label>
      <button>Add</button>
    </form>
  </div>
  {% if d.sr.positions %}
  <div class="editcard">
    <div class="ename">↑ Top up a holding <span class="sub">blends into the existing position</span></div>
    <form class="frow" method="post" action="/sr/position/topup">
      <label>Stock<select name="ticker">
        {% for p in d.sr.positions %}<option value="{{p.ticker}}">{{p.name}} ({{p.ticker}})</option>{% endfor %}
      </select></label>
      <label>Extra shares<input type="number" name="shares" min="1" step="1" inputmode="numeric" required></label>
      <label>Fill price<input type="number" name="price" min="0" step="0.01" inputmode="decimal" required></label>
      <button>Top up</button>
    </form>
    <p class="hint" style="margin:8px 0 0">Use this to record the suggested top-ups above, or any other add-to-a-winner
      fill — the new entry price becomes the share-weighted average of what you already held and this fill.</p>
  </div>
  {% endif %}
  <div class="editcard">
    <div class="ename">S/R cash <span class="sub">deposit / withdraw</span></div>
    <form class="frow" method="post" action="/sr/cash">
      <label>Balance (SEK)<input type="number" name="cash" value="{{ "%.2f"|format(d.sr.cash) }}" step="0.01" inputmode="decimal"></label>
      <button>Set cash</button>
    </form>
    <p class="hint" style="margin:8px 0 0">Your {{ "{:,.0f}".format(d.sr.sip_monthly) }} SEK monthly SIP is now credited
      automatically on the 1st of each month — use this form only for extra deposits/withdrawals beyond that (e.g. a bonus
      top-up, or a partial withdrawal). Any change here is treated as a deposit/withdrawal, not profit — the P/L baseline
      moves with it. Currently measured against {{ "{:,.0f}".format(d.sr.deposited) }} SEK put in.</p>
  </div>

  <div class="editcard">
    <div class="ename">Correct S/R cash <span class="sub">bookkeeping fix · no P/L impact</span></div>
    <form class="frow" method="post" action="/sr/cash/correct">
      <label>Adjust by (SEK)<input type="number" name="amount" value="0" step="0.01" inputmode="decimal"></label>
      <button>Apply correction</button>
    </form>
    <p class="hint" style="margin:8px 0 0">Use only to fix a known bookkeeping error. Unlike "Set cash" above, this does
      <strong>not</strong> move the deposited baseline. Positive = add cash, negative = remove.</p>
  </div>
  {% elif d.sr.positions %}
  <div class="tablescroll"><table>
    <thead><tr><th>Stock</th><th>Shares</th><th>Entry</th><th>Now</th><th>Today</th><th>P/L</th><th>Peak</th><th>Stop @</th><th>To stop</th><th>Value</th></tr></thead><tbody>
    {% for p in d.sr.positions %}
    <tr>
      <td><strong>{{p.name}}</strong> <span class="sub">{{p.ticker}}</span><br>
        <span class="pill {{p.action|lower}}">{{p.action}}</span></td>
      <td>{{p.shares}}</td><td>{{p.entry}}</td><td>{{p.now}}</td>
      <td class="{{ 'pos' if p.day_chg_pct and p.day_chg_pct>=0 else 'neg' }}">
        {% if p.day_chg_pct is not none %}{{ '+' if p.day_chg_pct>=0 else '' }}{{p.day_chg_pct}}%<br>
        <span class="sub">{{ '+' if p.day_sek>=0 else '' }}{{ "{:,.0f}".format(p.day_sek) }}</span>{% else %}—{% endif %}</td>
      <td class="{{ 'pos' if p.pl_pct>=0 else 'neg' }}">{{ '+' if p.pl_pct>=0 else '' }}{{p.pl_pct}}%<br>
        <span class="sub">{{ '+' if p.pl_sek>=0 else '' }}{{ "{:,.0f}".format(p.pl_sek) }}</span></td>
      <td>{{p.peak}}</td>
      <td>{{p.stop_price}}</td>
      <td class="{{ 'neg' if p.stop_dist_pct is not none and p.stop_dist_pct < 5 else '' }}">
        {% if p.stop_dist_pct is not none %}{{p.stop_dist_pct}}%{% else %}—{% endif %}</td>
      <td>{{ "{:,.0f}".format(p.value) }}</td>
    </tr>
    {% endfor %}
    </tbody></table></div>
  {% else %}
  <div class="empty">No S/R positions yet.<br>
    Tap <strong>✎ Edit</strong> to record what you've bought for the S/R strategy —
    the <strong>BUY</strong> signals above are where it would start.</div>
  {% endif %}

  <h2>S/R watchlist <span class="sub">confirmed at Friday close {{d.sr.signal_week}} · buy Monday</span></h2>
  {% if d.sr.watch %}
  <div class="tablescroll"><table>
    <thead><tr><th>Stock</th><th>Support</th><th>Low vs sup</th><th>Signal close</th><th>Now</th><th>Since signal</th><th>Buy ~</th><th></th></tr></thead><tbody>
    {% for s in d.sr.watch %}
    <tr>
      <td><strong>{{s.name}}</strong> <span class="sub">{{s.ticker}}</span></td>
      <td>{{s.support}}</td>
      <td class="{{ 'pos' if s.low_vs_sup>=0 else 'neg' }}">{{ '+' if s.low_vs_sup>=0 else '' }}{{s.low_vs_sup}}%</td>
      <td>{{s.price}}</td>
      <td>{{s.now}}</td>
      <td class="{{ 'neg' if s.stale else '' }}">{{ '+' if s.moved_pct>=0 else '' }}{{s.moved_pct}}%{% if s.stale %} ⚠{% endif %}</td>
      <td>{{s.sugg_shares}} sh<br><span class="sub">{{ "{:,.0f}".format(s.alloc_sek) }} SEK</span></td>
      <td>{% if loop.index0 < d.sr.free_slots %}<span class="tag buy">buy now</span>{% else %}<span class="tag">full</span>{% endif %}</td>
    </tr>
    {% endfor %}
    </tbody></table></div>
  <p class="sub" style="margin-top:8px">“Buy ~” is 1/6 of your current S/R equity ({{ "{:,.0f}".format(d.sr.account_value) }} SEK ÷ {{d.sr.max_pos}}),
    at the live price — this reinvests profit (compounding), matching the backtest. Signal is the confirmed Friday close;
    a big “Since signal” move (⚠ over 4%) means the price ran away, so skip it. {{d.sr.free_slots}} free slot(s) of {{d.sr.max_pos}}.</p>
  {% else %}
  <p class="sub">Nothing dipped to support and bounced this week — no buys.</p>
  {% endif %}

  <h2>Watch this week <span class="sub">approaching support · a dip could trigger a Friday buy</span></h2>
  {% if d.sr.monitor %}
  <div class="tablescroll"><table>
    <thead><tr><th>Stock</th><th>Price</th><th>Support</th><th>Above support</th><th>Dip-to-buy</th><th></th></tr></thead><tbody>
    {% for s in d.sr.monitor %}
    <tr>
      <td><strong>{{s.name}}</strong> <span class="sub">{{s.ticker}}</span></td>
      <td>{{s.price}}</td>
      <td>{{s.support}}</td>
      <td class="{{ 'pos' if s.pct_above<=8 else '' }}">+{{s.pct_above}}%</td>
      <td>{{s.dip_to_buy}}</td>
      <td>{% if s.at_support %}<span class="tag buy">at support ⚠ watch Fri close</span>{% elif s.pct_above<=8 %}<span class="tag">near</span>{% else %}<span class="tag">far</span>{% endif %}</td>
    </tr>
    {% endfor %}
    </tbody></table></div>
  <p class="sub" style="margin-top:8px">Names in an uptrend hovering near support. A stock <strong>buys</strong> only if its
    low dips to the “Dip-to-buy” level <em>and</em> it closes the week up (bullish) — confirmed at Friday's close.
    “At support” names are at the decision point now; watch how they close Friday. Not yet buys.</p>
  {% else %}
  <p class="sub">Nothing near support in an uptrend right now — nothing to watch.</p>
  {% endif %}
  {% endif %}

  {% if edit and d.positions %}
  <h2 style="margin-top:34px;border-top:1px solid var(--line);padding-top:22px">
    Momentum cleanup <span class="sub">old book being retired — move these into S/R above</span></h2>
  {% for p in d.positions %}
  <div class="editcard">
    <div class="ename">{{p.name}} <span class="sub">{{p.ticker}} · {{p.shares}} sh @ {{p.entry}} · now {{p.now}}</span></div>
    <div class="frow">
      <form method="post" action="/position/move-to-sr" onsubmit="return confirm('Move {{p.shares}} {{p.ticker}} into the S/R book as-is (same shares, same entry {{p.entry}})? This does not sell it.');">
        <input type="hidden" name="ticker" value="{{p.ticker}}">
        <button>→ Move to S/R</button>
      </form>
      <form method="post" action="/position/sell" onsubmit="return confirm('Sell all {{p.shares}} {{p.ticker}}?');">
        <input type="hidden" name="ticker" value="{{p.ticker}}">
        <label>Sell @<input type="number" name="price" value="{{p.now}}" min="0" step="0.01" inputmode="decimal"></label>
        <button class="danger">Sell</button>
      </form>
    </div>
  </div>
  {% endfor %}
  <p class="hint">Once this list is empty, this section disappears on its own.</p>
  {% endif %}

  <div class="foot">Prices updated {{d.updated}} · auto-refreshes every 5 min during
    market hours (Mon–Fri 09:00–17:30 CET) · read-only dashboard, places no orders
    <br>Data source: <strong>{{ 'Stooq (forced)' if provider=='stooq' else 'Yahoo (auto → Stooq on failure)' }}</strong>
    {% if provider=='stooq' %}· <a href="/provider/auto">switch back to auto</a>
    {% else %}· <a href="/provider/stooq">force Stooq</a> if prices look stuck{% endif %}</div>
</div>
<script>
  // Auto-refresh every 5 min during Stockholm market hours (Mon-Fri 09:00-17:30),
  // skipped while editing. Outside hours it re-checks client-side but does NOT
  // reload, so it never churns the server overnight or on weekends. Stockholm
  // time is computed explicitly, so it's correct wherever the page is opened.
  (function () {
    if (location.search.includes("edit=1")) return;
    function marketOpen() {
      var p = new Intl.DateTimeFormat("en-US", {
        timeZone: "Europe/Stockholm", weekday: "short",
        hour: "2-digit", minute: "2-digit", hour12: false
      }).formatToParts(new Date());
      var g = function (t) { return p.find(function (x) { return x.type === t; }).value; };
      var wd = g("weekday");
      var hh = parseInt(g("hour"), 10); if (hh === 24) hh = 0;
      var mins = hh * 60 + parseInt(g("minute"), 10);
      var weekday = wd !== "Sat" && wd !== "Sun";
      return weekday && mins >= 540 && mins < 1050;   // 09:00 .. 17:30
    }
    function tick() {
      if (marketOpen()) { location.reload(); }        // in-hours: pull fresh data
      else { setTimeout(tick, 300000); }              // off-hours: just re-check, no reload
    }
    setTimeout(tick, 300000);
  })();
</script>
</body></html>
"""


BACKTEST_PAGE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Backtest — S/R + SIP</title>
<style>
  :root { --bg:#0b0f17; --card:#141b2b; --card2:#1b2436; --line:#26324a;
    --text:#e6ebf5; --muted:#8b98b0; --accent:#3b82f6; --pos:#22c55e; --neg:#ef4444; --warn:#f59e0b; }
  @media (prefers-color-scheme: light) {
    :root { --bg:#f4f6fb; --card:#fff; --card2:#f0f3f9; --line:#e2e8f0; --text:#111827; --muted:#6b7280; } }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text);
    font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif; }
  .wrap { max-width:1000px; margin:0 auto; padding:20px 16px 60px; }
  header { display:flex; flex-wrap:wrap; align-items:baseline; gap:8px 14px; margin-bottom:6px; }
  h1 { font-size:20px; margin:0; font-weight:650; }
  h2 { font-size:15px; margin:26px 0 10px; font-weight:640; }
  .sub { color:var(--muted); font-size:13px; }
  .back { margin-left:auto; text-decoration:none; background:transparent; color:var(--accent);
    border:1px solid var(--accent); padding:7px 14px; border-radius:8px; font-size:13px; font-weight:600; }
  .warn { background:rgba(245,158,11,.12); border:1px solid var(--warn); color:var(--text);
    border-radius:12px; padding:12px 16px; margin:14px 0; font-size:13.5px; }
  .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin:16px 0 4px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px 16px; }
  .card .label { color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.04em; }
  .card .val { font-size:22px; font-weight:680; margin-top:4px; }
  .pos { color:var(--pos); } .neg { color:var(--neg); }
  table { width:100%; border-collapse:collapse; background:var(--card);
    border:1px solid var(--line); border-radius:12px; overflow:hidden; }
  th,td { padding:8px 12px; text-align:right; border-bottom:1px solid var(--line); white-space:nowrap; }
  th:first-child,td:first-child { text-align:left; }
  th { color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.03em; font-weight:600; }
  tr:last-child td { border-bottom:none; }
  tbody tr:hover { background:var(--card2); }
  .tablescroll { overflow-x:auto; }
  .scrollbox { max-height:520px; overflow-y:auto; border:1px solid var(--line); border-radius:12px; }
  .scrollbox table { border:none; }
  .pill { font-size:11px; font-weight:700; padding:1px 7px; border-radius:99px; }
  .pill.buy { background:rgba(59,130,246,.16); color:var(--accent); }
  .pill.sell { background:rgba(239,68,68,.16); color:var(--neg); }
  .foot { color:var(--muted); font-size:12px; margin-top:26px; }
  code { background:var(--card2); padding:1px 6px; border-radius:5px; font-size:13px; }
</style>
</head>
<body><div class="wrap">
  <header>
    <h1>Strategy backtest</h1>
    <span class="sub">Trailing S/R · OMXS30 · 100,000 base + 25,000/mo SIP · {{b.start}} → {{b.end}}</span>
    <a class="back" href="/">← Dashboard</a>
  </header>

  <div class="warn">
    ⚠ <strong>This is a backtest on today's OMXS30 survivors — it is optimistic (survivorship bias).</strong>
    The realistic, survivorship-corrected return is about <strong>~10% CAGR</strong>. At ~10%, the same
    {{ "{:,.0f}".format(b.deposited) }} SEK of contributions would grow to roughly <strong>~11–12M</strong>,
    not the {{ "{:,.0f}".format(b.final) }} shown below. Use ~10% for planning; treat the figures here as the
    upside end, and the trade sequence as representative of how the strategy behaves.
  </div>

  <div class="cards">
    <div class="card"><div class="label">Total contributed</div>
      <div class="val">{{ "{:,.0f}".format(b.deposited) }} <span class="sub">SEK</span></div>
      <div class="sub">100k + 25k × {{b.n_sip}} months</div></div>
    <div class="card"><div class="label">Final value <span class="sub">backtest</span></div>
      <div class="val">{{ "{:,.0f}".format(b.final) }}</div></div>
    <div class="card"><div class="label">Profit <span class="sub">backtest</span></div>
      <div class="val {{ 'pos' if b.profit>=0 else 'neg' }}">{{ '+' if b.profit>=0 else '' }}{{ "{:,.0f}".format(b.profit) }}</div></div>
    <div class="card"><div class="label">Trades</div>
      <div class="val">{{b.n_buys + b.n_sells}}</div>
      <div class="sub">{{b.n_buys}} buys · {{b.n_sells}} sells</div></div>
  </div>

  <h2>Profit by year <span class="sub">investment gain, contributions netted out</span></h2>
  <div class="tablescroll"><table>
    <thead><tr><th>Year</th><th>Paid in</th><th>Year-end value</th><th>Profit that year</th></tr></thead><tbody>
    {% for y in b.yearly %}
    <tr><td>{{y.year}}</td><td>{{ "{:,.0f}".format(y.paid) }}</td><td>{{ "{:,.0f}".format(y.value) }}</td>
      <td class="{{ 'pos' if y.profit>=0 else 'neg' }}">{{ '+' if y.profit>=0 else '' }}{{ "{:,.0f}".format(y.profit) }}</td></tr>
    {% endfor %}
    </tbody></table></div>

  <h2>Every trade <span class="sub">{{b.trades|length}} buys &amp; sells</span></h2>
  <div class="scrollbox"><table>
    <thead><tr><th>Date</th><th>Action</th><th>Stock</th><th>Shares</th><th>Price</th><th>Value</th><th>Reason</th></tr></thead><tbody>
    {% for t in b.trades %}
    <tr>
      <td>{{t.date}}</td>
      <td><span class="pill {{t.action|lower}}">{{t.action}}</span></td>
      <td>{{t.name}}</td><td>{{t.shares}}</td><td>{{t.price}}</td>
      <td>{{ "{:,.0f}".format(t.value) }}</td>
      <td style="text-align:left">{{t.reason}}</td>
    </tr>
    {% endfor %}
    </tbody></table></div>

  <div class="foot">Strategy: buy a weekly dip to 12-week support in an uptrend (above the 40-week SMA, up week);
    exit on a 20% trailing stop or a 5% break below entry support; up to 6 equal-weight positions; profit reinvested.
    Backtest on Yahoo adjusted prices, Nordnet fees (0.15%, min 39 SEK). Survivorship-flattered — see the note above.</div>
</div>
</body></html>
"""


NIFTY_PAGE = r"""
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Nifty 50 — Trailing S/R</title>
<style>
  :root { --bg:#0b0f17; --card:#141b2b; --card2:#1b2436; --line:#26324a;
    --text:#e6ebf5; --muted:#8b98b0; --accent:#f59e0b; --blue:#3b82f6; --pos:#22c55e; --neg:#ef4444; }
  @media (prefers-color-scheme: light) {
    :root { --bg:#f4f6fb; --card:#fff; --card2:#f0f3f9; --line:#e2e8f0; --text:#111827; --muted:#6b7280; } }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text);
    font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif; }
  .wrap { max-width:1000px; margin:0 auto; padding:20px 16px 60px; }
  header { display:flex; flex-wrap:wrap; align-items:baseline; gap:8px 14px; margin-bottom:6px; }
  h1 { font-size:20px; margin:0; font-weight:650; }
  h2 { font-size:15px; margin:26px 0 10px; font-weight:640; }
  .sub { color:var(--muted); font-size:13px; }
  .refresh { margin-left:auto; display:flex; gap:8px; }
  a.btn { text-decoration:none; background:var(--accent); color:#111; padding:7px 14px;
    border-radius:8px; font-size:13px; font-weight:600; }
  a.btn.ghost { background:transparent; color:var(--accent); border:1px solid var(--accent); }
  .cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; margin:16px 0 22px; }
  .card { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:14px 16px; }
  .card .label { color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.04em; }
  .card .val { font-size:22px; font-weight:680; margin-top:4px; }
  .pos { color:var(--pos); } .neg { color:var(--neg); }
  table { width:100%; border-collapse:collapse; background:var(--card);
    border:1px solid var(--line); border-radius:12px; overflow:hidden; }
  th,td { padding:9px 12px; text-align:right; border-bottom:1px solid var(--line); white-space:nowrap; }
  th:first-child,td:first-child { text-align:left; }
  th { color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.03em; font-weight:600; }
  tr:last-child td { border-bottom:none; }
  tbody tr:hover { background:var(--card2); }
  .tag { display:inline-block; font-size:11px; padding:1px 7px; border-radius:99px;
    background:var(--card2); color:var(--muted); border:1px solid var(--line); }
  .tag.buy { background:rgba(245,158,11,.16); color:var(--accent); border-color:transparent; }
  .tablescroll { overflow-x:auto; }
  .empty { background:var(--card); border:1px dashed var(--line); border-radius:12px;
    padding:26px; text-align:center; color:var(--muted); }
  input, select { background:var(--card2); border:1px solid var(--line); color:var(--text);
    padding:8px 10px; border-radius:8px; font-size:15px; min-width:0; }
  input { width:110px; }
  label { display:inline-flex; flex-direction:column; gap:4px; font-size:11px;
    text-transform:uppercase; letter-spacing:.03em; color:var(--muted); }
  button { background:var(--accent); color:#111; border:none; padding:9px 16px; border-radius:8px;
    font-weight:600; cursor:pointer; font-size:14px; }
  button.danger { background:transparent; color:var(--neg); border:1px solid var(--neg); }
  .editcard { background:var(--card); border:1px solid var(--line); border-radius:12px;
    padding:14px 16px; margin-bottom:10px; }
  .editcard .ename { font-weight:640; margin-bottom:10px; }
  .frow { display:flex; flex-wrap:wrap; gap:10px 14px; align-items:flex-end; }
  .frow form { display:flex; flex-wrap:wrap; gap:10px 12px; align-items:flex-end; }
  .hint { color:var(--muted); font-size:12px; margin:2px 0 14px; }
  .actions { background:var(--card); border:1px solid var(--line); border-radius:12px; overflow:hidden; }
  .act { display:flex; align-items:center; gap:10px; padding:11px 14px; border-bottom:1px solid var(--line); }
  .act:last-child { border-bottom:none; }
  .pill { font-size:11px; font-weight:700; padding:2px 9px; border-radius:99px; white-space:nowrap; }
  .pill.sell { background:rgba(239,68,68,.16); color:var(--neg); }
  .pill.buy { background:rgba(245,158,11,.16); color:var(--accent); }
  .pill.hold { background:var(--card2); color:var(--muted); }
  .summary { color:var(--muted); font-size:13px; margin:2px 0 12px; }
  .foot { color:var(--muted); font-size:12px; margin-top:26px; }
</style>
</head>
<body><div class="wrap">
  <header>
    <h1>Nifty 50 <span class="sub">Trailing S/R · India</span></h1>
    <span class="sub">buy the dip · {{n.trail_pct}}% trailing stop · ₹ INR</span>
    <span class="refresh">
      <a class="btn ghost" href="/">← Dashboard</a>
      {% if edit %}<a class="btn" href="/nifty">✓ Done</a>
      {% else %}<a class="btn ghost" href="/nifty?edit=1">✎ Edit</a>
      <a class="btn" href="/nifty?refresh=1">↻ Refresh</a>{% endif %}
    </span>
  </header>

  {% if not n %}
  <div class="empty">Could not load Nifty prices right now — try ↻ Refresh in a minute.</div>
  {% else %}
  <div class="cards">
    <div class="card"><div class="label">Book value</div>
      <div class="val">₹{{ "{:,.0f}".format(n.account_value) }}</div></div>
    <div class="card"><div class="label">P/L <span class="sub">net</span></div>
      <div class="val {{ 'pos' if n.total_pl>=0 else 'neg' }}">
        {{ '+' if n.total_pl>=0 else '' }}{{ "{:,.0f}".format(n.total_pl) }}
        <span class="sub">({{ '+' if n.total_pl_pct>=0 else '' }}{{n.total_pl_pct}}%)</span></div>
      <div class="sub">on ₹{{ "{:,.0f}".format(n.deposited) }} put in</div></div>
    <div class="card"><div class="label">Cash</div>
      <div class="val">₹{{ "{:,.0f}".format(n.cash) }}</div></div>
    <div class="card"><div class="label">Exposure</div>
      <div class="val">{{n.exposure_pct}}% <span class="sub">{{n.n_positions}}/{{n.max_pos}}</span></div></div>
    <div class="card"><div class="label">Today's P/L</div>
      <div class="val {{ 'pos' if n.today_pl>=0 else 'neg' }}">
        {{ '+' if n.today_pl>=0 else '' }}₹{{ "{:,.0f}".format(n.today_pl) }}</div></div>
    <div class="card"><div class="label">Brokerage paid</div>
      <div class="val">₹{{ "{:,.0f}".format(n.fees_paid) }}
        <span class="sub">{{n.brokerage_pct}}%/side</span></div></div>
  </div>

  <div class="summary">Sell {{n.sell_signals|length}} · Buy {{n.buy_signals|length}}
    {% if not n.sell_signals and not n.buy_signals %}— nothing to do.{% endif %}
    <br><span class="sub">BUY confirmed at the Friday close of {{n.signal_week}} (stable all week — buy Monday).
    SELL checked live ({{n.as_of}}). NSE trades via your Indian brokerage.</span></div>
  {% if n.sell_signals or n.buy_signals %}
  <div class="actions">
    {% for a in n.sell_signals %}
    <div class="act"><span class="pill sell">SELL</span>
      <strong>{{a.name}}</strong> <span class="sub">{{a.ticker}} · {{a.reason}} · {{a.shares}} sh @ ~{{a.price}}</span></div>
    {% endfor %}
    {% for a in n.buy_signals %}
    <div class="act"><span class="pill buy">BUY</span>
      <strong>{{a.name}}</strong> <span class="sub">{{a.ticker}} · <strong>~₹{{ "{:,.0f}".format(a.alloc_sek) }} (~{{a.sugg_shares}} sh)</strong>
      · now {{a.now}} ({{ '+' if a.moved_pct>=0 else '' }}{{a.moved_pct}}% since signal){% if a.stale %} ⚠ ran away{% endif %}</span></div>
    {% endfor %}
  </div>
  {% endif %}

  <h2>Holdings</h2>
  {% if edit %}
  <p class="hint">Record your real NSE fills (₹). Stops and peaks are computed from live prices.</p>
  {% for p in n.positions %}
  <div class="editcard">
    <div class="ename"><span class="pill {{p.action|lower}}">{{p.action}}</span>
      {{p.name}} <span class="sub">{{p.ticker}} · now {{p.now}} · stop {{p.stop_price}} · P/L</span>
      <span class="{{ 'pos' if p.pl_pct>=0 else 'neg' }}">{{ '+' if p.pl_pct>=0 else '' }}{{p.pl_pct}}%</span></div>
    <div class="frow">
      <form method="post" action="/nifty/position/update">
        <input type="hidden" name="ticker" value="{{p.ticker}}">
        <label>Shares<input type="number" name="shares" value="{{p.shares}}" min="1" step="1" inputmode="numeric"></label>
        <label>Entry price<input type="number" name="price" value="{{p.entry}}" min="0" step="0.01" inputmode="decimal"></label>
        <label>Buy date<input type="date" name="since" value="{{p.since}}"></label>
        <button>Save</button>
      </form>
      <form method="post" action="/nifty/position/sell" onsubmit="return confirm('Sell all {{p.shares}} {{p.ticker}}?');">
        <input type="hidden" name="ticker" value="{{p.ticker}}">
        <label>Sell @<input type="number" name="price" value="{{p.now}}" min="0" step="0.01" inputmode="decimal"></label>
        <button class="danger">Sell</button>
      </form>
    </div>
  </div>
  {% endfor %}
  <div class="editcard">
    <div class="ename">＋ Add position</div>
    <form class="frow" method="post" action="/nifty/position/add">
      <label>Stock<select name="ticker">
        {% for t, nm in universe %}<option value="{{t}}">{{nm}} ({{t}})</option>{% endfor %}
      </select></label>
      <label>Shares<input type="number" name="shares" min="1" step="1" inputmode="numeric" required></label>
      <label>Price<input type="number" name="price" min="0" step="0.01" inputmode="decimal" required></label>
      <label>Buy date<input type="date" name="since"></label>
      <button>Add</button>
    </form>
  </div>
  <div class="editcard">
    <div class="ename">Cash <span class="sub">deposit / withdraw</span></div>
    <form class="frow" method="post" action="/nifty/cash">
      <label>Balance (₹)<input type="number" name="cash" value="{{ "%.2f"|format(n.cash) }}" step="0.01" inputmode="decimal"></label>
      <button>Set cash</button>
    </form>
    <p class="hint" style="margin:8px 0 0">Cash changes are treated as deposits/withdrawals — the P/L baseline moves with
      them. Currently measured against ₹{{ "{:,.0f}".format(n.deposited) }} put in.</p>
  </div>

  <div class="editcard">
    <div class="ename">Correct cash <span class="sub">bookkeeping fix · no P/L impact</span></div>
    <form class="frow" method="post" action="/nifty/cash/correct">
      <label>Adjust by (₹)<input type="number" name="amount" value="0" step="0.01" inputmode="decimal"></label>
      <button>Apply correction</button>
    </form>
    <p class="hint" style="margin:8px 0 0">Use only to fix a known bookkeeping error. Unlike "Set cash" above, this does
      <strong>not</strong> move the deposited baseline. Positive = add cash, negative = remove.</p>
  </div>
  {% elif n.positions %}
  <div class="tablescroll"><table>
    <thead><tr><th>Stock</th><th>Shares</th><th>Entry</th><th>Now</th><th>Today</th><th>P/L</th><th>Peak</th><th>Stop @</th><th>To stop</th><th>Value ₹</th></tr></thead><tbody>
    {% for p in n.positions %}
    <tr>
      <td><strong>{{p.name}}</strong> <span class="sub">{{p.ticker}}</span><br>
        <span class="pill {{p.action|lower}}">{{p.action}}</span></td>
      <td>{{p.shares}}</td><td>{{p.entry}}</td><td>{{p.now}}</td>
      <td class="{{ 'pos' if p.day_chg_pct and p.day_chg_pct>=0 else 'neg' }}">
        {% if p.day_chg_pct is not none %}{{ '+' if p.day_chg_pct>=0 else '' }}{{p.day_chg_pct}}%<br>
        <span class="sub">{{ '+' if p.day_sek>=0 else '' }}{{ "{:,.0f}".format(p.day_sek) }}</span>{% else %}—{% endif %}</td>
      <td class="{{ 'pos' if p.pl_pct>=0 else 'neg' }}">{{ '+' if p.pl_pct>=0 else '' }}{{p.pl_pct}}%<br>
        <span class="sub">{{ '+' if p.pl_sek>=0 else '' }}{{ "{:,.0f}".format(p.pl_sek) }}</span></td>
      <td>{{p.peak}}</td>
      <td>{{p.stop_price}}</td>
      <td class="{{ 'neg' if p.stop_dist_pct is not none and p.stop_dist_pct < 5 else '' }}">
        {% if p.stop_dist_pct is not none %}{{p.stop_dist_pct}}%{% else %}—{% endif %}</td>
      <td>{{ "{:,.0f}".format(p.value) }}</td>
    </tr>
    {% endfor %}
    </tbody></table></div>
  {% else %}
  <div class="empty">No Nifty positions yet.<br>
    Tap <strong>✎ Edit</strong> to record fills, or start from the BUY signals above.
    Paper-trade first — same rules as the Swedish book.</div>
  {% endif %}

  <h2>Watchlist <span class="sub">confirmed at Friday close {{n.signal_week}} · buy Monday</span></h2>
  {% if n.watch %}
  <div class="tablescroll"><table>
    <thead><tr><th>Stock</th><th>Support</th><th>Low vs sup</th><th>Signal close</th><th>Now</th><th>Since signal</th><th>Buy ~</th><th></th></tr></thead><tbody>
    {% for s in n.watch %}
    <tr>
      <td><strong>{{s.name}}</strong> <span class="sub">{{s.ticker}}</span></td>
      <td>{{s.support}}</td>
      <td class="{{ 'pos' if s.low_vs_sup>=0 else 'neg' }}">{{ '+' if s.low_vs_sup>=0 else '' }}{{s.low_vs_sup}}%</td>
      <td>{{s.price}}</td>
      <td>{{s.now}}</td>
      <td class="{{ 'neg' if s.stale else '' }}">{{ '+' if s.moved_pct>=0 else '' }}{{s.moved_pct}}%{% if s.stale %} ⚠{% endif %}</td>
      <td>{{s.sugg_shares}} sh<br><span class="sub">₹{{ "{:,.0f}".format(s.alloc_sek) }}</span></td>
      <td>{% if loop.index0 < n.free_slots %}<span class="tag buy">buy now</span>{% else %}<span class="tag">full</span>{% endif %}</td>
    </tr>
    {% endfor %}
    </tbody></table></div>
  {% else %}
  <p class="sub">Nothing dipped to support and bounced this week — no buys.</p>
  {% endif %}

  <h2>Watch this week <span class="sub">approaching support</span></h2>
  {% if n.monitor %}
  <div class="tablescroll"><table>
    <thead><tr><th>Stock</th><th>Price</th><th>Support</th><th>Above support</th><th>Dip-to-buy</th><th></th></tr></thead><tbody>
    {% for s in n.monitor %}
    <tr>
      <td><strong>{{s.name}}</strong> <span class="sub">{{s.ticker}}</span></td>
      <td>{{s.price}}</td>
      <td>{{s.support}}</td>
      <td class="{{ 'pos' if s.pct_above<=8 else '' }}">+{{s.pct_above}}%</td>
      <td>{{s.dip_to_buy}}</td>
      <td>{% if s.at_support %}<span class="tag buy">at support ⚠ watch Fri close</span>{% elif s.pct_above<=8 %}<span class="tag">near</span>{% else %}<span class="tag">far</span>{% endif %}</td>
    </tr>
    {% endfor %}
    </tbody></table></div>
  {% else %}
  <p class="sub">Nothing near support in an uptrend right now.</p>
  {% endif %}
  {% endif %}

  <div class="foot">Same strategy as the Swedish S/R book, applied to Nifty 50 (NSE, ₹).
    Backtested 2010–2026: strong drawdown control (−22% vs index −38%) and low correlation with the
    Swedish book — but survivorship-flattered like all backtests; plan on ~10%/yr. Paper book —
    places no orders; fees modelled at 0.12%/side delivery.
    <br>Data source: <strong>{{ 'Stooq (forced)' if provider=='stooq' else 'Yahoo (auto → Stooq on failure)' }}</strong>
    {% if provider=='stooq' %}· <a href="/provider/auto">switch back to auto</a>
    {% else %}· <a href="/provider/stooq">force Stooq</a> if prices look stuck (NSE coverage on Stooq is unverified){% endif %}
    · <span class="sub">this switch is shared with the Swedish dashboard</span></div>
</div>
</body></html>
"""


def _sparkline(hist, w=920, h=120, pad=8, color=None):
    """Minimal inline-SVG equity line (no external deps). `color` overrides the
    default up/down green/red (used to tint the S/R book's curve differently)."""
    vals = [p["value"] for p in hist]
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1
    n = len(vals)
    def x(i): return pad + i * (w - 2 * pad) / (n - 1)
    def y(v): return pad + (h - 2 * pad) * (1 - (v - lo) / rng)
    pts = " ".join(f"{x(i):.1f},{y(v):.1f}" for i, v in enumerate(vals))
    area = f"{pad},{h-pad} " + pts + f" {w-pad},{h-pad}"
    up = vals[-1] >= vals[0]
    col = color or ("#22c55e" if up else "#ef4444")
    return (
        f'<svg viewBox="0 0 {w} {h}" preserveAspectRatio="none" role="img" '
        f'aria-label="equity curve">'
        f'<polygon points="{area}" fill="{col}" opacity="0.10"/>'
        f'<polyline points="{pts}" fill="none" stroke="{col}" stroke-width="2" '
        f'stroke-linejoin="round"/></svg>'
    )


@app.route("/")
def index():
    d = build_snapshot(force=request.args.get("refresh") == "1")
    chart = _sparkline(d["equity_history"]) if len(d["equity_history"]) > 1 else ""
    universe = sorted(((t, strategy.NAMES.get(t, t)) for t in config.TICKERS),
                      key=lambda x: x[1])
    return render_template_string(PAGE, d=d, chart=chart, provider=_PROVIDER["value"],
                                  edit=request.args.get("edit") == "1", universe=universe)


def _nifty_snapshot(force=False):
    """The Nifty 50 S/R paper book, on its own lazily-fetched OHLC cache."""
    if force or _NIFTY_CACHE["ohlc"] is None or (time.time() - _NIFTY_CACHE["ts"]) > _CACHE_TTL:
        try:
            provider = _PROVIDER["value"]
            ohlc = strategy.fetch_ohlc(config.NIFTY_TICKERS, years=config.SR_HISTORY_YEARS,
                                       provider=provider)
            if (ohlc is None or ohlc["close"].empty) and provider != "auto":
                # same reasoning as get_prices(): a forced non-Yahoo provider
                # that produced nothing shouldn't leave this book blank.
                _PROVIDER["value"] = "auto"
                ohlc = strategy.fetch_ohlc(config.NIFTY_TICKERS, years=config.SR_HISTORY_YEARS,
                                           provider="auto")
            if ohlc is not None and not ohlc["close"].empty:
                _NIFTY_CACHE["ohlc"] = ohlc
                _NIFTY_CACHE["ts"] = time.time()
        except Exception:
            pass
    if not _NIFTY_CACHE["ohlc"]:
        return None
    try:
        return sr_book.live_book(_NIFTY_CACHE["ohlc"], engine.load_state("nifty"),
                                 capital=config.NIFTY_CAPITAL,
                                 commission_pct=config.NIFTY_COMMISSION_PCT,
                                 commission_min=config.NIFTY_COMMISSION_MIN)
    except Exception:
        return None


BACKTEST_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backtest_trades_sip.csv")


def _backtest_summary():
    """Read the committed SIP trade log and derive summary + yearly profit.
    Static snapshot (a backtest doesn't change day to day) so the page is fast."""
    df = pd.read_csv(BACKTEST_CSV)
    df["date"] = pd.to_datetime(df["date"])
    base = 100_000
    n_sip = int((df["action"] == "SIP").sum())
    deposited = base + n_sip * 25_000
    final = float(df["portfolio_value"].iloc[-1])
    # running contributions -> yearly investment profit (value minus paid-in)
    df["paid"] = base + (df["action"] == "SIP").cumsum() * 25_000
    df["ahead"] = df["portfolio_value"] - df["paid"]
    ye = df.set_index("date").resample("YE").last()
    yearly, prev = [], 0.0
    for d, row in ye.iterrows():
        yearly.append({"year": d.year, "value": round(row["portfolio_value"]),
                       "paid": round(row["paid"]), "profit": round(row["ahead"] - prev)})
        prev = row["ahead"]
    trades = df[df["action"].isin(["BUY", "SELL"])].copy()
    trade_rows = [{"date": r["date"].date().isoformat(), "action": r["action"], "name": r["name"],
                   "shares": int(r["shares"]) if pd.notna(r["shares"]) else "",
                   "price": r["price"], "value": r["value"], "reason": r["reason"]}
                  for _, r in trades.iterrows()]
    return {
        "start": df["date"].iloc[0].date().isoformat(), "end": df["date"].iloc[-1].date().isoformat(),
        "deposited": deposited, "final": round(final), "profit": round(final - deposited),
        "n_buys": int((df["action"] == "BUY").sum()), "n_sells": int((df["action"] == "SELL").sum()),
        "n_sip": n_sip, "yearly": yearly, "trades": trade_rows,
    }


@app.route("/backtest")
def backtest_page():
    try:
        b = _backtest_summary()
    except Exception as e:
        return f"Backtest data unavailable: {e}", 500
    return render_template_string(BACKTEST_PAGE, b=b)


# ---- OMXS30 option paper bot (read-only view; the bot runs as a separate worker) ----

OPTIONS_PAGE = BACKTEST_PAGE.split("<body>")[0].replace(
    "<title>Backtest — S/R + SIP</title>", "<title>OMXS30 options — paper bot</title>") + r"""<body><div class="wrap">
  <header>
    <h1>OMXS30 options — paper bot</h1>
    <span class="sub">One iron condor per monthly contract · sell ~{{c.sell_premium}} / buy ~{{c.wing_premium}} · roll the profit leg at {{c.ratio}}× imbalance</span>
    <a class="back" href="/">← Dashboard</a>
  </header>

  <div class="warn">📝 <strong>Paper trading only — no real orders.</strong> Prices are Avanza's public quotes,
    delayed ~15 minutes; fills are simulated at bid (sells) / ask (buys).
    {% if o.stale %}<br>⚠ <strong>The bot has not checked in since {{o.heartbeat or 'never'}}</strong> — is the
    Render worker running, and does it share this dashboard's DATABASE_URL?{% endif %}</div>

  <div class="cards">
    <div class="card"><div class="label">Status</div><div class="val" style="font-size:17px">{{o.status}}</div>
      <div class="sub">next entry: {{o.next_entry or '—'}}</div></div>
    <div class="card"><div class="label">Open P&amp;L <span class="sub">if closed now</span></div>
      {% if o.open_liq is not none %}<div class="val {{ 'pos' if o.open_liq>=0 else 'neg' }}">{{ "{:+,.0f}".format(o.open_liq) }}</div>
      {% else %}<div class="val">—</div>{% endif %}<div class="sub">{{o.positions|length}} open position(s)</div></div>
    <div class="card"><div class="label">Max loss at expiry</div>
      <div class="val">{{ "{:,.0f}".format(o.max_loss) if o.positions else '—' }}</div><div class="sub">≈ margin to budget, SEK</div></div>
    <div class="card"><div class="label">Realized total</div>
      <div class="val {{ 'pos' if o.realized>=0 else 'neg' }}">{{ "{:+,.0f}".format(o.realized) }}</div>
      <div class="sub">{{o.n_closed}} closed trade(s)</div></div>
  </div>

  {% for p in o.positions %}
  <h2>Open · {{p.expiry}} contract <span class="sub">opened {{p.opened}} at OMXS30 {{ "{:,.1f}".format(p.S_open) }} · {{p.rolls}} roll(s) ·
    cash {{ "{:+,.0f}".format(p.cash) }} SEK{% if p.liq is not none %} · if closed now {{ "{:+,.0f}".format(p.liq) }}{% endif %} · max loss {{ "{:,.0f}".format(p.max_loss) }}</span></h2>
  <div class="tablescroll"><table>
    <thead><tr><th>Leg</th><th>Type</th><th>Strike</th><th>Position</th><th>Entry price</th><th>Last bid / ask</th></tr></thead><tbody>
    {% for leg in p.legs %}
    <tr><td>{{leg.label}}</td><td>{{leg.kind}}</td><td>{{ "{:,.0f}".format(leg.K) }}</td><td>{{leg.pos}}</td>
      <td>{{leg.entry}}</td><td>{{leg.quote}}</td></tr>
    {% endfor %}
    </tbody></table></div>
  <div class="sub" style="margin-top:6px">last check {{p.last.time if p.last else '—'}} · OMXS30 {{ "{:,.1f}".format(p.last.S) if p.last and p.last.S else '—' }} ·
    sold-leg premium ratio {{ "{:.2f}×".format(p.last.ratio) if p.last and p.last.ratio else '—' }} (rolls above {{c.ratio}}×)</div>
  {% endfor %}

  <h2>Finished trades <span class="sub">one per monthly contract</span></h2>
  <div class="tablescroll"><table>
    <thead><tr><th>Contract</th><th>Opened</th><th>Closed</th><th>Rolls</th><th>How</th><th>P&amp;L SEK</th></tr></thead><tbody>
    {% for y in o.cycles %}
    <tr><td>{{y.expiry}}</td><td>{{y.opened or '—'}}</td><td>{{y.closed or '—'}}</td><td>{{y.rolls}}</td><td style="text-align:left">{{y.how}}</td>
      <td class="{{ 'pos' if y.pnl>=0 else 'neg' }}">{{ "{:+,.0f}".format(y.pnl) }}</td></tr>
    {% else %}<tr><td colspan="6" class="sub">none yet</td></tr>{% endfor %}
    </tbody></table></div>

  <h2>Trades <span class="sub">newest first · 1 contract = 100 SEK per point</span></h2>
  <div class="scrollbox"><table>
    <thead><tr><th>Time</th><th>Contract</th><th>Action</th><th>Leg</th><th>Strike</th><th>Price</th><th>Cash SEK</th><th>Note</th></tr></thead><tbody>
    {% for t in o.trades %}
    <tr><td>{{t.time}}</td><td>{{t.expiry}}</td><td><span class="pill {{ 'sell' if t.action=='sell' else 'buy' }}">{{t.action}}</span></td>
      <td>{{t.kind}}</td><td>{{ "{:,.0f}".format(t.strike) }}</td><td>{{t.price}}</td>
      <td class="{{ 'pos' if t.cash>=0 else 'neg' }}">{{ "{:+,.0f}".format(t.cash) }}</td><td style="text-align:left">{{t.note}}</td></tr>
    {% else %}<tr><td colspan="8" class="sub">no trades yet</td></tr>{% endfor %}
    </tbody></table></div>

  <h2>Bot log <span class="sub">latest 40</span></h2>
  <div class="scrollbox" style="max-height:300px"><pre style="margin:0;padding:10px 14px;font-size:12px;white-space:pre-wrap">{{ o.log|join('\n') }}</pre></div>

  <div class="foot">Rules: one trade per monthly OMXS30 contract, opened one month before its expiry (from {{c.open_time}};
    next trading day if that is a holiday; up to {{c.late_days}} days late if the bot was down, otherwise skipped).
    Every {{c.poll_seconds}} s: if one sold leg's mid is more than {{c.ratio}}× the other's, buy back the cheaper leg and sell
    a new one of the same type priced closest to the expensive leg (never past the other sold strike). If a roll would put
    both sold legs on the same strike, close everything — that contract's trade is over (no re-entry).
    Wings stay fixed. No rolling on expiry day; settlement against OMXS30EXP.
    Fee per contract: {{c.fee_per_contract}} SEK × {{c.contracts}} contract(s).</div>
</div>
</body></html>
"""


def _options_view():
    import datetime as _dt
    import omx_option_bot as ob
    st = ob.migrate(engine.load_state(ob.BOOK))
    labels = {"sp": "Sold put", "sc": "Sold call", "lp": "Bought put (wing)", "lc": "Bought call (wing)"}
    n = ob.CFG["contracts"]
    positions, open_liq, worst = [], 0.0, 0.0
    for e in sorted(st["positions"]):
        p = st["positions"][e]; last = p.get("last_check") or {}
        legs = []
        for name in ("lp", "sp", "sc", "lc"):
            leg = p["legs"][name]; q = last.get(name) if name in ("sp", "sc") else None
            legs.append({"label": labels[name], "kind": leg["kind"], "K": leg["K"], "entry": leg["entry"],
                         "pos": f"-{n}" if name in ("sp", "sc") else f"+{n}",
                         "quote": f"{q.get('bid')} / {q.get('ask')}" if q else "—"})
        liq = last.get("liq_pnl")
        open_liq = None if (open_liq is None or liq is None) else open_liq + liq
        ml = -ob.max_loss(p); worst += ml
        positions.append({"expiry": e, "opened": p["opened"], "S_open": p["S_open"], "rolls": p["rolls"], "cash": p["cash"],
                          "legs": legs, "last": last or None, "liq": liq, "max_loss": ml})
    hb = st.get("heartbeat")
    stale = True
    if hb:
        age = _dt.datetime.now(ob.TZ).replace(tzinfo=None) - _dt.datetime.fromisoformat(hb)
        stale = age > _dt.timedelta(minutes=15)
    # next entry date: first monthly 3rd-Friday-style expiry not yet traded, one month ahead
    today = _dt.datetime.now(ob.TZ).date()
    nxt = None
    for k in range(0, 4):
        y, m = (today.year + (today.month - 1 + k) // 12, (today.month - 1 + k) % 12 + 1)
        fri = [_dt.date(y, m, d) for d in range(15, 22) if _dt.date(y, m, d).weekday() == 4][0]
        if fri.isoformat() not in st["done"] and ob.entry_date(fri) >= today - _dt.timedelta(days=ob.CFG["late_days"]) and fri > today:
            nxt = f"{ob.entry_date(fri)} (contract {fri})"
            break
    status = f"Open · {', '.join(sorted(st['positions']))}" if st["positions"] else "Flat · waiting for next entry date"
    closed = [c for c in st.get("cycles", [])]
    return {"positions": positions, "status": status, "next_entry": nxt, "realized": st.get("realized", 0.0),
            "open_liq": open_liq if positions else None, "max_loss": worst,
            "n_closed": sum(1 for c in closed if c.get("opened")),
            "cycles": list(reversed(closed)), "trades": list(reversed(st.get("trades", [])))[:300],
            "log": list(reversed(st.get("log", [])))[:40], "heartbeat": hb, "stale": stale}, st.get("cfg") or dict(ob.CFG)


@app.route("/options")
def options_page():
    o, c = _options_view()
    return render_template_string(OPTIONS_PAGE, o=o, c=c)

# ---- Weekly dip-reversal paper book (deterministic replay over the cached OHLC) ----

DIP_PAGE = BACKTEST_PAGE.split("<body>")[0].replace(
    "<title>Backtest — S/R + SIP</title>", "<title>Dip reversal — paper book</title>") + r"""<body><div class="wrap">
  <header>
    <h1>Dip reversal — paper book</h1>
    <span class="sub">29 OMXS30 stocks · buy after a ≥{{p.threshold_pct}}% weekly fall · {{p.max_pos}} × {{ "{:,.0f}".format(p.per) }} SEK · data to {{d.as_of}}</span>
    <a class="back" href="/">← Dashboard</a>
  </header>
  <div class="warn">📝 <strong>Paper trading only.</strong> Started {{d.start}}. Prices are dividend-adjusted daily
    closes/opens; the latest bar can be today's live price, so check orders again after the 17:30 close.
    {% if not ok %}<br>⚠ Price data unavailable right now — try ↻ on the dashboard.{% endif %}</div>

  <h2>Orders for the next open · {{d.next_open}}</h2>
  <div class="tablescroll"><table>
    <thead><tr><th>Action</th><th>Stock</th><th>Why</th><th>Last price</th><th>≈ shares</th></tr></thead><tbody>
    {% for o in d.sell_orders %}<tr><td><span class="pill sell">SELL</span></td><td>{{o.name}}</td><td style="text-align:left">{{o.reason}}</td><td></td><td>all</td></tr>{% endfor %}
    {% for o in d.buy_orders %}<tr><td><span class="pill buy">BUY</span></td><td>{{o.name}}</td><td style="text-align:left">weekly fall {{o.drop_pct}}%</td><td>{{o.last}}</td><td>{{o.approx_shares}}</td></tr>{% endfor %}
    {% if not d.sell_orders and not d.buy_orders %}<tr><td colspan="5" class="sub">No orders — nothing to do at the next open.</td></tr>{% endif %}
    </tbody></table></div>
  <div class="sub" style="margin-top:6px">Last weekly check {{d.last_signal.date or '—'}}:
    {% if d.last_signal.drops %}{% for t, v in d.last_signal.drops.items() %}{{names.get(t, t)}} {{ "{:+.1f}".format(v * 100) }}%{% if not loop.last %}, {% endif %}{% endfor %}{% else %}no stock fell ≥{{p.threshold_pct}}%{% endif %}</div>

  <h2>Watchlist — {{w.mode}}{% if w.live %} (market open — live prices){% endif %} <span class="sub">decided at the {{w.decision_day}} close, bought at the {{w.buy_day}} open · base = {{w.base_date}} close · prices to {{w.as_of}}</span></h2>
  <div class="scrollbox" style="max-height:420px"><table>
    <thead><tr><th>Stock</th><th>Last week close</th><th>Latest</th><th>Week so far</th><th>Trigger (−{{p.threshold_pct}}%)</th><th>Needs to fall</th><th>Status</th></tr></thead><tbody>
    {% for r in w.rows %}<tr{% if r.status %} style="font-weight:600"{% endif %}><td>{{r.name}}</td><td>{{r.base}}</td><td>{{r.last}}</td>
      <td class="{{ 'pos' if r.wtd_pct>=0 else 'neg' }}">{{ "{:+.1f}".format(r.wtd_pct) }}%</td><td>{{r.trigger}}</td>
      <td>{{ "—" if r.to_trigger_pct >= 0 else "{:.1f}%".format(-r.to_trigger_pct) }}</td><td style="text-align:left">{{r.status}}</td></tr>
    {% endfor %}
    </tbody></table></div>
  <div class="sub" style="margin-top:6px">A stock becomes a buy if its close on {{w.decision_day}} is at or below its trigger price
    (≥{{p.threshold_pct}}% below last week's close). "Needs to fall" = further drop from the latest price to reach the trigger.</div>

  <div class="cards">
    <div class="card"><div class="label">Open positions</div><div class="val">{{d.open|length}} / {{p.max_pos}}</div>
      <div class="sub">{{ "{:,.0f}".format(d.capital_in_use) }} SEK invested</div></div>
    <div class="card"><div class="label">Open P&amp;L</div>
      <div class="val {{ 'pos' if d.unrealized>=0 else 'neg' }}">{{ "{:+,.0f}".format(d.unrealized) }}</div></div>
    <div class="card"><div class="label">Realized since start</div>
      <div class="val {{ 'pos' if d.realized>=0 else 'neg' }}">{{ "{:+,.0f}".format(d.realized) }}</div><div class="sub">{{d.trades|length}} closed trade(s)</div></div>
    <div class="card"><div class="label">{{ytd_year}} replay (reference)</div>
      <div class="val {{ 'pos' if ytd.realized>=0 else 'neg' }}">{{ "{:+,.0f}".format(ytd.realized + ytd.unrealized) }}</div><div class="sub">{{ytd.trades|length}} trades since 1 Jan</div></div>
  </div>

  <h2>Open positions</h2>
  <div class="tablescroll"><table>
    <thead><tr><th>Stock</th><th>Bought</th><th>Buy price</th><th>Last</th><th>Return</th><th>P&amp;L</th><th>10-day avg (target)</th><th>Stop</th><th>Days</th><th>Next open</th></tr></thead><tbody>
    {% for o in d.open %}<tr><td>{{o.name}}</td><td>{{o.bought}}</td><td>{{o.buy_px}}</td><td>{{o.last}}</td>
      <td class="{{ 'pos' if o.ret_pct>=0 else 'neg' }}">{{ "{:+.1f}".format(o.ret_pct) }}%</td><td class="{{ 'pos' if o.pnl>=0 else 'neg' }}">{{ "{:+,.0f}".format(o.pnl) }}</td>
      <td>{{o.sma10}}</td><td>{{o.stop_px}}</td><td>{{o.days}} / {{p.max_hold}}</td><td>{{ 'SELL' if o.sell_next_open else 'hold' }}</td></tr>
    {% else %}<tr><td colspan="10" class="sub">No open positions.</td></tr>{% endfor %}
    </tbody></table></div>

  <h2>Closed trades <span class="sub">since {{d.start}}</span></h2>
  <div class="scrollbox"><table>
    <thead><tr><th>Stock</th><th>Bought</th><th>Sold</th><th>Days</th><th>Buy</th><th>Sell</th><th>Return</th><th>P&amp;L</th><th>Exit</th></tr></thead><tbody>
    {% for t in d.trades|reverse %}<tr><td>{{t.name}}</td><td>{{t.bought}}</td><td>{{t.sold}}</td><td>{{t.days}}</td><td>{{t.buy_px}}</td><td>{{t.sell_px}}</td>
      <td class="{{ 'pos' if t.ret_pct>=0 else 'neg' }}">{{ "{:+.1f}".format(t.ret_pct) }}%</td><td class="{{ 'pos' if t.pnl>=0 else 'neg' }}">{{ "{:+,.0f}".format(t.pnl) }}</td><td style="text-align:left">{{t.reason}}</td></tr>
    {% else %}<tr><td colspan="9" class="sub">No closed trades yet.</td></tr>{% endfor %}
    </tbody></table></div>

  <h2>{{ytd_year}} replay by month <span class="sub">same rules from 1 Jan, for reference</span></h2>
  <div class="tablescroll"><table>
    <thead><tr><th>Month</th><th>Trades</th><th>Won</th><th>P&amp;L SEK</th></tr></thead><tbody>
    {% for m in ytd_months %}<tr><td>{{m.month}}</td><td>{{m.trades}}</td><td>{{m.won}}</td><td class="{{ 'pos' if m.pnl>=0 else 'neg' }}">{{ "{:+,.0f}".format(m.pnl) }}</td></tr>
    {% else %}<tr><td colspan="4" class="sub">—</td></tr>{% endfor %}
    </tbody></table></div>

  <div class="foot">Rules: on the week's last trading day, buy (next open) any OMXS30 stock whose close is ≥{{p.threshold_pct}}% below
    the previous week's close, {{ "{:,.0f}".format(p.per) }} SEK each, at most {{p.max_pos}} at a time (biggest drops first).
    Sell at the next open after a close above the 10-day average, a close {{p.stop_pct}}% below the buy price, or {{p.max_hold}} trading days.
    Costs: {{p.fee_pct}}% brokerage (min {{p.fee_min}} kr) + 0.05% half-spread per order. Backtest 2009-2026: about +9,900 SEK/yr on 100,000,
    worst drop about −16,500 (today's OMXS30 members only, so somewhat optimistic).</div>
</div>
</body></html>
"""


def _dip_view():
    import datetime as _dt
    import dip_book
    ohlc = _CACHE.get("ohlc")
    empty = {"start": dip_book.START, "as_of": "—", "next_open": "—", "trades": [], "open": [], "sell_orders": [], "buy_orders": [],
             "last_signal": {"date": None, "drops": {}}, "realized": 0.0, "unrealized": 0.0, "capital_in_use": 0}
    params = {"threshold_pct": round(dip_book.DIP_THRESHOLD * 100, 1), "stop_pct": round(dip_book.STOP_LOSS * 100, 1),
              "max_pos": dip_book.MAX_POSITIONS, "per": dip_book.POSITION_SEK, "max_hold": dip_book.MAX_HOLD_DAYS,
              "fee_pct": round(dip_book.FEE_PCT * 100, 3), "fee_min": dip_book.FEE_MIN}
    year = _dt.date.today().year
    if not ohlc:
        w = {"mode": "—", "decision_day": "—", "buy_day": "—", "base_date": "—", "as_of": "—", "rows": []}
        return dict(d=empty, ytd=empty, ytd_months=[], ytd_year=year, p=params, ok=False, names=strategy.NAMES, w=w)
    close, opn = ohlc["close"], ohlc["open"]
    d = dip_book.simulate(close, opn, start=dip_book.START, names=strategy.NAMES)
    ytd = dip_book.simulate(close, opn, start=f"{year}-01-01", names=strategy.NAMES)
    w = dip_book.watchlist(close, held={o["ticker"] for o in d["open"]}, names=strategy.NAMES)
    return dict(d=d, ytd=ytd, ytd_months=dip_book.monthly(ytd["trades"]), ytd_year=year, p=params, ok=True, names=strategy.NAMES, w=w)


@app.route("/dip")
def dip_page():
    get_prices(force=request.args.get("refresh") == "1")
    return render_template_string(DIP_PAGE, **_dip_view())

# ---- Intraday gap-down fade paper book (replay over the cached daily OHLC) ----

INTRADAY_PAGE = BACKTEST_PAGE.split("<body>")[0].replace(
    "<title>Backtest — S/R + SIP</title>", "<title>Intraday gap-down fade — paper book</title>") + r"""<body><div class="wrap">
  <header>
    <h1>Intraday — gap-down fade</h1>
    <span class="sub">29 OMXS30 stocks · buy at the open if ≥{{p.threshold_pct}}% below yesterday's close · sell at the close · filter: {{p.filter_label}} · data to {{s.date}}</span>
    <a class="back" href="/">← Dashboard</a>
  </header>
  <div class="warn">📝 <strong>Paper trading only.</strong> Yahoo prices (delayed ~15 min). Before buying, <strong>skip any stock that gapped on its own news</strong>
    (report that morning, profit warning, downgrade) — since 2015 those gaps have not bounced. Buy in the opening auction, sell in the closing auction.
    {% if not ok %}<br>⚠ Price data unavailable right now — try ↻ on the dashboard.{% endif %}</div>

  <h2>{% if s.market_open %}Today {{s.date}} — market open{% else %}Latest session {{s.date}}{% endif %}</h2>
  <div class="cards">
    <div class="card"><div class="label">Stocks gapped ≥{{p.threshold_pct}}%</div><div class="val">{{s.ctx.n_gapped}}</div></div>
    <div class="card"><div class="label">Market at the open</div><div class="val {{ 'neg' if s.ctx.median_gap < 0 else 'pos' }}">{{ "{:+.2f}".format(s.ctx.median_gap * 100) }}%</div><div class="sub">median opening gap</div></div>
    <div class="card"><div class="label">Filter</div><div class="val" style="font-size:16px">{{ 'PASS' if (d.live.passes if d.live else s_pass) else 'no trade' }}</div><div class="sub">{{p.filter_label}}</div></div>
    <div class="card"><div class="label">{% if d.live %}Today's open P&amp;L{% else %}Paper realized{% endif %}</div>
      {% set v = d.live.pnl if d.live else d.realized %}<div class="val {{ 'pos' if v>=0 else 'neg' }}">{{ "{:+,.0f}".format(v) }}</div>
      <div class="sub">{% if d.live %}sell at the 17:30 close{% else %}{{d.trades|length}} trades since {{d.start}}{% endif %}</div></div>
  </div>

  {% if d.live %}
  <h2>Today's paper positions <span class="sub">bought at the open, live at the latest price</span></h2>
  <div class="tablescroll"><table>
    <thead><tr><th>Stock</th><th>Gap</th><th>Bought</th><th>≈ shares</th><th>Latest</th><th>Return</th><th>P&amp;L</th></tr></thead><tbody>
    {% for x in d.live.positions %}<tr><td>{{x.name}}</td><td class="neg">{{ "{:+.2f}".format(x.gap_pct) }}%</td><td>{{x.buy_px}}</td><td>{{x.shares}}</td><td>{{x.last_px}}</td>
      <td class="{{ 'pos' if x.ret_pct>=0 else 'neg' }}">{{ "{:+.2f}".format(x.ret_pct) }}%</td><td class="{{ 'pos' if x.pnl>=0 else 'neg' }}">{{ "{:+,.0f}".format(x.pnl) }}</td></tr>
    {% else %}<tr><td colspan="7" class="sub">No positions today{% if not d.live.passes %} — filter blocked trading{% endif %}.</td></tr>{% endfor %}
    </tbody></table></div>
  {% if d.live.skipped %}<div class="sub" style="margin-top:6px">Also gapped (over the {{p.max_trades}}-trade limit): {{ d.live.skipped|join(', ') }}</div>{% endif %}
  {% endif %}

  <h2>Opening-gap scanner <span class="sub">all 29 stocks, weakest first</span></h2>
  <div class="scrollbox" style="max-height:380px"><table>
    <thead><tr><th>Stock</th><th>Yesterday close</th><th>Open</th><th>Gap</th><th>Latest</th><th>Since open</th><th>Signal</th></tr></thead><tbody>
    {% for r in s.rows %}<tr{% if r.signal %} style="font-weight:650"{% endif %}><td>{{r.name}}</td><td>{{r.prev_close}}</td><td>{{r.open}}</td>
      <td class="{{ 'pos' if r.gap_pct>=0 else 'neg' }}">{{ "{:+.2f}".format(r.gap_pct) }}%</td><td>{{r.last}}</td>
      <td class="{{ 'pos' if r.since_open_pct>=0 else 'neg' }}">{{ "{:+.2f}".format(r.since_open_pct) }}%</td><td>{{ 'BUY (check news)' if r.signal else '' }}</td></tr>{% endfor %}
    </tbody></table></div>

  <h2>Paper trades <span class="sub">since {{d.start}} · {{d.won}} of {{d.trades|length}} won</span></h2>
  <div class="scrollbox" style="max-height:340px"><table>
    <thead><tr><th>Date</th><th>Stock</th><th>Gap</th><th>Buy</th><th>Sell</th><th>Return</th><th>P&amp;L</th></tr></thead><tbody>
    {% for t in d.trades|reverse %}<tr><td>{{t.date}}</td><td>{{t.name}}</td><td>{{ "{:+.2f}".format(t.gap_pct) }}%</td><td>{{t.buy_px}}</td><td>{{t.last_px}}</td>
      <td class="{{ 'pos' if t.ret_pct>=0 else 'neg' }}">{{ "{:+.2f}".format(t.ret_pct) }}%</td><td class="{{ 'pos' if t.pnl>=0 else 'neg' }}">{{ "{:+,.0f}".format(t.pnl) }}</td></tr>
    {% else %}<tr><td colspan="7" class="sub">No paper trades yet.</td></tr>{% endfor %}
    </tbody></table></div>

  <h2>{{year}} replay — filter comparison <span class="sub">same rules from 1 Jan, for reference</span></h2>
  <div class="tablescroll"><table>
    <thead><tr><th>Filter</th><th>Days traded</th><th>Trades</th><th>Won</th><th>P&amp;L SEK</th></tr></thead><tbody>
    {% for f in cmp %}<tr{% if f.active %} style="font-weight:650"{% endif %}><td>{{f.label}}{% if f.active %} (active){% endif %}</td><td>{{f.days}}</td><td>{{f.trades}}</td><td>{{f.won}}</td>
      <td class="{{ 'pos' if f.pnl>=0 else 'neg' }}">{{ "{:+,.0f}".format(f.pnl) }}</td></tr>{% endfor %}
    </tbody></table></div>

  <h2>{{year}} replay by month <span class="sub">active filter</span></h2>
  <div class="tablescroll"><table>
    <thead><tr><th>Month</th><th>Days</th><th>Trades</th><th>Won</th><th>P&amp;L SEK</th></tr></thead><tbody>
    {% for m in months %}<tr><td>{{m.month}}</td><td>{{m.days}}</td><td>{{m.trades}}</td><td>{{m.won}}</td><td class="{{ 'pos' if m.pnl>=0 else 'neg' }}">{{ "{:+,.0f}".format(m.pnl) }}</td></tr>
    {% else %}<tr><td colspan="5" class="sub">—</td></tr>{% endfor %}
    </tbody></table></div>

  <div class="foot">Routine: ~08:45–09:00 list stocks opening ≥{{p.threshold_pct}}% below yesterday's close → drop those with their own news →
    buy the rest at the open ({{ "{:,.0f}".format(p.per) }} SEK each, max {{p.max_trades}}, biggest gaps first) → sell all in the closing auction.
    Costs {{p.fee_pct}}% (min {{p.fee_min}} kr) + 0.05% half-spread per order. Backtest 2009-2026 (5 × 20,000): +79,700 SEK at 0.09% /
    +137,600 at 1 kr per order; edge strongest on market-wide gap-down days since 2015. Settings: INTRADAY_FILTER (none / min2 / mkt_down),
    INTRADAY_GAP, INTRADAY_MAX_TRADES, INTRADAY_POSITION_SEK, INTRADAY_START.</div>
</div>
</body></html>
"""


def _intraday_view():
    import datetime as _dt
    import intraday_book as ib
    ohlc = _CACHE.get("ohlc")
    p = {"threshold_pct": round(ib.GAP_THRESHOLD * 100, 1), "max_trades": ib.MAX_TRADES, "per": ib.POSITION_SEK,
         "fee_pct": round(ib.FEE_PCT * 100, 3), "fee_min": ib.FEE_MIN, "filter_label": ib.FILTER_LABELS.get(ib.FILTER, ib.FILTER)}
    year = _dt.date.today().year
    if not ohlc:
        empty_s = {"date": "—", "market_open": False, "rows": [], "ctx": {"n_gapped": 0, "median_gap": 0.0}}
        empty_d = {"start": ib.START, "trades": [], "live": None, "realized": 0.0, "won": 0}
        return dict(s=empty_s, d=empty_d, cmp=[], months=[], year=year, p=p, ok=False, s_pass=False)
    close, opn = ohlc["close"], ohlc["open"]
    s = ib.scanner(close, opn, names=strategy.NAMES)
    d = ib.simulate(close, opn, start=ib.START, names=strategy.NAMES)
    cmp = []
    for f in ("none", "min2", "mkt_down"):
        r = ib.simulate(close, opn, start=f"{year}-01-01", names=strategy.NAMES, filt=f)
        cmp.append({"label": ib.FILTER_LABELS[f], "active": f == ib.FILTER, "days": r["days_traded"], "trades": len(r["trades"]),
                    "won": r["won"], "pnl": r["realized"]})
        if f == ib.FILTER:
            months = ib.monthly(r["trades"])
    return dict(s=s, d=d, cmp=cmp, months=months, year=year, p=p, ok=True, s_pass=ib.passes(s["ctx"], ib.FILTER))


@app.route("/intraday")
def intraday_page():
    get_prices(force=request.args.get("refresh") == "1")
    return render_template_string(INTRADAY_PAGE, **_intraday_view())

# ---- Monthly top-6 momentum paper book ----

MOM6_PAGE = BACKTEST_PAGE.split("<body>")[0].replace(
    "<title>Backtest — S/R + SIP</title>", "<title>Top-6 momentum — paper book</title>") + r"""<body><div class="wrap">
  <header>
    <h1>Top-6 momentum — monthly</h1>
    <span class="sub">29 OMXS30 stocks · 12-1 month return, above 200-day avg · rebalance at month-end close, trade next open · data to {{d.as_of}}</span>
    <a class="back" href="/">← Dashboard</a>
  </header>
  <div class="warn">📝 <strong>Paper trading only.</strong> Started {{d.start}} with {{ "{:,.0f}".format(d.capital) }} SEK. Stocks that drop out of the top 6 are sold
    and new entrants bought with the cash; stocks that stay are kept. Backtest 2010–2026: ~17%/yr, worst drop −38% — no better than holding all 29 equally.
    {% if not ok %}<br>⚠ Price data unavailable right now — try ↻ on the dashboard.{% endif %}</div>

  <div class="cards">
    <div class="card"><div class="label">Portfolio value</div><div class="val">{{ "{:,.0f}".format(d.total) }}</div><div class="sub">cash {{ "{:,.0f}".format(d.cash) }}</div></div>
    <div class="card"><div class="label">Return since start</div><div class="val {{ 'pos' if d.ret_pct>=0 else 'neg' }}">{{ "{:+.2f}".format(d.ret_pct) }}%</div></div>
    <div class="card"><div class="label">Holdings</div><div class="val">{{d.positions|length}} / {{d.top_n}}</div></div>
    <div class="card"><div class="label">Next rebalance</div><div class="val" style="font-size:16px">{{d.next_rebalance}}</div><div class="sub">month-end close</div></div>
  </div>

  {% if d.target_next %}
  <h2>Orders for the next open · {{d.orders_for}}</h2>
  <div class="tablescroll"><table>
    <thead><tr><th>Action</th><th>Stock</th><th>Why</th></tr></thead><tbody>
    {% for o in d.orders %}<tr><td><span class="pill {{ 'sell' if o.action=='SELL' else 'buy' }}">{{o.action}}</span></td><td>{{o.name}}</td><td style="text-align:left">{{o.why}}</td></tr>
    {% else %}<tr><td colspan="3" class="sub">No changes — all holdings are still in the top 6.</td></tr>{% endfor %}
    </tbody></table></div>
  <div class="sub" style="margin-top:6px">New top 6: {{ d.target_next|join(', ') }}</div>
  {% endif %}

  <h2>Holdings</h2>
  <div class="tablescroll"><table>
    <thead><tr><th>Stock</th><th>Bought</th><th>Buy price</th><th>Shares</th><th>Last</th><th>Value</th><th>Return</th><th>P&amp;L</th></tr></thead><tbody>
    {% for p in d.positions %}<tr><td>{{p.name}}</td><td>{{p.bought}}</td><td>{{p.buy_px}}</td><td>{{p.shares}}</td><td>{{p.last}}</td><td>{{ "{:,.0f}".format(p.value) }}</td>
      <td class="{{ 'pos' if p.ret_pct>=0 else 'neg' }}">{{ "{:+.1f}".format(p.ret_pct) }}%</td><td class="{{ 'pos' if p.pnl>=0 else 'neg' }}">{{ "{:+,.0f}".format(p.pnl) }}</td></tr>
    {% else %}<tr><td colspan="8" class="sub">No holdings yet — the first buys happen at the open after the first month-end.</td></tr>{% endfor %}
    </tbody></table></div>

  <h2>Current ranking {% if d.live %}<span class="sub">(market open — provisional)</span>{% endif %}</h2>
  <div class="scrollbox" style="max-height:360px"><table>
    <thead><tr><th>Rank</th><th>Stock</th><th>12-1 month return</th><th>Held</th></tr></thead><tbody>
    {% for r in d.ranking %}<tr{% if r.rank <= d.top_n %} style="font-weight:650"{% endif %}><td>{{r.rank}}</td><td>{{r.name}}</td>
      <td class="{{ 'pos' if r.mom_pct>=0 else 'neg' }}">{{ "{:+.1f}".format(r.mom_pct) }}%</td><td>{{ '✓' if r.held else '' }}</td></tr>
    {% else %}<tr><td colspan="4" class="sub">—</td></tr>{% endfor %}
    </tbody></table></div>
  <div class="sub" style="margin-top:6px">Only stocks above their 200-day average are ranked.</div>

  <h2>Trades</h2>
  <div class="scrollbox" style="max-height:300px"><table>
    <thead><tr><th>Date</th><th>Action</th><th>Stock</th><th>Price</th><th>Shares</th><th>Value</th><th>P&amp;L</th></tr></thead><tbody>
    {% for t in d.trades|reverse %}<tr><td>{{t.date}}</td><td><span class="pill {{ 'sell' if t.action=='SELL' else 'buy' }}">{{t.action}}</span></td><td>{{t.name}}</td>
      <td>{{t.price}}</td><td>{{t.shares}}</td><td>{{ "{:,.0f}".format(t.value) }}</td><td>{{ "{:+,.0f}".format(t.pnl) if t.pnl is not none else '' }}</td></tr>
    {% else %}<tr><td colspan="7" class="sub">No trades yet.</td></tr>{% endfor %}
    </tbody></table></div>
  <div class="foot">Costs per order: 0.09% (min 1 kr) + 0.05% half-spread. Settings: MOM6_START, MOM6_CAPITAL, MOM6_TOP_N.</div>
</div>
</body></html>
"""


def _mom6_view():
    import mom6_book
    ohlc = _CACHE.get("ohlc")
    if not ohlc:
        empty = {"start": mom6_book.START, "as_of": "—", "capital": mom6_book.CAPITAL, "cash": mom6_book.CAPITAL, "total": mom6_book.CAPITAL,
                 "ret_pct": 0.0, "positions": [], "trades": [], "orders": [], "orders_for": None, "target_next": None, "ranking": [],
                 "next_rebalance": "—", "live": False, "top_n": mom6_book.TOP_N}
        return dict(d=empty, ok=False)
    return dict(d=mom6_book.simulate(ohlc["close"], ohlc["open"], names=strategy.NAMES), ok=True)


@app.route("/mom6")
def mom6_page():
    get_prices(force=request.args.get("refresh") == "1")
    return render_template_string(MOM6_PAGE, **_mom6_view())


@app.route("/nifty")
def nifty_page():
    n = _nifty_snapshot(force=request.args.get("refresh") == "1")
    universe = sorted(((t, strategy.NAMES.get(t, t)) for t in config.NIFTY_TICKERS),
                      key=lambda x: x[1])
    return render_template_string(NIFTY_PAGE, n=n, provider=_PROVIDER["value"],
                                  edit=request.args.get("edit") == "1", universe=universe)


# ---- editing the Nifty book (book="nifty", Indian delivery fees) ----

@app.route("/nifty/position/add", methods=["POST"])
def nifty_position_add():
    try:
        tkr = request.form["ticker"]
        shares = int(request.form["shares"])
        price = float(request.form["price"])
    except (KeyError, ValueError):
        return redirect("/nifty?edit=1")
    since = request.form.get("since") or date.today().isoformat()
    if tkr and shares > 0 and price > 0:
        state = engine.load_state("nifty")
        engine.apply_fill(state, engine.Order("BUY", tkr, shares, price, "MANUAL"),
                          commission_pct=config.NIFTY_COMMISSION_PCT,
                          commission_min=config.NIFTY_COMMISSION_MIN)
        state["positions"][tkr]["since"] = since
        engine.save_state(state, "nifty")
    return redirect("/nifty?edit=1")


@app.route("/nifty/position/update", methods=["POST"])
def nifty_position_update():
    try:
        tkr = request.form["ticker"]
        shares = int(request.form["shares"])
        price = float(request.form["price"])
    except (KeyError, ValueError):
        return redirect("/nifty?edit=1")
    state = engine.load_state("nifty")
    pos = state["positions"].get(tkr)
    if pos and shares > 0 and price > 0:
        state["cash"] = float(state.get("cash", 0)) + pos["shares"] * pos["entry"] - shares * price
        pos["shares"] = shares
        pos["entry"] = price
        pos["peak"] = max(float(pos.get("peak", price)), price)
        if request.form.get("since"):
            pos["since"] = request.form["since"]
        pos.pop("sup_entry", None)
        engine.save_state(state, "nifty")
    return redirect("/nifty?edit=1")


@app.route("/nifty/position/sell", methods=["POST"])
def nifty_position_sell():
    tkr = request.form.get("ticker", "")
    try:
        price = float(request.form["price"])
    except (KeyError, ValueError):
        return redirect("/nifty?edit=1")
    state = engine.load_state("nifty")
    pos = state["positions"].get(tkr)
    if pos and price > 0:
        engine.apply_fill(state, engine.Order("SELL", tkr, pos["shares"], price, "MANUAL"),
                          commission_pct=config.NIFTY_COMMISSION_PCT,
                          commission_min=config.NIFTY_COMMISSION_MIN)
        engine.save_state(state, "nifty")
    return redirect("/nifty?edit=1")


@app.route("/nifty/cash", methods=["POST"])
def nifty_set_cash():
    try:
        state = engine.load_state("nifty")
        new_cash = float(request.form["cash"])
        old_cash = float(state.get("cash", config.NIFTY_CAPITAL))
        state["deposited"] = float(state.get("deposited", config.NIFTY_CAPITAL)) + (new_cash - old_cash)
        state["cash"] = new_cash
        engine.save_state(state, "nifty")
    except (KeyError, ValueError):
        pass
    return redirect("/nifty?edit=1")


@app.route("/nifty/cash/correct", methods=["POST"])
def nifty_correct_cash():
    """One-off bookkeeping fix: nudges cash WITHOUT moving the deposited
    baseline. See /cash/correct."""
    try:
        state = engine.load_state("nifty")
        amount = float(request.form["amount"])
        state["cash"] = float(state.get("cash", 0)) + amount
        engine.save_state(state, "nifty")
    except (KeyError, ValueError):
        pass
    return redirect("/nifty?edit=1")


@app.route("/provider/<name>")
def set_provider(name):
    """Manually force the data source: 'stooq' skips Yahoo entirely (use when
    Yahoo is known to be serving stale data during an outage), 'auto' goes
    back to Yahoo-first with automatic Stooq fallback on hard failures."""
    if name in ("auto", "stooq"):
        _PROVIDER["value"] = name
        _CACHE["ts"] = 0.0          # force both caches to re-fetch under the
        _NIFTY_CACHE["ts"] = 0.0    # new provider on the next page load
    ref = request.referrer or "/"
    sep = "&" if "?" in ref else "?"
    return redirect(f"{ref}{sep}refresh=1" if "refresh=1" not in ref else ref)


@app.route("/api/data")
def api_data():
    return jsonify(build_snapshot(force=request.args.get("refresh") == "1"))


# ---- editing: record your actual fills into state.json ----

@app.route("/position/add", methods=["POST"])
def position_add():
    try:
        tkr = request.form["ticker"]
        shares = int(request.form["shares"])
        price = float(request.form["price"])
    except (KeyError, ValueError):
        return redirect("/?edit=1")
    if tkr and shares > 0 and price > 0:
        state = engine.load_state()
        engine.apply_fill(state, engine.Order("BUY", tkr, shares, price, "MANUAL"))
        engine.save_state(state)
    return redirect("/?edit=1")


@app.route("/position/update", methods=["POST"])
def position_update():
    try:
        tkr = request.form["ticker"]
        shares = int(request.form["shares"])
        price = float(request.form["price"])
    except (KeyError, ValueError):
        return redirect("/?edit=1")
    state = engine.load_state()
    pos = state["positions"].get(tkr)
    if pos and shares > 0 and price > 0:
        # Correcting a fill changes the true cost basis -- true up cash by the
        # difference so account value doesn't silently drift (the original
        # add() already deducted the old cost basis from cash).
        state["cash"] = float(state.get("cash", 0)) + pos["shares"] * pos["entry"] - shares * price
        pos["shares"] = shares
        pos["entry"] = price
        pos["peak"] = max(float(pos.get("peak", price)), price)  # never below entry
        engine.save_state(state)
    return redirect("/?edit=1")


@app.route("/position/sell", methods=["POST"])
def position_sell():
    tkr = request.form.get("ticker", "")
    try:
        price = float(request.form["price"])
    except (KeyError, ValueError):
        return redirect("/?edit=1")
    state = engine.load_state()
    pos = state["positions"].get(tkr)
    if pos and price > 0:
        engine.apply_fill(state, engine.Order("SELL", tkr, pos["shares"], price, "MANUAL"))
        engine.save_state(state)
    return redirect("/?edit=1")


@app.route("/position/move-to-sr", methods=["POST"])
def move_position_to_sr():
    """Transfer a momentum-book holding into the S/R book AS-IS (same shares,
    same entry price, same since-date if known) -- not a sell/rebuy. Moves
    the position's cost basis from the momentum book's deposited baseline to
    the S/R book's, so neither book's P/L looks artificially better or worse
    because of the transfer (same principle as the /cash/correct tools)."""
    tkr = request.form.get("ticker", "")
    mom_state = engine.load_state()
    pos = mom_state["positions"].get(tkr)
    if not pos:
        return redirect("/?edit=1")
    sr_state = engine.load_state("sr")
    since = pos.get("since") or date.today().isoformat()
    sup_entry = None
    ohlc = _CACHE.get("ohlc")
    if ohlc is not None:
        sup_entry = sr_book._support_at(ohlc, tkr, since, config.SR_LOOKBACK_W)
    if sup_entry is None:
        sup_entry = float(pos["entry"]) * 0.95   # fallback: assume entry was near support
    sr_state["positions"][tkr] = {
        "shares": pos["shares"],
        "entry": pos["entry"],
        "peak": max(float(pos.get("peak", pos["entry"])), float(pos["entry"])),
        "sup_entry": sup_entry,
        "since": since,
    }
    cost_basis = float(pos["shares"]) * float(pos["entry"])
    mom_state["deposited"] = float(mom_state.get("deposited", config.CAPITAL)) - cost_basis
    sr_state["deposited"] = float(sr_state.get("deposited", config.CAPITAL)) + cost_basis
    del mom_state["positions"][tkr]
    engine.save_state(mom_state)
    engine.save_state(sr_state, "sr")
    return redirect("/?edit=1")


@app.route("/cash", methods=["POST"])
def set_cash():
    try:
        state = engine.load_state()
        new_cash = float(request.form["cash"])
        old_cash = float(state.get("cash", config.CAPITAL))
        # A cash change is a deposit/withdrawal (e.g. your monthly SIP), not profit:
        # move the P/L baseline by the same delta so contributions don't show as gains.
        state["deposited"] = float(state.get("deposited", config.CAPITAL)) + (new_cash - old_cash)
        state["cash"] = new_cash
        engine.save_state(state)
    except (KeyError, ValueError):
        pass
    return redirect("/?edit=1")


@app.route("/cash/correct", methods=["POST"])
def correct_cash():
    """One-off bookkeeping fix: nudges cash WITHOUT moving the deposited
    baseline (unlike /cash, which treats the change as a deposit/withdrawal).
    For correcting historical drift, e.g. from a position Update made before
    Update started truing up cash for the cost-basis change."""
    try:
        state = engine.load_state()
        amount = float(request.form["amount"])
        state["cash"] = float(state.get("cash", 0)) + amount
        engine.save_state(state)
    except (KeyError, ValueError):
        pass
    return redirect("/?edit=1")


# ---- editing the trailing-S/R book (a separate portfolio, book="sr") ----

@app.route("/sr/position/add", methods=["POST"])
def sr_position_add():
    try:
        tkr = request.form["ticker"]
        shares = int(request.form["shares"])
        price = float(request.form["price"])
    except (KeyError, ValueError):
        return redirect("/?edit=1")
    since = request.form.get("since") or date.today().isoformat()
    if tkr and shares > 0 and price > 0:
        state = engine.load_state("sr")
        engine.apply_fill(state, engine.Order("BUY", tkr, shares, price, "MANUAL"))
        state["positions"][tkr]["since"] = since   # honour the recorded buy date
        engine.save_state(state, "sr")
    return redirect("/?edit=1")


@app.route("/sr/position/update", methods=["POST"])
def sr_position_update():
    try:
        tkr = request.form["ticker"]
        shares = int(request.form["shares"])
        price = float(request.form["price"])
    except (KeyError, ValueError):
        return redirect("/?edit=1")
    state = engine.load_state("sr")
    pos = state["positions"].get(tkr)
    if pos and shares > 0 and price > 0:
        state["cash"] = float(state.get("cash", 0)) + pos["shares"] * pos["entry"] - shares * price
        pos["shares"] = shares
        pos["entry"] = price
        pos["peak"] = max(float(pos.get("peak", price)), price)
        if request.form.get("since"):
            pos["since"] = request.form["since"]
        pos.pop("sup_entry", None)   # recompute support from history on next load
        engine.save_state(state, "sr")
    return redirect("/?edit=1")


@app.route("/sr/position/topup", methods=["POST"])
def sr_position_topup():
    """Record a top-up fill on an EXISTING holding: blends the new shares into
    the position (weighted-average entry price) and deducts cash, rather than
    replacing the position's totals outright the way /sr/position/update does.
    Used for the "top up winners" suggestions shown when the book is full."""
    try:
        tkr = request.form["ticker"]
        add_shares = int(request.form["shares"])
        price = float(request.form["price"])
    except (KeyError, ValueError):
        return redirect("/?edit=1")
    state = engine.load_state("sr")
    pos = state["positions"].get(tkr)
    if pos and add_shares > 0 and price > 0:
        cost = add_shares * price
        fee = max(cost * config.COMMISSION_PCT, config.COMMISSION_MIN)
        old_shares = pos["shares"]
        new_shares = old_shares + add_shares
        pos["entry"] = (pos["entry"] * old_shares + cost + fee) / new_shares
        pos["shares"] = new_shares
        pos["peak"] = max(float(pos.get("peak", price)), price)
        state["cash"] = float(state.get("cash", 0)) - cost - fee
        state["fees_paid"] = float(state.get("fees_paid", 0.0)) + fee
        engine.save_state(state, "sr")
    return redirect("/?edit=1")


@app.route("/sr/position/sell", methods=["POST"])
def sr_position_sell():
    tkr = request.form.get("ticker", "")
    try:
        price = float(request.form["price"])
    except (KeyError, ValueError):
        return redirect("/?edit=1")
    state = engine.load_state("sr")
    pos = state["positions"].get(tkr)
    if pos and price > 0:
        engine.apply_fill(state, engine.Order("SELL", tkr, pos["shares"], price, "MANUAL"))
        engine.save_state(state, "sr")
    return redirect("/?edit=1")


@app.route("/sr/cash", methods=["POST"])
def sr_set_cash():
    try:
        state = engine.load_state("sr")
        new_cash = float(request.form["cash"])
        old_cash = float(state.get("cash", config.CAPITAL))
        # A cash change is a deposit/withdrawal (e.g. your monthly SIP), not profit:
        # move the P/L baseline by the same delta so contributions don't show as gains.
        state["deposited"] = float(state.get("deposited", config.CAPITAL)) + (new_cash - old_cash)
        state["cash"] = new_cash
        engine.save_state(state, "sr")
    except (KeyError, ValueError):
        pass
    return redirect("/?edit=1")


@app.route("/sr/cash/correct", methods=["POST"])
def sr_correct_cash():
    """One-off bookkeeping fix: nudges cash WITHOUT moving the deposited
    baseline. See /cash/correct."""
    try:
        state = engine.load_state("sr")
        amount = float(request.form["amount"])
        state["cash"] = float(state.get("cash", 0)) + amount
        engine.save_state(state, "sr")
    except (KeyError, ValueError):
        pass
    return redirect("/?edit=1")


def _lan_ip():
    """Best-effort LAN IP so a phone on the same Wi-Fi knows what to browse to."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))   # no packets sent; just picks the outbound iface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    # Default to localhost-only. Set HOST=0.0.0.0 to reach it from your phone on
    # the same Wi-Fi (read-only dashboard, but don't expose it to the open internet).
    host = os.environ.get("HOST", "127.0.0.1")
    print(f"Portfolio dashboard on http://127.0.0.1:{port}  (Ctrl-C to stop)")
    if host == "0.0.0.0":
        print(f"  On your phone (same Wi-Fi):  http://{_lan_ip()}:{port}")
    app.run(host=host, port=port, debug=False)
