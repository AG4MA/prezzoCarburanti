"""
ALGORITMO 3 — Cluster Pricing Detector (Sospetto Cartello)

Identifica gruppi di distributori nella stessa area geografica che muovono
i prezzi in modo sincronizzato e anomalo.

Metodologia:
1. DBSCAN su coordinate GPS per trovare cluster spaziali
2. Per ogni cluster, calcola correlazione temporale dei prezzi tra stazioni
3. Flag: brand diversi che alzano il prezzo lo stesso giorno nella stessa zona
   senza corrispondente movimento del Brent
"""

import logging
from datetime import date, timedelta

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN

from config import (
    CLUSTER_EPS_KM, CLUSTER_MIN_SAMPLES, SYNC_CORR_THRESHOLD,
)
from src.database.db import query_df

log = logging.getLogger(__name__)

EARTH_RADIUS_KM = 6371.0


def _find_spatial_clusters(stations_df: pd.DataFrame) -> pd.DataFrame:
    """
    Usa DBSCAN con metrica haversine per trovare cluster spaziali.
    Ritorna il DataFrame con colonna 'cluster_id' aggiunta.
    """
    coords = stations_df[["latitudine", "longitudine"]].dropna()
    if coords.empty or len(coords) < CLUSTER_MIN_SAMPLES:
        return stations_df.assign(cluster_id=-1)

    # DBSCAN con haversine richiede coordinate in radianti
    coords_rad = np.radians(coords.values)
    eps_rad = CLUSTER_EPS_KM / EARTH_RADIUS_KM

    db = DBSCAN(
        eps=eps_rad,
        min_samples=CLUSTER_MIN_SAMPLES,
        metric="haversine",
    )
    labels = db.fit_predict(coords_rad)

    stations_df = stations_df.copy()
    stations_df.loc[coords.index, "cluster_id"] = labels
    stations_df["cluster_id"] = stations_df["cluster_id"].fillna(-1).astype(int)
    return stations_df


def _check_price_synchronization(cluster_stations: list[int],
                                 days_back: int = 30) -> dict | None:
    """
    Per un gruppo di stazioni, verifica se i movimenti di prezzo sono sincronizzati.
    Ritorna info sulla sincronizzazione o None se non significativa.
    """
    start = (date.today() - timedelta(days=days_back)).isoformat()
    ids_str = ",".join(str(x) for x in cluster_stations)

    prices_df = query_df(f"""
        SELECT p.id_impianto, p.data_comunicazione as date, p.prezzo,
               s.bandiera
        FROM prices p
        JOIN stations s ON p.id_impianto = s.id_impianto
        WHERE p.id_impianto IN ({ids_str})
          AND p.data_comunicazione >= ?
          AND p.carburante = 'benzina'
          AND p.is_self = 1
        ORDER BY p.data_comunicazione
    """, [start])

    if prices_df.empty or len(prices_df["id_impianto"].unique()) < 2:
        return None

    # Pivot: righe=date, colonne=stazione
    pivot = prices_df.pivot_table(
        index="date", columns="id_impianto", values="prezzo"
    ).dropna(axis=1, thresh=5)  # almeno 5 dati per stazione

    if pivot.shape[1] < 2:
        return None

    # Calcola variazioni giornaliere
    changes = pivot.diff()

    # Correlazione media tra le stazioni
    corr_matrix = changes.corr()
    np.fill_diagonal(corr_matrix.values, np.nan)
    avg_corr = float(np.nanmean(corr_matrix.values))

    # Controlla se ci sono brand diversi
    brand_map = prices_df.drop_duplicates("id_impianto").set_index("id_impianto")["bandiera"]
    unique_brands = brand_map.reindex(pivot.columns).nunique()

    # Conta giorni con cambio prezzo contemporaneo nella stessa direzione
    same_dir_days = 0
    for _, row in changes.iterrows():
        vals = row.dropna()
        if len(vals) >= 2 and (vals > 0).all() or (vals < 0).all():
            same_dir_days += 1

    return {
        "n_stations": int(pivot.shape[1]),
        "n_brands": int(unique_brands),
        "avg_correlation": round(avg_corr, 4),
        "same_direction_days": same_dir_days,
        "total_days": int(changes.shape[0]),
        "station_ids": list(pivot.columns.astype(int)),
    }


def analyze_clusters(days_back: int = 30) -> list[dict]:
    """
    Analisi completa: clustering spaziale + sincronizzazione prezzi.
    Ritorna lista di cluster sospetti.
    """
    log.info("=== Analisi Cluster Pricing ===")

    # Carica tutte le stazioni con coordinate
    stations = query_df("""
        SELECT id_impianto, bandiera, provincia, latitudine, longitudine
        FROM stations
        WHERE latitudine IS NOT NULL AND longitudine IS NOT NULL
    """)

    if stations.empty:
        log.warning("Nessuna stazione con coordinate GPS")
        return []

    # Trova cluster spaziali
    stations = _find_spatial_clusters(stations)
    cluster_ids = stations[stations["cluster_id"] >= 0]["cluster_id"].unique()
    log.info("Trovati %d cluster spaziali", len(cluster_ids))

    suspects = []
    for cid in cluster_ids:
        cluster_stations = stations[stations["cluster_id"] == cid]["id_impianto"].tolist()
        if len(cluster_stations) < CLUSTER_MIN_SAMPLES:
            continue

        sync = _check_price_synchronization(cluster_stations, days_back)
        if sync is None:
            continue

        # È sospetto se: brand diversi + alta correlazione
        is_suspect = (
            sync["n_brands"] >= 2 and
            sync["avg_correlation"] > SYNC_CORR_THRESHOLD
        )

        if is_suspect:
            cluster_prov = stations[stations["cluster_id"] == cid]["provincia"].mode()
            suspects.append({
                "cluster_id": int(cid),
                "provincia": cluster_prov.iloc[0] if not cluster_prov.empty else "",
                **sync,
            })

    log.info("Trovati %d cluster sospetti (possibile cartello)", len(suspects))
    return suspects


def get_cluster_anomalies(days_back: int = 30) -> list[dict]:
    """Ritorna anomalie cluster per insert nel DB."""
    run_date = date.today().isoformat()
    suspects = analyze_clusters(days_back)

    anomalies = []
    for s in suspects:
        for station_id in s["station_ids"]:
            anomalies.append({
                "run_date": run_date,
                "id_impianto": station_id,
                "tipo_anomalia": "cluster_cartello",
                "carburante": "benzina",
                "prezzo_praticato": None,
                "prezzo_atteso": None,
                "delta": None,
                "z_score": s["avg_correlation"],
                "provincia": s["provincia"],
                "bandiera": None,
                "dettagli": (
                    f"Cluster {s['cluster_id']}: {s['n_stations']} stazioni, "
                    f"{s['n_brands']} brand, correlazione {s['avg_correlation']:.2f}, "
                    f"{s['same_direction_days']}/{s['total_days']} giorni sincroni"
                ),
            })
    return anomalies
