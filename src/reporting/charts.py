"""
Generazione grafici matplotlib per il report.

Ogni funzione salva un PNG nella directory charts/ e ritorna il path.
"""

import logging
from datetime import date, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # backend non-interattivo
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd

from config import CHARTS_DIR
from src.database.db import query_df

log = logging.getLogger(__name__)

plt.rcParams.update({
    "figure.figsize": (12, 6),
    "figure.dpi": 150,
    "font.size": 10,
    "axes.grid": True,
    "grid.alpha": 0.3,
})


def plot_spread_timeline(days_back: int = 90) -> Path | None:
    """
    Grafico 1: Spread medio nazionale nel tempo vs prezzo Brent.
    Due assi Y: spread in EUR (sx), Brent USD/barile (dx).
    """
    start = (date.today() - timedelta(days=days_back)).isoformat()

    pump = query_df("""
        SELECT p.data_comunicazione as date, p.carburante,
               AVG(p.prezzo) as avg_price
        FROM prices p
        WHERE p.data_comunicazione >= ?
          AND p.carburante IN ('benzina', 'gasolio')
          AND p.is_self = 1
        GROUP BY p.data_comunicazione, p.carburante
        ORDER BY p.data_comunicazione
    """, [start])

    brent = query_df("""
        SELECT date, price_usd FROM brent_prices
        WHERE date >= ? ORDER BY date
    """, [start])

    if pump.empty or brent.empty:
        log.warning("Dati insufficienti per grafico spread timeline")
        return None

    fig, ax1 = plt.subplots()

    # Benzina
    benz = pump[pump["carburante"] == "benzina"].set_index("date")
    if not benz.empty:
        dates_b = pd.to_datetime(benz.index)
        ax1.plot(dates_b, benz["avg_price"], label="Benzina self", color="#e74c3c", linewidth=1.5)

    # Gasolio
    gas = pump[pump["carburante"] == "gasolio"].set_index("date")
    if not gas.empty:
        dates_g = pd.to_datetime(gas.index)
        ax1.plot(dates_g, gas["avg_price"], label="Gasolio self", color="#3498db", linewidth=1.5)

    ax1.set_ylabel("Prezzo medio pompa (EUR/L)")
    ax1.set_xlabel("")
    ax1.legend(loc="upper left")

    # Brent su asse destro
    ax2 = ax1.twinx()
    brent_dates = pd.to_datetime(brent["date"])
    ax2.plot(brent_dates, brent["price_usd"], label="Brent (USD/bbl)",
             color="#2ecc71", linewidth=1.5, linestyle="--", alpha=0.7)
    ax2.set_ylabel("Brent (USD/barile)")
    ax2.legend(loc="upper right")

    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    ax1.xaxis.set_major_locator(mdates.WeekdayLocator(interval=2))
    fig.autofmt_xdate()

    plt.title("Prezzi alla pompa vs Brent Crude Oil")
    plt.tight_layout()
    path = CHARTS_DIR / "spread_timeline.png"
    fig.savefig(path)
    plt.close(fig)
    log.info("Grafico salvato: %s", path)
    return path


def plot_anomaly_by_province(run_date: str | None = None) -> Path | None:
    """
    Grafico 2: Distribuzione anomalie per provincia (top 20).
    """
    d = run_date or date.today().isoformat()

    df = query_df("""
        SELECT provincia, COUNT(*) as n_anomalies
        FROM anomalies
        WHERE run_date = ? AND provincia IS NOT NULL AND provincia != ''
        GROUP BY provincia
        ORDER BY n_anomalies DESC
        LIMIT 20
    """, [d])

    if df.empty:
        log.warning("Nessuna anomalia provinciale per il grafico")
        return None

    fig, ax = plt.subplots(figsize=(12, 8))
    colors = plt.cm.Reds(np.linspace(0.4, 0.9, len(df)))
    bars = ax.barh(df["provincia"], df["n_anomalies"], color=colors)
    ax.set_xlabel("Numero anomalie")
    ax.set_title(f"Top 20 province per anomalie rilevate ({d})")
    ax.invert_yaxis()

    for bar, val in zip(bars, df["n_anomalies"]):
        ax.text(bar.get_width() + 0.5, bar.get_y() + bar.get_height() / 2,
                str(int(val)), va="center", fontsize=9)

    plt.tight_layout()
    path = CHARTS_DIR / "anomalies_province.png"
    fig.savefig(path)
    plt.close(fig)
    log.info("Grafico salvato: %s", path)
    return path


