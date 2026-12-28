"""
Configuration for the OMXS30 momentum trading system.

All strategy parameters are the validated "champion" values from the research
in ../backtest.py and ../experiments/. Do not tune these lightly — the
walk-forward test (../experiments/walk_forward.py) showed re-tuning HURTS.
"""

import os

# ---- Strategy parameters (fixed — see experiments/) ----
TOP_N = 4                 # positions held at once
MOMENTUM_WEEKS = 12       # ranking lookback
RANK_BUFFER = 4           # hold while rank <= TOP_N + RANK_BUFFER (i.e. top 8)
TREND_SMA_WEEKS = 20      # only own stocks above their 20-week SMA
TRAIL_STOP_PCT = 0.20     # daily-checked 20% trailing stop
MAX_EXPOSURE = 0.85       # fraction of capital invested (rest cash buffer)

# ---- Trailing Support/Resistance strategy (see ../backtest_sr_trailing.py) ----
# Buy a dip to support in an uptrend; exit on a 20% trailing stop (not at
# resistance). Best ACTIVE strategy in the research. Run as a simulated paper
# book on the dashboard alongside the momentum book.
SR_LOOKBACK_W = 12        # Donchian window (weeks) for support = rolling low
SR_SUPPORT_TOUCH = 0.03   # "near support" = weekly low within 3% of that low
SR_TREND_SMA_W = 40       # only buy dips while price is above its 40-week SMA
SR_STOP_BELOW = 0.05      # early-failure stop: 5% below the entry support level
SR_TRAIL = 0.20           # trailing stop from the position's peak
SR_MAX_POS = 6            # concurrent positions, equal-weight
SR_HISTORY_YEARS = 3      # how much daily OHLC to pull for the live sim
SR_SIP_MONTHLY = float(os.environ.get("SR_SIP_MONTHLY", 25_000))  # SEK, auto-credited each month
SR_SIP_START_MONTH = os.environ.get("SR_SIP_START_MONTH", "2026-07")  # "YYYY-MM" trading began; no SIP that month, one credited each month after

# ---- Account ----
CAPITAL = float(os.environ.get("CAPITAL", 100_000))   # SEK, initial (paper mode)
COMMISSION_PCT = 0.0015   # Nordnet 0.15%
COMMISSION_MIN = 39       # SEK minimum per trade

# ---- Universe: OMXS30 constituents (Yahoo tickers) ----
TICKERS = [
    "ABB.ST", "ADDT-B.ST", "ALFA.ST", "ASSA-B.ST", "AZN.ST", "ATCO-A.ST",
    "BOL.ST", "EPI-A.ST", "EQT.ST", "ERIC-B.ST", "ESSITY-B.ST", "EVO.ST",
    "HM-B.ST", "HEXA-B.ST", "INVE-B.ST", "LIFCO-B.ST", "NIBE-B.ST", "NDA-SE.ST",
    "SAAB-B.ST", "SAND.ST", "SEB-A.ST", "SKA-B.ST", "SKF-B.ST", "SCA-B.ST",
    "SHB-A.ST", "SWED-A.ST", "TEL2-B.ST", "TELIA.ST", "VOLV-B.ST",
]

# ---- Nifty 50 S/R book (second market — see ../backtest observations) ----
# Same trailing-S/R strategy run on India's Nifty 50 via the user's Indian
# brokerage. Separate paper book, INR-denominated, Indian delivery fees.
NIFTY_TICKERS = [t + ".NS" for t in [
    "RELIANCE", "HDFCBANK", "ICICIBANK", "INFY", "TCS", "ITC", "LT", "KOTAKBANK",
    "AXISBANK", "SBIN", "BHARTIARTL", "BAJFINANCE", "HINDUNILVR", "ASIANPAINT",
    "MARUTI", "HCLTECH", "SUNPHARMA", "TITAN", "ULTRACEMCO", "WIPRO", "NESTLEIND",
    "ONGC", "POWERGRID", "NTPC", "TATAMOTORS", "TATASTEEL", "JSWSTEEL", "ADANIENT",
    "ADANIPORTS", "GRASIM", "HDFCLIFE", "SBILIFE", "BAJAJFINSV", "BAJAJ-AUTO",
    "BRITANNIA", "CIPLA", "COALINDIA", "DRREDDY", "EICHERMOT", "HEROMOTOCO",
    "HINDALCO", "INDUSINDBK", "M&M", "APOLLOHOSP", "BPCL", "TECHM", "TATACONSUM",
    "LTIM", "SHRIRAMFIN", "DIVISLAB",
]]
NIFTY_CAPITAL = float(os.environ.get("NIFTY_CAPITAL", 1_000_000))  # INR (10 lakh)
NIFTY_COMMISSION_PCT = 0.0012    # ~0.12%/side delivery (STT+txn+GST+stamp)
NIFTY_COMMISSION_MIN = 0.0       # discount broker: no minimum

# ---- Paths ----
# DATA_DIR holds the mutable state (positions, cash, logs). Defaults to this
# folder for local use; set STATE_DIR to a persistent-disk path when hosting
# online (e.g. STATE_DIR=/var/data on Render) so edits survive restarts.
_HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("STATE_DIR", _HERE)
os.makedirs(DATA_DIR, exist_ok=True)
STATE_FILE = os.path.join(DATA_DIR, "state.json")
SR_STATE_FILE = os.path.join(DATA_DIR, "sr_state.json")       # trailing-S/R paper book
NIFTY_STATE_FILE = os.path.join(DATA_DIR, "nifty_state.json")  # Nifty 50 S/R paper book
OMX_OPT_STATE_FILE = os.path.join(DATA_DIR, "omx_options_state.json")  # OMXS30 option paper bot
LOG_FILE = os.path.join(DATA_DIR, "trades.log")

# ---- Nordnet API (fill via environment; never hard-code secrets) ----
# Access must be enabled for your account — verify at nordnet.se and against the
# official API docs before switching the broker to 'nordnet'.
NORDNET_BASE = os.environ.get("NORDNET_BASE", "https://www.nordnet.se/api/2")
NORDNET_USER = os.environ.get("NORDNET_USER", "")
NORDNET_PASS = os.environ.get("NORDNET_PASS", "")
NORDNET_ACCNO = os.environ.get("NORDNET_ACCNO", "")
# Safety gate: live orders are refused unless you set this to "1" AFTER you have
# verified every endpoint/auth detail below against the current Nordnet docs.
NORDNET_VERIFIED = os.environ.get("NORDNET_VERIFIED", "0") == "1"
