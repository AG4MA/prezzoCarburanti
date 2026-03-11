#!/usr/bin/env python3
"""
AssoPrezzi — Pipeline giornaliera completa.

Esegue in sequenza:
  1. Inizializzazione database
  2. Ingestion dati (MIMIT, Brent, EUR/USD)
  3. Analisi anomalie (4 algoritmi)
  4. Generazione report DOCX + CSV

Uso:
  python run_daily.py                  # Esegue tutto per oggi
  python run_daily.py --date 2026-03-01  # Analisi per data specifica
  python run_daily.py --days-back 180   # Storico analisi esteso
  python run_daily.py --skip-download    # Solo analisi (dati già scaricati)
"""

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

# Aggiungi la directory root al path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import REPORTS_DIR
from src.database.db import init_db
from src.ingestion.mimit import ingest_mimit
from src.ingestion.brent import ingest_brent
from src.ingestion.exchange_rate import ingest_exchange_rates
from src.analysis.engine import run_all_analyses
from src.reporting.report import generate_report

log = logging.getLogger("assoprezzi")


def main():
    parser = argparse.ArgumentParser(
        description="AssoPrezzi — Fuel Price Speculation Detector"
    )
    parser.add_argument(
        "--date", type=str, default=None,
        help="Data di analisi (YYYY-MM-DD). Default: oggi."
    )
    parser.add_argument(
        "--days-back", type=int, default=90,
        help="Giorni di storico per analisi temporali. Default: 90."
    )
    parser.add_argument(
        "--skip-download", action="store_true",
        help="Salta il download dati (usa quelli già nel DB)."
    )
    parser.add_argument(
        "--skip-report", action="store_true",
        help="Salta la generazione del report DOCX."
    )
    args = parser.parse_args()

    target_date = args.date or date.today().isoformat()

    log.info("╔══════════════════════════════════════════════════╗")
    log.info("║   AssoPrezzi — Fuel Price Speculation Detector   ║")
    log.info("╚══════════════════════════════════════════════════╝")
    log.info("Data analisi: %s | Storico: %d giorni", target_date, args.days_back)

    # ── Step 1: Database ─────────────────────────────────────────────────
    log.info("Step 1/4: Inizializzazione database...")
    init_db()

    # ── Step 2: Ingestion ────────────────────────────────────────────────
    if not args.skip_download:
        log.info("Step 2/4: Download e ingestion dati...")
        try:
            ingest_mimit(date.fromisoformat(target_date))
        except Exception as e:
            log.error("Errore ingestion MIMIT: %s", e)

        try:
            ingest_brent(days_back=args.days_back)
        except Exception as e:
            log.error("Errore ingestion Brent: %s", e)

        try:
            ingest_exchange_rates()
        except Exception as e:
            log.error("Errore ingestion tassi di cambio: %s", e)
    else:
        log.info("Step 2/4: Download saltato (--skip-download)")

    # ── Step 3: Analisi ──────────────────────────────────────────────────
    log.info("Step 3/4: Esecuzione analisi anomalie...")
    counts = run_all_analyses(target_date, args.days_back)

    # ── Step 4: Report ───────────────────────────────────────────────────
    if not args.skip_report:
        log.info("Step 4/4: Generazione report...")
        try:
            report_path = generate_report(target_date, counts, args.days_back)
            log.info("Report generato: %s", report_path)
        except Exception as e:
            log.error("Errore generazione report: %s", e)
    else:
        log.info("Step 4/4: Report saltato (--skip-report)")

    # ── Riepilogo ────────────────────────────────────────────────────────
    log.info("╔══════════════════════════════════════════════════╗")
    log.info("║              ESECUZIONE COMPLETATA               ║")
    log.info("╠══════════════════════════════════════════════════╣")
    for tipo, n in counts.items():
        if tipo != "total":
            status = f"{n} anomalie" if n >= 0 else "ERRORE"
            log.info("║  %-25s %15s    ║", tipo, status)
    log.info("╠══════════════════════════════════════════════════╣")
    log.info("║  TOTALE ANOMALIE: %-30s║", counts.get("total", 0))
    log.info("╚══════════════════════════════════════════════════╝")
    log.info("Report in: %s", REPORTS_DIR)


if __name__ == "__main__":
    main()
