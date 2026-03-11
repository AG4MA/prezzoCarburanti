"""Configurazione centrale — AssoPrezzi Fuel Price Speculation Detector."""

import os
import logging
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Paths ────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
DB_PATH = DATA_DIR / "assoprezzi.db"
REPORTS_DIR = DATA_DIR / "reports"
CHARTS_DIR = REPORTS_DIR / "charts"

for _d in [RAW_DIR / "mimit", RAW_DIR / "fred", RAW_DIR / "ecb", REPORTS_DIR, CHARTS_DIR]:
    _d.mkdir(parents=True, exist_ok=True)

# ── API Keys ─────────────────────────────────────────────────────────────
FRED_API_KEY = os.getenv("FRED_API_KEY", "")

# ── MIMIT Open Data ─────────────────────────────────────────────────────
MIMIT_PRICES_URL = "https://www.mimit.gov.it/images/exportCSV/prezzo_alle_8.csv"
MIMIT_REGISTRY_URL = "https://www.mimit.gov.it/images/exportCSV/anagrafica_impianti_attivi.csv"

# ── Brent / Oil ─────────────────────────────────────────────────────────
BRENT_TICKER = "BZ=F"       # Yahoo Finance ICE Brent futures
WTI_TICKER = "CL=F"         # Yahoo Finance WTI futures

# ── ECB Exchange Rates ──────────────────────────────────────────────────
ECB_DAILY_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
ECB_HIST_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.xml"

# ── EU Oil Bulletin (proxy Platts Mediterranean) ────────────────────────
# Weekly pre-tax refinery prices by country
OIL_BULLETIN_URL = "https://energy.ec.europa.eu/data-and-analysis/weekly-oil-bulletin_en"

# ── Italian Fuel Taxes (aggiornate 2024-2026) ───────────────────────────
ACCISE = {
    "benzina": 0.7284,     # EUR/L
    "gasolio": 0.6174,     # EUR/L
    "gpl":     0.1472,     # EUR/L (GPL auto)
    "metano":  0.0049,     # EUR/standard m³
}
IVA = 0.22  # 22%

# ── Margini per prezzo teorico (fallback se crack spread non disponibile) ─
REFINING_MARGIN_DEFAULT = 0.08   # EUR/L (media storica, usata come fallback)
DISTRIBUTION_MARGIN = 0.03      # EUR/L (trasporto + distribuzione)
BARREL_LITERS = 159.0

# ── Crack Spread (yfinance tickers per calcolo dinamico) ────────────────
GASOIL_TICKER = "HO=F"     # Heating Oil / ICE Gasoil proxy
RBOB_TICKER = "RB=F"       # RBOB Gasoline futures

# ── EU Oil Bulletin (riferimento più accurato del Brent+margine) ────────
# I prezzi pre-tasse dell'Oil Bulletin incorporano TUTTI i costi reali:
# greggio + raffinazione + trasporto + margine distribuzione
# Quindi sono il benchmark perfetto per confronto con i prezzi italiani

# ── Soglie Anomaly Detection ────────────────────────────────────────────
ZSCORE_THRESHOLD = 2.0          # z-score sopra il quale è anomalia
SPREAD_ALERT_EUR = 0.15         # 15 cent sopra prezzo teorico
ROCKET_FEATHER_RATIO = 1.5      # asimmetria salita/discesa
CLUSTER_EPS_KM = 5.0            # raggio DBSCAN in km
CLUSTER_MIN_SAMPLES = 3         # min stazioni per cluster
SPIKE_PCT_THRESHOLD = 3.0       # % variazione giornaliera = spike
SYNC_CORR_THRESHOLD = 0.85      # correlazione per sospetto cartello

# ── Logging ──────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
