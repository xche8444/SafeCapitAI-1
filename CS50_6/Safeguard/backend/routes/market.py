"""Routes for market data: K-line, watchlist, and pattern chart images."""
import math
import os
import re
import sys
from collections import OrderedDict
from datetime import datetime, timedelta

import yfinance as yf
from flask import Blueprint, jsonify, request, send_from_directory

from db.connection import get_connection

# LRU cache: keep at most 60 symbol×interval combinations, 5-minute TTL
# Implemented with OrderedDict (most recently accessed moved to end; oldest evicted when over capacity)
_KLINE_CACHE_MAX = 60
_KLINE_CACHE_TTL = timedelta(minutes=5)
_kline_cache: OrderedDict = OrderedDict()

_SAFEGUARD_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..")
)
_CHARTS_ROOT = os.path.join(_SAFEGUARD_DIR, "data", "charts")
_VALID_FAMILIES = {"candlestick", "chart", "harmonic"}

market_bp = Blueprint("market", __name__)


def _safe(val, default=0.0):
    """Return float val, or default if NaN/Inf (prevents invalid JSON)."""
    try:
        f = float(val)
        return default if (math.isnan(f) or math.isinf(f)) else f
    except (TypeError, ValueError):
        return default


def _kline_from_db(symbol: str, interval: str) -> list[dict] | None:
    """Try to serve K-line data from the market_data table for any interval."""
    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """SELECT timestamp, open_price, high_price, low_price,
                      close_price, volume
               FROM market_data
               WHERE ticker = %s AND time_interval = %s
               ORDER BY timestamp ASC""",
            (symbol, interval),
        )
        rows = cur.fetchall()
    except Exception as e:
        print(f"[kline] DB read failed: {e}")
        return None
    finally:
        cur.close()
        conn.close()

    if not rows:
        return None

    # 1H: keep hours and minutes; 1D/1W: date only
    date_fmt = "%Y-%m-%d %H:%M" if interval == "1h" else "%Y-%m-%d"

    result = []
    for ts, o, h, l, c, v in rows:
        if hasattr(ts, "timestamp"):
            epoch = int(ts.timestamp())
            date_str = ts.strftime(date_fmt)
        else:
            epoch = 0
            date_str = str(ts)[:10]
        result.append({
            "date": date_str,
            "time": epoch,
            "open": _safe(o),
            "high": _safe(h),
            "low": _safe(l),
            "close": _safe(c),
            "volume": _safe(v),
        })
    return result


def _kline_cache_get(key: str) -> list[dict] | None:
    """Retrieve from LRU cache; on hit, move the entry to the end (most recently used). Returns None on TTL expiry."""
    if key not in _kline_cache:
        return None
    data, ts = _kline_cache[key]
    if datetime.now() - ts > _KLINE_CACHE_TTL:
        del _kline_cache[key]
        return None
    _kline_cache.move_to_end(key)
    return data


def _kline_cache_set(key: str, data: list[dict]) -> None:
    """Write to LRU cache; evict the oldest entry when the capacity limit is exceeded."""
    _kline_cache[key] = (data, datetime.now())
    _kline_cache.move_to_end(key)
    while len(_kline_cache) > _KLINE_CACHE_MAX:
        _kline_cache.popitem(last=False)


def _kline_from_yfinance(symbol: str, interval: str) -> list[dict]:
    """Fallback: pull K-line data directly from yfinance with timeout and LRU caching."""
    period_map = {
        "1h":  "60d",
        "1d":  "5y",
        "1wk": "10y",
        "1mo": "max",
        "3mo": "max",
    }
    period = period_map.get(interval, "1y")

    cache_key = f"{symbol}_{interval}"
    cached = _kline_cache_get(cache_key)
    if cached is not None:
        print(f"[kline] cache hit: {cache_key}")
        return cached

    try:
        print(f"[kline] fetching {symbol} {interval} from yfinance (period={period})")
        df = yf.Ticker(symbol).history(period=period, interval=interval, timeout=10)

        if df.empty:
            return []

        df.reset_index(inplace=True)
        df.dropna(subset=["Open", "High", "Low", "Close"], inplace=True)

        if df.empty:
            return []

        date_col = "Datetime" if "Datetime" in df.columns else "Date"
        fmt = "%Y-%m-%d %H:%M" if interval == "1h" else "%Y-%m-%d"

        result = [
            {
                "date": row[date_col].strftime(fmt) if hasattr(row[date_col], "strftime") else str(row[date_col])[:16],
                "time": int(row[date_col].timestamp()) if hasattr(row[date_col], "timestamp") else 0,
                "open": _safe(row["Open"]),
                "high": _safe(row["High"]),
                "low": _safe(row["Low"]),
                "close": _safe(row["Close"]),
                "volume": _safe(row.get("Volume", 0)),
            }
            for _, row in df.iterrows()
        ]

        _kline_cache_set(cache_key, result)
        print(f"[kline] fetched {len(result)} bars for {symbol} {interval}")
        return result

    except Exception as e:
        print(f"[kline] yfinance error for {symbol} {interval}: {e}", file=sys.stderr)
        return []


