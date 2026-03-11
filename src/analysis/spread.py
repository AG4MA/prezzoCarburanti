"""
ALGORITMO 1 — Spread Analysis (con margine di raffinazione DINAMICO)

Calcola lo spread tra prezzo alla pompa (netto accise e IVA)
e il prezzo teorico basato sul Brent + crack spread reale + tasse.

IMPORTANTE: Il margine di raffinazione NON è fisso. Durante crisi geopolitiche
(guerre, sanzioni, crisi Mar Rosso) il crack spread può triplicare, e quello
è un rialzo LEGITTIMO. Il sistema usa il crack spread reale quando disponibile,
altrimenti cade su un valore fisso di fallback.

Identifica distributori/aree dove lo spread è statisticamente anomalo
(z-score > soglia rispetto alla media nazionale/regionale).
"""

import logging
from datetime import date

import numpy as np
import pandas as pd

from config import (
    ACCISE, IVA, REFINING_MARGIN_DEFAULT, DISTRIBUTION_MARGIN,
    BARREL_LITERS, ZSCORE_THRESHOLD, SPREAD_ALERT_EUR,
)
from src.database.db import query_df

log = logging.getLogger(__name__)

# Cache del margine dinamico (per evitare fetch multipli in una run)
_dynamic_margin_cache: dict[str, float | None] = {}


def _get_dynamic_refining_margin(fuel_type: str) -> float:
    """
    Tenta di ottenere il margine di raffinazione reale dal crack spread.
    Se non disponibile, usa il default fisso.
    """
    if fuel_type in _dynamic_margin_cache:
        val = _dynamic_margin_cache[fuel_type]
        if val is not None:
            return val
        return REFINING_MARGIN_DEFAULT

    try:
        from src.ingestion.crack_spread import get_current_refining_margin
        margin = get_current_refining_margin(fuel_type)
        _dynamic_margin_cache[fuel_type] = margin
        if margin is not None:
            log.info("Margine raffinazione DINAMICO %s: %.4f EUR/L", fuel_type, margin)
            return margin
    except Exception as e:
        log.debug("Crack spread non disponibile: %s — uso fallback", e)
        _dynamic_margin_cache[fuel_type] = None

    log.info("Margine raffinazione FISSO (fallback) %s: %.4f EUR/L",
             fuel_type, REFINING_MARGIN_DEFAULT)
    return REFINING_MARGIN_DEFAULT


def calc_theoretical_price(brent_usd: float, eur_usd: float,
                           fuel_type: str = "benzina",
                           refining_margin: float | None = None) -> float:
    """
    Calcola il prezzo teorico alla pompa partendo dal Brent.

    Se refining_margin è None, usa il crack spread reale (se disponibile)
    o il valore di default.

    Formula:
        costo_materia_prima = (brent_usd / 159) / eur_usd
        prezzo_industriale = costo_materia_prima + margine_raffinazione + margine_distribuzione
        prezzo_con_accisa = prezzo_industriale + accisa
        prezzo_finale = prezzo_con_accisa * (1 + IVA)
    """
    if refining_margin is None:
        refining_margin = _get_dynamic_refining_margin(fuel_type)

    brent_eur_per_liter = (brent_usd / BARREL_LITERS) / eur_usd
    accisa = ACCISE.get(fuel_type, ACCISE["benzina"])
    prezzo_industriale = brent_eur_per_liter + refining_margin + DISTRIBUTION_MARGIN
    prezzo_con_accisa = prezzo_industriale + accisa
    prezzo_finale = prezzo_con_accisa * (1 + IVA)
    return round(prezzo_finale, 4)


