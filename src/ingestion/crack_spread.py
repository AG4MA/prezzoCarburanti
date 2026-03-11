"""
Fetch crack spread — margine di raffinazione DINAMICO.

Il crack spread è la differenza tra il prezzo del prodotto raffinato e il greggio.
È cruciale perché durante crisi (guerre, crisi Mar Rosso, etc.) il crack spread
può triplicare, e quello è un rialzo LEGITTIMO dei prezzi alla pompa.

Fonti:
- Heating Oil futures (HO=F) come proxy per ICE Gasoil (diesel europeo)
- RBOB Gasoline futures (RB=F) per la benzina
- Brent futures (BZ=F) per il greggio

Crack spread benzina = (RBOB * 42) - Brent  [in USD/barile]
Crack spread gasolio = (HO * 42) - Brent     [in USD/barile]
Poi convertiamo in EUR/litro.
"""

import logging
from datetime import date, timedelta

import yfinance as yf
import pandas as pd

from config import BRENT_TICKER, GASOIL_TICKER, RBOB_TICKER
from src.database.db import query_df

log = logging.getLogger(__name__)

# I futures RBOB e HO sono quotati in USD/gallone, 1 barile = 42 galloni
GALLONS_PER_BARREL = 42.0
LITERS_PER_GALLON = 3.78541


def fetch_crack_spreads(days_back: int = 365) -> pd.DataFrame:
    """
    Scarica Brent, RBOB e Heating Oil da yfinance e calcola i crack spread.

    Ritorna DataFrame con colonne:
        date, brent_usd, rbob_usd_gal, ho_usd_gal,
        crack_benzina_usd_bbl, crack_gasolio_usd_bbl,
        refining_margin_benzina_eur_l, refining_margin_gasolio_eur_l
    """
    start = (date.today() - timedelta(days=days_back)).isoformat()
    end = date.today().isoformat()

    log.info("Fetch crack spread da yfinance (%s → %s)", start, end)

    tickers = {
        "brent": BRENT_TICKER,
        "rbob": RBOB_TICKER,
        "ho": GASOIL_TICKER,
    }

    data = {}
    for name, ticker in tickers.items():
        try:
            t = yf.Ticker(ticker)
            hist = t.history(start=start, end=end)
            if not hist.empty:
                data[name] = hist["Close"].rename(name)
        except Exception as e:
            log.warning("Errore fetch %s (%s): %s", name, ticker, e)

    if "brent" not in data:
        log.warning("Nessun dato Brent disponibile per crack spread")
        return pd.DataFrame()

    # Unisci le serie
    df = pd.DataFrame(data)
    df.index = df.index.strftime("%Y-%m-%d")
    df.index.name = "date"

    # Calcola crack spread in USD/barile
    if "rbob" in df.columns:
        df["crack_benzina_usd_bbl"] = (df["rbob"] * GALLONS_PER_BARREL) - df["brent"]
    if "ho" in df.columns:
        df["crack_gasolio_usd_bbl"] = (df["ho"] * GALLONS_PER_BARREL) - df["brent"]

    # Converti in EUR/litro (serve il cambio EUR/USD)
    fx = query_df("""
        SELECT date, eur_usd FROM exchange_rates ORDER BY date
    """)
    if not fx.empty:
        fx = fx.set_index("date")
        df = df.join(fx)
        df["eur_usd"] = df["eur_usd"].ffill()  # forward fill weekends

        if "crack_benzina_usd_bbl" in df.columns:
            # USD/barile → EUR/litro: (USD/bbl) / (barile_litri) / (EUR/USD)
            df["margin_benzina_eur_l"] = (
                df["crack_benzina_usd_bbl"] / (GALLONS_PER_BARREL * LITERS_PER_GALLON) / df["eur_usd"]
            )
        if "crack_gasolio_usd_bbl" in df.columns:
            df["margin_gasolio_eur_l"] = (
                df["crack_gasolio_usd_bbl"] / (GALLONS_PER_BARREL * LITERS_PER_GALLON) / df["eur_usd"]
            )

    log.info("Calcolati crack spread per %d giorni", len(df))
    return df.reset_index()


def get_current_refining_margin(fuel_type: str = "benzina") -> float | None:
    """
    Ritorna l'ultimo margine di raffinazione reale disponibile (EUR/litro).
    Se non disponibile, ritorna None (e il chiamante userà il default fisso).
    """
    df = fetch_crack_spreads(days_back=30)
    if df.empty:
        return None

    col = f"margin_{fuel_type}_eur_l"
    if col not in df.columns:
        return None

    last_valid = df[col].dropna()
    if last_valid.empty:
        return None

    margin = float(last_valid.iloc[-1])
    log.info("Margine raffinazione reale %s: %.4f EUR/L", fuel_type, margin)
    return margin