def plot_price_vs_brent_scatter(days_back: int = 90) -> Path | None:
    """
    Grafico 3: Scatter plot prezzo pompa vs prezzo Brent con regressione.
    """
    start = (date.today() - timedelta(days=days_back)).isoformat()

    pump = query_df("""
        SELECT p.data_comunicazione as date, AVG(p.prezzo) as avg_price
        FROM prices p
        WHERE p.data_comunicazione >= ?
          AND p.carburante = 'benzina' AND p.is_self = 1
        GROUP BY p.data_comunicazione
    """, [start])

    brent = query_df("""
        SELECT date, price_usd FROM brent_prices
        WHERE date >= ?
    """, [start])

    if pump.empty or brent.empty:
        return None

    merged = pump.merge(brent, on="date")
    if len(merged) < 5:
        return None

    fig, ax = plt.subplots()
    ax.scatter(merged["price_usd"], merged["avg_price"],
               alpha=0.6, color="#3498db", s=30)

    # Regressione lineare
    z = np.polyfit(merged["price_usd"], merged["avg_price"], 1)
    p = np.poly1d(z)
    x_line = np.linspace(merged["price_usd"].min(), merged["price_usd"].max(), 100)
    ax.plot(x_line, p(x_line), "r--", alpha=0.8, label=f"y = {z[0]:.4f}x + {z[1]:.3f}")

    ax.set_xlabel("Brent (USD/barile)")
    ax.set_ylabel("Benzina media Italia (EUR/L)")
    ax.set_title("Correlazione Prezzo Pompa vs Brent")
    ax.legend()
    plt.tight_layout()

    path = CHARTS_DIR / "price_vs_brent.png"
    fig.savefig(path)
    plt.close(fig)
    log.info("Grafico salvato: %s", path)
    return path


def plot_anomalies_by_type(run_date: str | None = None) -> Path | None:
    """
    Grafico 4: Distribuzione anomalie per tipo (pie chart).
    """
    d = run_date or date.today().isoformat()

    df = query_df("""
        SELECT tipo_anomalia, COUNT(*) as n
        FROM anomalies WHERE run_date = ?
        GROUP BY tipo_anomalia
    """, [d])

    if df.empty:
        return None

    labels_map = {
        "spread": "Spread anomalo",
        "rocket_feather": "Rocket & Feather",
        "cluster_cartello": "Sospetto cartello",
        "event_spike_no_brent": "Spike senza Brent",
        "event_spike_sproporzionato": "Spike sproporzionato",
        "event_spike_provinciale": "Spike provinciale",
    }
    df["label"] = df["tipo_anomalia"].map(labels_map).fillna(df["tipo_anomalia"])
    colors = ["#e74c3c", "#f39c12", "#9b59b6", "#3498db", "#1abc9c", "#95a5a6"]

    fig, ax = plt.subplots(figsize=(8, 8))
    ax.pie(df["n"], labels=df["label"], autopct="%1.1f%%",
           colors=colors[:len(df)], startangle=140)
    ax.set_title(f"Distribuzione anomalie per tipo ({d})")
    plt.tight_layout()

    path = CHARTS_DIR / "anomalies_by_type.png"
    fig.savefig(path)
    plt.close(fig)
    log.info("Grafico salvato: %s", path)
    return path


def generate_all_charts(run_date: str | None = None,
                        days_back: int = 90) -> dict[str, Path | None]:
    """Genera tutti i grafici e ritorna i path."""
    log.info("Generazione grafici...")
    return {
        "spread_timeline": plot_spread_timeline(days_back),
        "anomaly_province": plot_anomaly_by_province(run_date),
        "price_vs_brent": plot_price_vs_brent_scatter(days_back),
        "anomalies_by_type": plot_anomalies_by_type(run_date),
    }
