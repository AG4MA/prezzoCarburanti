"""Gestore connessione SQLite e helper per query/insert."""

import sqlite3
import logging
from contextlib import contextmanager

import pandas as pd

from config import DB_PATH
from src.database.schema import SCHEMA_SQL

log = logging.getLogger(__name__)


def init_db():
    """Crea database e tabelle se non esistono."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with get_conn() as conn:
        conn.executescript(SCHEMA_SQL)
    log.info("Database inizializzato: %s", DB_PATH)


@contextmanager
def get_conn():
    """Context manager per connessione SQLite."""
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Inserimento dati ─────────────────────────────────────────────────────

def upsert_stations(conn, stations: list[dict]):
    conn.executemany("""
        INSERT INTO stations
            (id_impianto, gestore, bandiera, tipo_impianto, nome,
             indirizzo, comune, provincia, latitudine, longitudine, updated_at)
        VALUES
            (:id_impianto, :gestore, :bandiera, :tipo_impianto, :nome,
             :indirizzo, :comune, :provincia, :latitudine, :longitudine, datetime('now'))
        ON CONFLICT(id_impianto) DO UPDATE SET
            gestore=excluded.gestore, bandiera=excluded.bandiera,
            tipo_impianto=excluded.tipo_impianto, nome=excluded.nome,
            indirizzo=excluded.indirizzo, comune=excluded.comune,
            provincia=excluded.provincia, latitudine=excluded.latitudine,
            longitudine=excluded.longitudine, updated_at=datetime('now')
    """, stations)
    log.info("Upsert %d stazioni", len(stations))


def insert_prices(conn, prices: list[dict]):
    # Disabilita FK: i dati MIMIT non sono sempre consistenti
    # (alcuni prezzi riferiscono stazioni assenti dall'anagrafica)
    conn.execute("PRAGMA foreign_keys=OFF")
    conn.executemany("""
        INSERT OR IGNORE INTO prices
            (id_impianto, carburante, prezzo, is_self, data_comunicazione)
        VALUES
            (:id_impianto, :carburante, :prezzo, :is_self, :data_comunicazione)
    """, prices)
    conn.execute("PRAGMA foreign_keys=ON")
    log.info("Inseriti %d record prezzi (duplicati ignorati)", len(prices))


def upsert_brent(conn, records: list[dict]):
    conn.executemany("""
        INSERT INTO brent_prices (date, price_usd, source)
        VALUES (:date, :price_usd, :source)
        ON CONFLICT(date) DO UPDATE SET price_usd=excluded.price_usd
    """, records)
    log.info("Upsert %d quotazioni Brent", len(records))


def upsert_exchange_rates(conn, records: list[dict]):
    conn.executemany("""
        INSERT INTO exchange_rates (date, eur_usd)
        VALUES (:date, :eur_usd)
        ON CONFLICT(date) DO UPDATE SET eur_usd=excluded.eur_usd
    """, records)
    log.info("Upsert %d tassi di cambio", len(records))


def insert_anomalies(conn, anomalies: list[dict]):
    conn.executemany("""
        INSERT INTO anomalies
            (run_date, id_impianto, tipo_anomalia, carburante, prezzo_praticato,
             prezzo_atteso, delta, z_score, provincia, bandiera, dettagli)
        VALUES
            (:run_date, :id_impianto, :tipo_anomalia, :carburante, :prezzo_praticato,
             :prezzo_atteso, :delta, :z_score, :provincia, :bandiera, :dettagli)
    """, anomalies)
    log.info("Inserite %d anomalie", len(anomalies))


def clear_anomalies_for_date(conn, run_date: str):
    conn.execute("DELETE FROM anomalies WHERE run_date = ?", (run_date,))


# ── Query helper ─────────────────────────────────────────────────────────

def query_df(sql: str, params=None, conn=None) -> pd.DataFrame:
    """Esegue query SQL e ritorna un DataFrame pandas."""
    def _exec(c):
        return pd.read_sql_query(sql, c, params=params or [])

    if conn is not None:
        return _exec(conn)
    with get_conn() as c:
        # per query read-only serve una connessione diversa
        c2 = sqlite3.connect(str(DB_PATH), timeout=30)
        try:
            return pd.read_sql_query(sql, c2, params=params or [])
        finally:
            c2.close()


def get_latest_date(conn, table: str, date_col: str = "date") -> str | None:
    """Ritorna la data più recente in una tabella."""
    row = conn.execute(
        f"SELECT MAX({date_col}) as d FROM {table}"
    ).fetchone()
    return row["d"] if row else None