def analyze_spread(target_date: str | None = None) -> pd.DataFrame:
    """
    Per ogni stazione, calcola lo spread tra prezzo effettivo e prezzo teorico.

    Ritorna un DataFrame con colonne:
        id_impianto, bandiera, provincia, carburante, prezzo, prezzo_teorico,
        delta, z_score, is_anomaly
    """
    d = target_date or date.today().isoformat()

    # Prendi l'ultimo prezzo Brent e tasso di cambio disponibili
    brent_row = query_df("""
        SELECT price_usd FROM brent_prices
        WHERE date <= ? ORDER BY date DESC LIMIT 1
    """, [d])
    fx_row = query_df("""
        SELECT eur_usd FROM exchange_rates
        WHERE date <= ? ORDER BY date DESC LIMIT 1
    """, [d])

    if brent_row.empty or fx_row.empty:
        log.warning("Dati Brent o cambio mancanti per %s", d)
        return pd.DataFrame()

    brent_usd = float(brent_row.iloc[0]["price_usd"])
    eur_usd = float(fx_row.iloc[0]["eur_usd"])

    log.info("Spread analysis: Brent=%.2f USD, EUR/USD=%.4f", brent_usd, eur_usd)

    # Prendi prezzi alla pompa per la data
    prices_df = query_df("""
        SELECT p.id_impianto, s.bandiera, s.provincia, s.comune,
               p.carburante, p.prezzo, p.is_self
        FROM prices p
        JOIN stations s ON p.id_impianto = s.id_impianto
        WHERE p.data_comunicazione = ?
          AND p.carburante IN ('benzina', 'gasolio')
          AND p.is_self = 1
    """, [d])

    if prices_df.empty:
        log.warning("Nessun prezzo trovato per %s", d)
        return pd.DataFrame()

    # Calcola prezzo teorico per tipo carburante
    results = []
    for fuel in ["benzina", "gasolio"]:
        mask = prices_df["carburante"] == fuel
        subset = prices_df[mask].copy()
        if subset.empty:
            continue

        theo = calc_theoretical_price(brent_usd, eur_usd, fuel)
        log.info("Prezzo teorico %s: %.4f EUR/L", fuel, theo)

        subset["prezzo_teorico"] = theo
        subset["delta"] = subset["prezzo"] - theo

        # Z-score nazionale: confronta ogni distributore con la media nazionale
        # Questo è robusto anche in caso di crisi: se TUTTI i prezzi salgono
        # legittimamente, la media sale e gli z-score restano bassi.
        # Solo gli outlier (chi carica PIÙ degli altri) vengono flaggati.
        mean_delta = subset["delta"].mean()
        std_delta = subset["delta"].std()
        if std_delta > 0:
            subset["z_score"] = (subset["delta"] - mean_delta) / std_delta
        else:
            subset["z_score"] = 0.0

        # Anomalia = z-score sopra soglia (confronto RELATIVO con la media nazionale).
        # NON usiamo delta assoluto come criterio primario perché il prezzo teorico
        # non include il margine del gestore (~5-10 cent) e quindi il delta è quasi
        # sempre positivo. Lo z-score invece identifica chi carica MOLTO PIÙ degli altri.
        # Il delta > soglia rispetto alla MEDIA (non allo zero) serve come filtro aggiuntivo.
        subset["is_anomaly"] = (
            (subset["z_score"] > ZSCORE_THRESHOLD) &
            (subset["delta"] > mean_delta + SPREAD_ALERT_EUR)
        )
        results.append(subset)

    if not results:
        return pd.DataFrame()

    df = pd.concat(results, ignore_index=True)
    n_anomalies = df["is_anomaly"].sum()
    log.info("Spread analysis %s: %d prezzi analizzati, %d anomalie", d, len(df), n_anomalies)
    return df


def get_spread_anomalies(target_date: str | None = None) -> list[dict]:
    """Ritorna lista di anomalie in formato pronto per insert nel DB."""
    # Reset cache per questa run
    _dynamic_margin_cache.clear()

    d = target_date or date.today().isoformat()
    df = analyze_spread(d)
    if df.empty:
        return []

    anomalies = []
    for _, row in df[df["is_anomaly"]].iterrows():
        anomalies.append({
            "run_date": d,
            "id_impianto": int(row["id_impianto"]),
            "tipo_anomalia": "spread",
            "carburante": row["carburante"],
            "prezzo_praticato": round(float(row["prezzo"]), 4),
            "prezzo_atteso": round(float(row["prezzo_teorico"]), 4),
            "delta": round(float(row["delta"]), 4),
            "z_score": round(float(row["z_score"]), 2),
            "provincia": row.get("provincia", ""),
            "bandiera": row.get("bandiera", ""),
            "dettagli": f"Spread {row['delta']:.3f} EUR (z={row['z_score']:.1f})",
        })
    return anomalies
