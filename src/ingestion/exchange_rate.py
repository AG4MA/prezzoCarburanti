"""Fetch tasso di cambio EUR/USD dalla BCE (ECB)."""

import logging
import xml.etree.ElementTree as ET
from datetime import date, timedelta

import requests

from config import ECB_DAILY_URL, ECB_HIST_URL
from src.database.db import get_conn, upsert_exchange_rates, get_latest_date

log = logging.getLogger(__name__)

ECB_CUBE_NS = "{http://www.ecb.int/vocabulary/2002-08-01/eurofxref}Cube"


def _parse_ecb_xml(xml_text: str) -> list[dict]:
    """Parsa XML della BCE ed estrae i tassi EUR/USD."""
    root = ET.fromstring(xml_text)
    records = []

    # L'XML ha struttura: Cube/Cube[@time]/Cube[@currency, @rate]
    for cube in root.iter(ECB_CUBE_NS):
        time_attr = cube.attrib.get("time")
        if not time_attr:
            continue
        for rate_cube in cube:
            if rate_cube.attrib.get("currency") == "USD":
                records.append({
                    "date": time_attr,
                    "eur_usd": round(float(rate_cube.attrib["rate"]), 6),
                })
                break

    return records


def fetch_ecb_daily() -> list[dict]:
    """Scarica il tasso giornaliero corrente."""
    log.info("Fetch tasso EUR/USD giornaliero da BCE")
    resp = requests.get(ECB_DAILY_URL, timeout=30)
    resp.raise_for_status()
    return _parse_ecb_xml(resp.text)


def fetch_ecb_historical() -> list[dict]:
    """Scarica lo storico completo dei tassi (~90 giorni nel file hist)."""
    log.info("Fetch tassi EUR/USD storici da BCE")
    resp = requests.get(ECB_HIST_URL, timeout=60)
    resp.raise_for_status()
    records = _parse_ecb_xml(resp.text)
    log.info("Ottenuti %d tassi storici", len(records))
    return records


def ingest_exchange_rates():
    """Scarica tassi EUR/USD e li inserisce nel database."""
    log.info("=== Inizio ingestion tassi di cambio ===")

    with get_conn() as conn:
        latest = get_latest_date(conn, "exchange_rates")

    if latest and latest >= (date.today() - timedelta(days=2)).isoformat():
        # Basta il giornaliero
        records = fetch_ecb_daily()
    else:
        # Serve lo storico
        records = fetch_ecb_historical()

    if records:
        with get_conn() as conn:
            upsert_exchange_rates(conn, records)

    log.info("=== Fine ingestion tassi di cambio ===")
