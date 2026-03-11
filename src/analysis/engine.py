"""
Orchestratore analisi — esegue tutti e 4 gli algoritmi e raccoglie le anomalie.
"""

import logging
from datetime import date

from src.database.db import get_conn, insert_anomalies, clear_anomalies_for_date
from src.analysis.spread import get_spread_anomalies
from src.analysis.rocket_feather import get_rocket_feather_anomalies
from src.analysis.cluster import get_cluster_anomalies
from src.analysis.event_spike import get_event_spike_anomalies

log = logging.getLogger(__name__)


def run_all_analyses(target_date: str | None = None,
                     days_back: int = 90) -> dict:
    """
    Esegue tutti gli algoritmi di anomaly detection e salva i risultati nel DB.

    Ritorna un dizionario con il conteggio delle anomalie per tipo.
    """
    run_date = target_date or date.today().isoformat()
    log.info("═══ INIZIO ANALISI ANOMALIE (%s) ═══", run_date)

    # Pulisci anomalie precedenti per questa data
    with get_conn() as conn:
        clear_anomalies_for_date(conn, run_date)

    all_anomalies = []
    counts = {}

    # 1. Spread Analysis
    log.info("── Algoritmo 1: Spread Analysis ──")
    try:
        spread = get_spread_anomalies(run_date)
        all_anomalies.extend(spread)
        counts["spread"] = len(spread)
        log.info("Spread: %d anomalie", len(spread))
    except Exception as e:
        log.error("Errore spread analysis: %s", e)
        counts["spread"] = -1

    # 2. Rocket & Feather
    log.info("── Algoritmo 2: Rocket & Feather ──")
    try:
        rf = get_rocket_feather_anomalies(days_back)
        all_anomalies.extend(rf)
        counts["rocket_feather"] = len(rf)
        log.info("Rocket & Feather: %d anomalie", len(rf))
    except Exception as e:
        log.error("Errore rocket & feather: %s", e)
        counts["rocket_feather"] = -1

    # 3. Cluster Pricing (Cartello)
    log.info("── Algoritmo 3: Cluster Pricing ──")
    try:
        cl = get_cluster_anomalies(days_back)
        all_anomalies.extend(cl)
        counts["cluster_cartello"] = len(cl)
        log.info("Cluster: %d anomalie", len(cl))
    except Exception as e:
        log.error("Errore cluster analysis: %s", e)
        counts["cluster_cartello"] = -1

    # 4. Event Spike
    log.info("── Algoritmo 4: Event Spike ──")
    try:
        ev = get_event_spike_anomalies(days_back)
        all_anomalies.extend(ev)
        counts["event_spike"] = len(ev)
        log.info("Event Spike: %d anomalie", len(ev))
    except Exception as e:
        log.error("Errore event spike analysis: %s", e)
        counts["event_spike"] = -1

    # Salva tutto nel DB
    if all_anomalies:
        with get_conn() as conn:
            insert_anomalies(conn, all_anomalies)

    total = sum(v for v in counts.values() if v > 0)
    log.info("═══ FINE ANALISI: %d anomalie totali ═══", total)
    counts["total"] = total
    return counts
