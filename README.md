# AssoPrezzi — Fuel Price Speculation Detector

Sistema automatico di rilevamento anomalie sui prezzi dei carburanti in Italia.

Incrocia i dati open data del MIMIT (Osservaprezzi Carburanti) con le quotazioni
internazionali del Brent per identificare distributori e aree con prezzi
ingiustificati dai fondamentali di mercato.

## Algoritmi implementati

| # | Algoritmo | Cosa rileva |
|---|-----------|-------------|
| 1 | **Spread Analysis** | Distributori con prezzo > prezzo teorico (Brent + margini + tasse) |
| 2 | **Rocket & Feather** | Asimmetria: i prezzi salgono subito ma scendono lentamente |
| 3 | **Cluster Pricing** | Distributori vicini di brand diversi che muovono i prezzi insieme (sospetto cartello) |
| 4 | **Event Spike** | Rialzi alla pompa senza corrispondente rialzo del Brent |

## Setup

```bash
# 1. Clona e entra nella directory
cd assoPrezzi

# 2. Crea ambiente virtuale
python -m venv .venv
source .venv/bin/activate  # Linux/Mac
# oppure: .venv\Scripts\activate  # Windows

# 3. Installa dipendenze
pip install -r requirements.txt

# 4. (Opzionale) Configura FRED API key per Brent di fallback
cp .env.example .env
# Modifica .env con la tua API key FRED
```

## Uso

### Esecuzione completa (download + analisi + report)
```bash
python run_daily.py
```

### Opzioni
```bash
# Analisi per una data specifica
python run_daily.py --date 2026-03-01

# Storico esteso (180 giorni invece di 90)
python run_daily.py --days-back 180

# Solo analisi senza ri-scaricare i dati
python run_daily.py --skip-download

# Solo ingestion + analisi senza report
python run_daily.py --skip-report
```

### Output
- `data/assoprezzi.db` — Database SQLite con tutti i dati e le anomalie
- `data/reports/report_anomalie_YYYY-MM-DD.docx` — Report DOCX professionale
- `data/reports/anomalie_YYYY-MM-DD.csv` — CSV con tutte le anomalie
- `data/reports/charts/` — Grafici PNG

## Esecuzione automatica (cronjob)

```bash
# Esegui ogni giorno alle 9:00 (dopo pubblicazione MIMIT delle 8:00)
0 9 * * * cd /path/to/assoPrezzi && /path/to/.venv/bin/python run_daily.py >> /var/log/assoprezzi.log 2>&1
```

Su Windows (Task Scheduler):
```
Programma: C:\path\to\.venv\Scripts\python.exe
Argomenti: run_daily.py
Directory: C:\projects\assoPrezzi
```

## Fonti dati

| Fonte | URL | Frequenza |
|-------|-----|-----------|
| MIMIT Prezzi | mimit.gov.it/open-data | Giornaliera |
| MIMIT Anagrafica | mimit.gov.it/open-data | Giornaliera |
| Brent Crude | Yahoo Finance (BZ=F) | Giornaliera |
| EUR/USD | BCE (ECB) | Giornaliera |

## Struttura progetto

```
assoPrezzi/
├── config.py                  # Configurazione centrale
├── run_daily.py               # Entry point — pipeline giornaliera
├── requirements.txt
├── .env.example
├── src/
│   ├── ingestion/
│   │   ├── mimit.py           # Download CSV MIMIT
│   │   ├── brent.py           # Quotazioni Brent (yfinance/FRED)
│   │   └── exchange_rate.py   # Tasso EUR/USD (BCE)
│   ├── database/
│   │   ├── schema.py          # DDL SQLite
│   │   └── db.py              # Connection manager + query helper
│   ├── analysis/
│   │   ├── spread.py          # Algoritmo 1: Spread Analysis
│   │   ├── rocket_feather.py  # Algoritmo 2: Rocket & Feather
│   │   ├── cluster.py         # Algoritmo 3: Cluster Pricing
│   │   ├── event_spike.py     # Algoritmo 4: Event Spike
│   │   └── engine.py          # Orchestratore analisi
│   └── reporting/
│       ├── charts.py          # Grafici matplotlib
│       └── report.py          # Generatore report DOCX
└── data/
    ├── assoprezzi.db          # Database SQLite
    ├── raw/                   # CSV scaricati (archiviati per data)
    └── reports/               # Report generati
```

## Destinatari dei report

I report sono formulati per essere utilizzabili da:
- **AGCM** — evidenze di possibili cartelli (Algoritmo 3)
- **Garante Prezzi (MIMIT)** — spread anomali e asimmetrie
- **Guardia di Finanza** — distributori specifici con anomalie
- **Associazioni consumatori** — impatto economico sui consumatori

## Licenza

I dati MIMIT sono rilasciati sotto licenza IODL 2.0 (Italian Open Data License).
"# prezzoCarburanti" 
