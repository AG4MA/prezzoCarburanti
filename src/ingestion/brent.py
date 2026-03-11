"""Fetch quotazioni Brent Crude Oil (e WTI) da Yahoo Finance / FRED."""

import logging
from datetime import date, timedelta

import yfinance as yf
import requests

from config import BRENT_TICKER, FRED_API_KEY
from src.database.db import get_conn, upsert_brent, get_latest_date

log = logging.getLogger(__name__)

FRED_BASE = "https://api.stlouisfed.org/fred/series/observations"


def fetch_brent_yfinance(start: date, end: date) -> list[dict]:
    """Scarica quotazioni Brent futures da Yahoo Finance."""
    log.info("Fetch Brent da yfinance (%s → %s)", start, end)
    ticker = yf.Ticker(BRENT_TICKER)
    hist = ticker.history(start=start.isoformat(), end=end.isoformat())
    if hist.empty:
        log.warning("Nessun dato Brent da yfinance")
        return []

    records = []
    for dt, row in hist.iterrows():
        d = dt.strftime("%Y-%m-%d")
        if row["Close"] and row["Close"] > 0:
            records.append({
                "date": d,
                "price_usd": round(float(row["Close"]), 2),
                "source": "yfinance",
            })
    log.info("Ottenute %d quotazioni Brent da yfinance", len(records))
    return records


def fetch_brent_fred(start: date, end: date) -> list[dict]:
    """Fallback: scarica Brent da FRED API (richiede API key)."""
    if not FRED_API_KEY:
        log.warning("FRED_API_KEY non configurata, skip FRED")
        return []

    log.info("Fetch Brent da FRED (%s → %s)", start, end)
    params = {
        "series_id": "DCOILBRENTEU",
        "api_key": FRED_API_KEY,
        "file_type": "json",
        "observation_start": start.isoformat(),
        "observation_end": end.isoformat(),
    }
    resp = requests.get(FRED_BASE, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    records = []
    for obs in data.get("observations", []):
        if obs["value"] != ".":
            records.append({
                "date": obs["date"],
                "price_usd": round(float(obs["value"]), 2),
                "source": "fred",
            })
    log.info("Ottenute %d quotazioni Brent da FRED", len(records))
    return records


def ingest_brent(days_back: int = 365):
    """Scarica quotazioni Brent e le inserisce nel database."""
    log.info("=== Inizio ingestion Brent ===")

    with get_conn() as conn:
        latest = get_latest_date(conn, "brent_prices")

    if latest:
        start = date.fromisoformat(latest) + timedelta(days=1)
    else:
        start = date.today() - timedelta(days=days_back)
    end = date.today()

    if start >= end:
        log.info("Brent già aggiornato")
        return

    # Prova yfinance, fallback FRED
    records = fetch_brent_yfinance(start, end)
    if not records:
        records = fetch_brent_fred(start, end)

    if records:
        with get_conn() as conn:
            upsert_brent(conn, records)

    log.info("=== Fine ingestion Brent ===")
