"""
ALGORITMO 4 — Event-Based Spike Analysis

Correla spike di prezzo alla pompa con spike sul mercato internazionale.
Identifica spike alla pompa SENZA corrispondente spike sul Brent
→ segnale forte di speculazione ingiustificata.
"""

import logging
from datetime import date, timedelta

import numpy as np
import pandas as pd

from config import SPIKE_PCT_THRESHOLD
from src.database.db import query_df

log = logging.getLogger(__name__)


def _detect_spikes(series: pd.Series, threshold_pct: float) -> pd.Series:
    """
    Identifica spike: variazione % giornaliera > soglia.
    Ritorna una Series booleana con True dove c'è spike.
    """
    pct_change = series.pct_change() * 100
    return pct_change.abs() > threshold_pct


def analyze_event_spikes(days_back: int = 90) -> pd.DataFrame:
    """
    Identifica spike di prezzo alla pompa non giustificati dal Brent.

    Ritorna DataFrame con:
        date, carburante, provincia, pump_change_pct, brent_change_pct,
        is_unjustified, tipo ('spike_no_brent' o 'spike_sproporzionato')
    """
    start = (date.today() - timedelta(days=days_back)).isoformat()

    # Media nazionale giornaliera per carburante
    pump = query_df("""
        SELECT p.data_comunicazione as date, p.carburante,
               AVG(p.prezzo) as avg_price
        FROM prices p
        WHERE p.data_comunicazione >= ?
          AND p.carburante IN ('benzina', 'gasolio')
          AND p.is_self = 1
        GROUP BY p.data_comunicazione, p.carburante
        ORDER BY p.data_comunicazione
    """, [start])

    brent = query_df("""
        SELECT date, price_usd FROM brent_prices
        WHERE date >= ? ORDER BY date
    """, [start])

    if pump.empty or brent.empty:
        log.warning("Dati insufficienti per event spike analysis")
        return pd.DataFrame()

    brent = brent.set_index("date")
    brent["brent_pct"] = brent["price_usd"].pct_change() * 100

    results = []
    for carburante in pump["carburante"].unique():
        fuel = pump[pump["carburante"] == carburante].set_index("date")
        fuel["pump_pct"] = fuel["avg_price"].pct_change() * 100

        # Unisci con Brent
        merged = fuel.join(brent[["brent_pct"]], how="inner")
        if merged.empty:
            continue

        # Trova spike alla pompa
        pump_spikes = merged["pump_pct"].abs() > SPIKE_PCT_THRESHOLD

        for dt, row in merged[pump_spikes].iterrows():
            pump_chg = row["pump_pct"]
            brent_chg = row["brent_pct"]

            # Caso 1: spike alla pompa senza spike Brent
            if abs(brent_chg) < SPIKE_PCT_THRESHOLD / 2:
                results.append({
                    "date": dt,
                    "carburante": carburante,
                    "pump_change_pct": round(pump_chg, 2),
                    "brent_change_pct": round(brent_chg, 2),
                    "tipo": "spike_no_brent",
                    "is_unjustified": True,
                })
            # Caso 2: spike sproporzionato (pompa sale molto più del Brent)
            elif pump_chg > 0 and brent_chg > 0 and pump_chg > brent_chg * 2:
                results.append({
                    "date": dt,
                    "carburante": carburante,
                    "pump_change_pct": round(pump_chg, 2),
                    "brent_change_pct": round(brent_chg, 2),
                    "tipo": "spike_sproporzionato",
                    "is_unjustified": True,
                })

    if not results:
        return pd.DataFrame()

    df = pd.DataFrame(results)
    log.info("Event Spike: trovati %d spike ingiustificati", len(df))
    return df


def _find_provincial_spikes(days_back: int = 90) -> pd.DataFrame:
    """
    Trova spike a livello provinciale per identificare aree specifiche.
    """
    start = (date.today() - timedelta(days=days_back)).isoformat()

    pump = query_df("""
        SELECT p.data_comunicazione as date, p.carburante,
               s.provincia, AVG(p.prezzo) as avg_price
        FROM prices p
        JOIN stations s ON p.id_impianto = s.id_impianto
        WHERE p.data_comunicazione >= ?
          AND p.carburante IN ('benzina', 'gasolio')
          AND p.is_self = 1
        GROUP BY p.data_comunicazione, p.carburante, s.provincia
        ORDER BY p.data_comunicazione
    """, [start])

    brent = query_df("""
        SELECT date, price_usd FROM brent_prices
        WHERE date >= ? ORDER BY date
    """, [start])

    if pump.empty or brent.empty:
        return pd.DataFrame()

    brent = brent.set_index("date")
    brent["brent_pct"] = brent["price_usd"].pct_change() * 100

    results = []
    for (carb, prov), group in pump.groupby(["carburante", "provincia"]):
        g = group.set_index("date")
        g["pump_pct"] = g["avg_price"].pct_change() * 100
        merged = g.join(brent[["brent_pct"]], how="inner")

        pump_spikes = merged["pump_pct"].abs() > SPIKE_PCT_THRESHOLD
        for dt, row in merged[pump_spikes].iterrows():
            if abs(row["brent_pct"]) < SPIKE_PCT_THRESHOLD / 2:
                results.append({
                    "date": dt,
                    "carburante": carb,
                    "provincia": prov,
                    "pump_change_pct": round(row["pump_pct"], 2),
                    "brent_change_pct": round(row["brent_pct"], 2),
                })

    return pd.DataFrame(results) if results else pd.DataFrame()


def get_event_spike_anomalies(days_back: int = 90) -> list[dict]:
    """Ritorna anomalie event spike per insert nel DB."""
    run_date = date.today().isoformat()
    df = analyze_event_spikes(days_back)
    prov_df = _find_provincial_spikes(days_back)

    anomalies = []

    # Anomalie nazionali
    if not df.empty:
        for _, row in df.iterrows():
            anomalies.append({
                "run_date": run_date,
                "id_impianto": None,
                "tipo_anomalia": f"event_{row['tipo']}",
                "carburante": row["carburante"],
                "prezzo_praticato": None,
                "prezzo_atteso": None,
                "delta": row["pump_change_pct"] - row["brent_change_pct"],
                "z_score": None,
                "provincia": None,
                "bandiera": None,
                "dettagli": (
                    f"Data {row['date']}: pompa {row['pump_change_pct']:+.1f}%, "
                    f"Brent {row['brent_change_pct']:+.1f}%"
                ),
            })

    # Anomalie provinciali
    if not prov_df.empty:
        for _, row in prov_df.iterrows():
            anomalies.append({
                "run_date": run_date,
                "id_impianto": None,
                "tipo_anomalia": "event_spike_provinciale",
                "carburante": row["carburante"],
                "prezzo_praticato": None,
                "prezzo_atteso": None,
                "delta": row["pump_change_pct"] - row["brent_change_pct"],
                "z_score": None,
                "provincia": row["provincia"],
                "bandiera": None,
                "dettagli": (
                    f"Data {row['date']}, {row['provincia']}: "
                    f"pompa {row['pump_change_pct']:+.1f}%, "
                    f"Brent {row['brent_change_pct']:+.1f}%"
                ),
            })

    return anomalies
