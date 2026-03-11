"""
ALGORITMO 2 — Rocket & Feather Detector

Misura l'asimmetria temporale: i prezzi alla pompa salgono rapidamente
quando il Brent sale, ma scendono lentamente quando il Brent cala.

Metodologia:
1. Identifica periodi di Brent in salita e in discesa
2. Misura la velocità di adeguamento dei prezzi alla pompa
3. Confronta velocità salita vs discesa per brand/provincia
4. Rapporto > soglia → segnale di asimmetria (speculazione)
"""

import logging
from datetime import date, timedelta

import numpy as np
import pandas as pd

from config import ROCKET_FEATHER_RATIO
from src.database.db import query_df

log = logging.getLogger(__name__)


def _get_time_series(days_back: int = 90) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Recupera serie temporali di prezzi medi alla pompa e Brent.
    Ritorna (pump_prices, brent_prices) come DataFrame con indice data.
    """
    start = (date.today() - timedelta(days=days_back)).isoformat()

    pump = query_df("""
        SELECT p.data_comunicazione as date,
               p.carburante,
               s.bandiera,
               s.provincia,
               AVG(p.prezzo) as avg_price
        FROM prices p
        JOIN stations s ON p.id_impianto = s.id_impianto
        WHERE p.data_comunicazione >= ?
          AND p.carburante IN ('benzina', 'gasolio')
          AND p.is_self = 1
        GROUP BY p.data_comunicazione, p.carburante, s.bandiera, s.provincia
        ORDER BY p.data_comunicazione
    """, [start])

    brent = query_df("""
        SELECT date, price_usd FROM brent_prices
        WHERE date >= ? ORDER BY date
    """, [start])

    return pump, brent


def _calc_pass_through(pump_series: pd.Series, brent_series: pd.Series,
                       window: int = 7) -> dict:
    """
    Calcola la velocità di pass-through (trasmissione) dei prezzi.

    Confronta variazioni cumulate del Brent con variazioni cumulate alla pompa
    su finestre di N giorni, separando periodi di rialzo e ribasso.
    """
    # Allinea le serie per data
    combined = pd.DataFrame({
        "pump": pump_series,
        "brent": brent_series
    }).dropna()

    if len(combined) < window * 2:
        return {"up_speed": np.nan, "down_speed": np.nan, "ratio": np.nan}

    # Variazioni rolling
    brent_chg = combined["brent"].pct_change(window)
    pump_chg = combined["pump"].pct_change(window)

    # Separa periodi di rialzo e ribasso del Brent
    up_mask = brent_chg > 0.01    # Brent salito di almeno 1%
    down_mask = brent_chg < -0.01  # Brent sceso di almeno 1%

    if up_mask.sum() < 3 or down_mask.sum() < 3:
        return {"up_speed": np.nan, "down_speed": np.nan, "ratio": np.nan}

    # Velocità = rapporto medio tra variazione pompa e variazione Brent
    up_speed = (pump_chg[up_mask] / brent_chg[up_mask]).median()
    down_speed = (pump_chg[down_mask] / brent_chg[down_mask]).median()

    if down_speed > 0 and not np.isnan(down_speed):
        ratio = up_speed / down_speed
    else:
        ratio = np.nan

    return {
        "up_speed": round(float(up_speed), 4) if not np.isnan(up_speed) else None,
        "down_speed": round(float(down_speed), 4) if not np.isnan(down_speed) else None,
        "ratio": round(float(ratio), 4) if not np.isnan(ratio) else None,
    }


def analyze_rocket_feather(days_back: int = 90) -> pd.DataFrame:
    """
    Analizza l'asimmetria rocket & feather per brand e provincia.

    Ritorna DataFrame con:
        segmento, segmento_valore, carburante, up_speed, down_speed, ratio, is_anomaly
    """
    pump_df, brent_df = _get_time_series(days_back)
    if pump_df.empty or brent_df.empty:
        log.warning("Dati insufficienti per analisi rocket & feather")
        return pd.DataFrame()

    brent_df = brent_df.set_index("date")
    brent_series = brent_df["price_usd"]

    results = []

    for carburante in ["benzina", "gasolio"]:
        fuel_df = pump_df[pump_df["carburante"] == carburante]

        # Analisi per brand
        for bandiera in fuel_df["bandiera"].unique():
            brand_df = fuel_df[fuel_df["bandiera"] == bandiera]
            avg_by_date = brand_df.groupby("date")["avg_price"].mean()
            pt = _calc_pass_through(avg_by_date, brent_series)
            if pt["ratio"] is not None:
                results.append({
                    "segmento": "brand",
                    "segmento_valore": bandiera,
                    "carburante": carburante,
                    **pt,
                })

        # Analisi per provincia
        for provincia in fuel_df["provincia"].unique():
            prov_df = fuel_df[fuel_df["provincia"] == provincia]
            avg_by_date = prov_df.groupby("date")["avg_price"].mean()
            pt = _calc_pass_through(avg_by_date, brent_series)
            if pt["ratio"] is not None:
                results.append({
                    "segmento": "provincia",
                    "segmento_valore": provincia,
                    "carburante": carburante,
                    **pt,
                })

    if not results:
        return pd.DataFrame()

    df = pd.DataFrame(results)
    df["is_anomaly"] = df["ratio"] > ROCKET_FEATHER_RATIO
    n_anom = df["is_anomaly"].sum()
    log.info("Rocket & Feather: %d segmenti analizzati, %d anomali", len(df), n_anom)
    return df


def get_rocket_feather_anomalies(days_back: int = 90) -> list[dict]:
    """Ritorna anomalie rocket & feather per insert nel DB."""
    run_date = date.today().isoformat()
    df = analyze_rocket_feather(days_back)
    if df.empty:
        return []

    anomalies = []
    for _, row in df[df["is_anomaly"]].iterrows():
        anomalies.append({
            "run_date": run_date,
            "id_impianto": None,
            "tipo_anomalia": "rocket_feather",
            "carburante": row["carburante"],
            "prezzo_praticato": None,
            "prezzo_atteso": None,
            "delta": None,
            "z_score": row["ratio"],
            "provincia": row["segmento_valore"] if row["segmento"] == "provincia" else None,
            "bandiera": row["segmento_valore"] if row["segmento"] == "brand" else None,
            "dettagli": (
                f"{row['segmento']}={row['segmento_valore']}: "
                f"salita {row['up_speed']}, discesa {row['down_speed']}, "
                f"rapporto {row['ratio']:.2f}"
            ),
        })
    return anomalies
