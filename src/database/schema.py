"""DDL per il database SQLite di AssoPrezzi."""

SCHEMA_SQL = """
-- Anagrafica impianti di distribuzione carburanti
CREATE TABLE IF NOT EXISTS stations (
    id_impianto  INTEGER PRIMARY KEY,
    gestore      TEXT,
    bandiera     TEXT,
    tipo_impianto TEXT,          -- stradale / autostradale
    nome         TEXT,
    indirizzo    TEXT,
    comune       TEXT,
    provincia    TEXT,
    latitudine   REAL,
    longitudine  REAL,
    updated_at   TEXT DEFAULT (datetime('now'))
);

-- Prezzi praticati giornalieri
CREATE TABLE IF NOT EXISTS prices (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    id_impianto        INTEGER NOT NULL,
    carburante         TEXT    NOT NULL,
    prezzo             REAL    NOT NULL,
    is_self            INTEGER,          -- 1 = self, 0 = servito
    data_comunicazione TEXT    NOT NULL,
    data_inserimento   TEXT DEFAULT (datetime('now')),
    FOREIGN KEY (id_impianto) REFERENCES stations(id_impianto)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_prices_unique
    ON prices(id_impianto, carburante, is_self, data_comunicazione);
CREATE INDEX IF NOT EXISTS idx_prices_date       ON prices(data_comunicazione);
CREATE INDEX IF NOT EXISTS idx_prices_carburante ON prices(carburante);

-- Quotazioni Brent (giornaliere, USD/barile)
CREATE TABLE IF NOT EXISTS brent_prices (
    date      TEXT PRIMARY KEY,
    price_usd REAL NOT NULL,
    source    TEXT
);

-- Tassi di cambio EUR/USD
CREATE TABLE IF NOT EXISTS exchange_rates (
    date    TEXT PRIMARY KEY,
    eur_usd REAL NOT NULL
);

-- Anomalie rilevate
CREATE TABLE IF NOT EXISTS anomalies (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    run_date         TEXT NOT NULL,
    id_impianto      INTEGER,
    tipo_anomalia    TEXT NOT NULL,
    carburante       TEXT,
    prezzo_praticato REAL,
    prezzo_atteso    REAL,
    delta            REAL,
    z_score          REAL,
    provincia        TEXT,
    bandiera         TEXT,
    dettagli         TEXT,
    FOREIGN KEY (id_impianto) REFERENCES stations(id_impianto)
);
CREATE INDEX IF NOT EXISTS idx_anomalies_run  ON anomalies(run_date);
CREATE INDEX IF NOT EXISTS idx_anomalies_tipo ON anomalies(tipo_anomalia);

-- Indici aggiuntivi per query di analisi
CREATE INDEX IF NOT EXISTS idx_stations_prov    ON stations(provincia);
CREATE INDEX IF NOT EXISTS idx_stations_band    ON stations(bandiera);
"""