@market_bp.route("/kline")
def get_kline():
    symbol = request.args.get("symbol", "USO")
    interval = request.args.get("interval", "1h")

    db_data = _kline_from_db(symbol, interval)
    if db_data:
        return jsonify(db_data)

    return jsonify(_kline_from_yfinance(symbol, interval))


def _get_symbols():
    """Return list of (ticker, company_name) from DB, falling back to defaults."""
    default_symbols = [
        ("AAPL", "Apple Inc."), ("TSLA", "Tesla Inc."), ("NVDA", "NVIDIA Corp."),
        ("MSFT", "Microsoft Corp."), ("AMZN", "Amazon.com Inc."), ("GOOGL", "Alphabet Inc."),
        ("META", "Meta Platforms"), ("NFLX", "Netflix Inc."), ("SPY", "SPDR S&P 500"),
        ("QQQ", "Invesco QQQ"),
    ]
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT ticker, company_name FROM assets")
        rows = cursor.fetchall()
        if rows:
            return [(r[0], r[1]) for r in rows]
    except Exception as e:
        print("DB assets error:", e)
    finally:
        if "cursor" in locals():
            cursor.close()
        if "conn" in locals():
            conn.close()
    return default_symbols


@market_bp.route("/watchlist")
def get_watchlist():
    """Fast endpoint: returns names only (DB / defaults, no yfinance)."""
    symbols = _get_symbols()
    return jsonify([{"symbol": t, "name": n} for t, n in symbols])


def _fetch_quote(ticker: str):
    """Fetch latest price & daily change for a single ticker."""
    try:
        hist = yf.Ticker(ticker).history(period="5d").dropna(subset=["Close"])
        if len(hist) >= 2:
            prev = _safe(hist.iloc[-2]["Close"])
            last = _safe(hist.iloc[-1]["Close"])
            pct = (last - prev) / prev * 100 if prev else 0.0
            return {"symbol": ticker, "price": round(last, 2), "change": round(_safe(pct), 2)}
    except Exception as e:
        print(f"Quote fetch error {ticker}:", e)
    return {"symbol": ticker, "price": None, "change": None}


@market_bp.route("/watchlist/quotes")
def get_watchlist_quotes():
    """Slow endpoint: returns price & change via yfinance (parallelised)."""
    from concurrent.futures import ThreadPoolExecutor

    symbols = _get_symbols()
    tickers = [t for t, _ in symbols]

    with ThreadPoolExecutor(max_workers=min(len(tickers), 10)) as pool:
        results = list(pool.map(_fetch_quote, tickers))

    return jsonify(results)


# ── Pattern chart images ──────────────────────────────────────────


def _parse_chart_filename(name: str) -> dict | None:
    """Extract pattern, ticker, datetime from e.g. 'Bearish Engulfing_AAPL_2025-05-07_04_00_00.png'."""
    if not name.lower().endswith(".png"):
        return None
    base = name[:-4]
    m = re.match(r"^(.+?)_([A-Z]{1,5})_(\d{4}-\d{2}-\d{2}_\d{2}_\d{2}_\d{2})$", base)
    if not m:
        return None
    date_str = m.group(3).replace("_", "-", 1)
    return {
        "pattern": m.group(1),
        "ticker": m.group(2),
        "date": date_str[:10],
        "filename": name,
    }


@market_bp.route("/charts")
def list_charts():
    """Return a JSON list of all generated chart images, optionally filtered."""
    family_filter = request.args.get("family")
    ticker_filter = request.args.get("ticker", "").upper() or None
    pattern_filter = request.args.get("pattern", "").lower() or None

    families = (
        [family_filter] if family_filter in _VALID_FAMILIES else sorted(_VALID_FAMILIES)
    )

    items: list[dict] = []
    for fam in families:
        fam_dir = os.path.join(_CHARTS_ROOT, fam)
        if not os.path.isdir(fam_dir):
            continue
        for fname in sorted(os.listdir(fam_dir)):
            info = _parse_chart_filename(fname)
            if not info:
                continue
            if ticker_filter and info["ticker"] != ticker_filter:
                continue
            if pattern_filter and pattern_filter not in info["pattern"].lower():
                continue
            info["family"] = fam
            info["url"] = f"/api/charts/{fam}/{fname}"
            items.append(info)

    return jsonify(items)


@market_bp.route("/charts/<family>/<path:filename>")
def serve_chart(family: str, filename: str):
    """Serve a single chart PNG."""
    if family not in _VALID_FAMILIES:
        return jsonify({"error": "invalid family"}), 404
    fam_dir = os.path.join(_CHARTS_ROOT, family)
    return send_from_directory(fam_dir, filename, mimetype="image/png")
