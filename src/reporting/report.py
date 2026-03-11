"""
Generatore di report DOCX professionale per enti regolatori.

Sezioni:
1. Executive Summary
2. Metodologia
3. Risultati dettagliati (con grafici e tabelle)
4. Conclusioni e raccomandazioni
Appendice: export CSV anomalie
"""

import csv
import logging
from datetime import date, datetime
from pathlib import Path

from docx import Document
from docx.shared import Inches, Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

from config import (
    REPORTS_DIR, ACCISE, IVA, REFINING_MARGIN_DEFAULT, DISTRIBUTION_MARGIN,
    ZSCORE_THRESHOLD, SPREAD_ALERT_EUR, ROCKET_FEATHER_RATIO,
    CLUSTER_EPS_KM, CLUSTER_MIN_SAMPLES, SPIKE_PCT_THRESHOLD,
)
from src.database.db import query_df
from src.reporting.charts import generate_all_charts

log = logging.getLogger(__name__)


def _add_heading(doc: Document, text: str, level: int = 1):
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = RGBColor(0x1A, 0x1A, 0x2E)


def _add_para(doc: Document, text: str, bold: bool = False):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    run.font.size = Pt(10)
    return p


def _add_table(doc: Document, headers: list[str], rows: list[list],
               max_rows: int = 50):
    """Aggiunge una tabella formattata al documento."""
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Header
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = h
        for p in cell.paragraphs:
            for run in p.runs:
                run.bold = True
                run.font.size = Pt(8)

    # Righe
    for row_data in rows[:max_rows]:
        row = table.add_row()
        for i, val in enumerate(row_data):
            cell = row.cells[i]
            cell.text = str(val) if val is not None else ""
            for p in cell.paragraphs:
                for run in p.runs:
                    run.font.size = Pt(8)

    if len(rows) > max_rows:
        p = doc.add_paragraph(
            f"(Mostrate {max_rows} di {len(rows)} righe — vedi CSV allegato per dati completi)"
        )
        p.runs[0].font.size = Pt(8)
        p.runs[0].font.italic = True


def _section_executive_summary(doc: Document, run_date: str, counts: dict):
    """Sezione 1: Executive Summary."""
    _add_heading(doc, "1. Executive Summary")

    total = counts.get("total", 0)
    _add_para(doc, f"Periodo analizzato: {run_date}")
    _add_para(doc, f"Anomalie totali rilevate: {total}", bold=True)

    _add_para(doc, "Dettaglio per tipologia:")
    tipo_names = {
        "spread": "Spread anomalo (prezzo ingiustificato)",
        "rocket_feather": "Rocket & Feather (asimmetria rialzo/ribasso)",
        "cluster_cartello": "Sospetto cartello (pricing sincronizzato)",
        "event_spike": "Spike ingiustificati (senza corrispondenza Brent)",
    }
    for key, label in tipo_names.items():
        n = counts.get(key, 0)
        if n > 0:
            doc.add_paragraph(f"{label}: {n}", style="List Bullet")

    # Top 10 stazioni più anomale (spread)
    top10 = query_df("""
        SELECT a.id_impianto, s.bandiera, s.indirizzo, s.comune, s.provincia,
               a.carburante, a.prezzo_praticato, a.prezzo_atteso, a.delta, a.z_score
        FROM anomalies a
        JOIN stations s ON a.id_impianto = s.id_impianto
        WHERE a.run_date = ? AND a.tipo_anomalia = 'spread'
        ORDER BY a.z_score DESC
        LIMIT 10
    """, [run_date])

    if not top10.empty:
        _add_heading(doc, "Top 10 distributori con spread più anomalo", level=2)
        headers = ["ID", "Brand", "Comune", "Prov.", "Carb.",
                    "Prezzo", "Atteso", "Delta", "Z-Score"]
        rows = []
        for _, r in top10.iterrows():
            rows.append([
                r["id_impianto"], r["bandiera"], r["comune"], r["provincia"],
                r["carburante"],
                f"{r['prezzo_praticato']:.3f}" if r["prezzo_praticato"] else "",
                f"{r['prezzo_atteso']:.3f}" if r["prezzo_atteso"] else "",
                f"{r['delta']:.3f}" if r["delta"] else "",
                f"{r['z_score']:.1f}" if r["z_score"] else "",
            ])
        _add_table(doc, headers, rows)


def _section_methodology(doc: Document):
    """Sezione 2: Metodologia."""
    _add_heading(doc, "2. Metodologia")

    _add_para(doc, "Fonti dati:", bold=True)
    sources = [
        "Prezzi alla pompa: MIMIT Open Data (Osservaprezzi Carburanti) — aggiornamento giornaliero",
        "Quotazioni Brent Crude Oil: Yahoo Finance (ICE Brent Futures, BZ=F)",
        "Tasso di cambio EUR/USD: Banca Centrale Europea (BCE)",
        "Anagrafica impianti: MIMIT Open Data (IODL 2.0)",
    ]
    for s in sources:
        doc.add_paragraph(s, style="List Bullet")

    _add_heading(doc, "Algoritmo 1: Spread Analysis", level=2)
    _add_para(doc, (
        f"Calcola il prezzo teorico alla pompa partendo dalla quotazione Brent, "
        f"convertita in EUR/litro tramite il tasso BCE. Il margine di raffinazione "
        f"viene calcolato DINAMICAMENTE dal crack spread reale (differenza tra "
        f"futures del prodotto raffinato e greggio); se non disponibile, si usa "
        f"il fallback di {REFINING_MARGIN_DEFAULT} EUR/L. Questo approccio evita "
        f"falsi positivi durante crisi geopolitiche quando i costi di raffinazione "
        f"salgono legittimamente. Si aggiunge margine distribuzione "
        f"({DISTRIBUTION_MARGIN} EUR/L), accise (benzina: {ACCISE['benzina']} EUR/L, "
        f"gasolio: {ACCISE['gasolio']} EUR/L) e IVA ({int(IVA*100)}%). "
        f"I distributori con z-score > {ZSCORE_THRESHOLD} o delta > {SPREAD_ALERT_EUR} EUR "
        f"sono classificati come anomali. NOTA: lo z-score è calcolato rispetto alla "
        f"media nazionale dello stesso giorno, quindi è robusto anche in periodi di crisi."
    ))

    _add_heading(doc, "Algoritmo 2: Rocket & Feather Detector", level=2)
    _add_para(doc, (
        f"Misura l'asimmetria nella velocità di adeguamento dei prezzi: "
        f"confronta la velocità di trasmissione delle variazioni del Brent ai prezzi "
        f"alla pompa, separando periodi di rialzo e ribasso. Un rapporto "
        f"salita/discesa > {ROCKET_FEATHER_RATIO} indica effetto 'rocket & feather'. "
        f"L'analisi è segmentata per brand e per provincia."
    ))

    _add_heading(doc, "Algoritmo 3: Cluster Pricing Detector", level=2)
    _add_para(doc, (
        f"Identifica cluster spaziali di distributori (DBSCAN, raggio {CLUSTER_EPS_KM} km, "
        f"min. {CLUSTER_MIN_SAMPLES} stazioni) e verifica se i prezzi si muovono in modo "
        f"sincronizzato tra brand diversi — possibile indicatore di pratiche concertate."
    ))

    _add_heading(doc, "Algoritmo 4: Event-Based Spike Analysis", level=2)
    _add_para(doc, (
        f"Rileva spike di prezzo alla pompa (variazione giornaliera > {SPIKE_PCT_THRESHOLD}%) "
        f"e li confronta con le variazioni del Brent. Spike alla pompa senza "
        f"corrispondente spike sul mercato internazionale sono classificati come "
        f"ingiustificati."
    ))


def _section_results(doc: Document, run_date: str, charts: dict):
    """Sezione 3: Risultati dettagliati."""
    _add_heading(doc, "3. Risultati Dettagliati")

    # Grafico spread timeline
    if charts.get("spread_timeline"):
        _add_heading(doc, "Andamento prezzi pompa vs Brent", level=2)
        doc.add_picture(str(charts["spread_timeline"]), width=Inches(6))
        last_paragraph = doc.paragraphs[-1]
        last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Grafico scatter
    if charts.get("price_vs_brent"):
        _add_heading(doc, "Correlazione prezzo pompa — Brent", level=2)
        doc.add_picture(str(charts["price_vs_brent"]), width=Inches(5))
        last_paragraph = doc.paragraphs[-1]
        last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Distribuzione anomalie per tipo
    if charts.get("anomalies_by_type"):
        _add_heading(doc, "Distribuzione anomalie per tipologia", level=2)
        doc.add_picture(str(charts["anomalies_by_type"]), width=Inches(4.5))
        last_paragraph = doc.paragraphs[-1]
        last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Grafico province
    if charts.get("anomaly_province"):
        _add_heading(doc, "Distribuzione geografica anomalie", level=2)
        doc.add_picture(str(charts["anomaly_province"]), width=Inches(6))
        last_paragraph = doc.paragraphs[-1]
        last_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Tabella anomalie spread (top 50)
    _add_heading(doc, "Anomalie Spread — Dettaglio", level=2)
    spread_df = query_df("""
        SELECT a.id_impianto, s.bandiera, s.indirizzo, s.comune, s.provincia,
               a.carburante, a.prezzo_praticato, a.prezzo_atteso, a.delta, a.z_score
        FROM anomalies a
        JOIN stations s ON a.id_impianto = s.id_impianto
        WHERE a.run_date = ? AND a.tipo_anomalia = 'spread'
        ORDER BY a.z_score DESC
    """, [run_date])

    if not spread_df.empty:
        headers = ["ID", "Brand", "Comune", "Prov.", "Carb.",
                    "Prezzo", "Atteso", "Delta", "Z"]
        rows = []
        for _, r in spread_df.iterrows():
            rows.append([
                r["id_impianto"], r["bandiera"], r["comune"], r["provincia"],
                r["carburante"],
                f"{r['prezzo_praticato']:.3f}" if r["prezzo_praticato"] else "",
                f"{r['prezzo_atteso']:.3f}" if r["prezzo_atteso"] else "",
                f"{r['delta']:.3f}" if r["delta"] else "",
                f"{r['z_score']:.1f}" if r["z_score"] else "",
            ])
        _add_table(doc, headers, rows, max_rows=50)
    else:
        _add_para(doc, "Nessuna anomalia di spread rilevata.")

    # Rocket & Feather risultati
    _add_heading(doc, "Rocket & Feather — Segmenti anomali", level=2)
    rf_df = query_df("""
        SELECT tipo_anomalia, bandiera, provincia, carburante, z_score, dettagli
        FROM anomalies
        WHERE run_date = ? AND tipo_anomalia = 'rocket_feather'
        ORDER BY z_score DESC
    """, [run_date])

    if not rf_df.empty:
        headers = ["Brand/Provincia", "Carburante", "Rapporto", "Dettagli"]
        rows = []
        for _, r in rf_df.iterrows():
            seg = r["bandiera"] or r["provincia"] or ""
            rows.append([seg, r["carburante"], f"{r['z_score']:.2f}", r["dettagli"]])
        _add_table(doc, headers, rows, max_rows=30)

    # Cluster sospetti
    _add_heading(doc, "Cluster Pricing — Sospetti cartelli", level=2)
    cl_df = query_df("""
        SELECT DISTINCT provincia, dettagli
        FROM anomalies
        WHERE run_date = ? AND tipo_anomalia = 'cluster_cartello'
    """, [run_date])

    if not cl_df.empty:
        for _, r in cl_df.iterrows():
            doc.add_paragraph(f"{r['provincia']}: {r['dettagli']}", style="List Bullet")
    else:
        _add_para(doc, "Nessun cluster sospetto rilevato.")


def _section_conclusions(doc: Document, run_date: str, counts: dict):
    """Sezione 4: Conclusioni e raccomandazioni."""
    _add_heading(doc, "4. Conclusioni e Raccomandazioni")

    total = counts.get("total", 0)
    _add_para(doc, (
        f"L'analisi condotta sui dati del {run_date} ha evidenziato "
        f"{total} anomalie complessive nei prezzi dei carburanti praticati "
        f"sul territorio nazionale."
    ))

    if counts.get("spread", 0) > 0:
        _add_para(doc, "Spread anomali:", bold=True)
        _add_para(doc, (
            f"Sono stati identificati {counts['spread']} distributori con prezzi "
            f"significativamente superiori al prezzo teorico derivato dalle quotazioni "
            f"internazionali. Si raccomanda una verifica puntuale sui distributori "
            f"con z-score più elevato."
        ))

    if counts.get("rocket_feather", 0) > 0:
        _add_para(doc, "Asimmetria Rocket & Feather:", bold=True)
        _add_para(doc, (
            f"L'effetto 'rocket & feather' è stato rilevato in {counts['rocket_feather']} "
            f"segmenti (brand/province). I prezzi alla pompa salgono più rapidamente "
            f"di quanto scendano rispetto alle variazioni del Brent, a danno dei consumatori."
        ))

    if counts.get("cluster_cartello", 0) > 0:
        _add_para(doc, "Sospetti di pratiche concertate:", bold=True)
        _add_para(doc, (
            f"Sono stati identificati cluster geografici con {counts['cluster_cartello']} "
            f"stazioni che mostrano movimenti di prezzo altamente sincronizzati tra "
            f"brand diversi. Questi pattern meritano approfondimento da parte dell'AGCM."
        ))

    if counts.get("event_spike", 0) > 0:
        _add_para(doc, "Spike ingiustificati:", bold=True)
        _add_para(doc, (
            f"Rilevati {counts['event_spike']} episodi di rialzo dei prezzi alla pompa "
            f"non correlati a corrispondenti movimenti delle quotazioni internazionali."
        ))

    _add_heading(doc, "Destinatari suggeriti", level=2)
    dest = [
        "AGCM — per le evidenze di possibili pratiche concertate (Algoritmo 3)",
        "Garante per la sorveglianza dei prezzi (MIMIT) — per gli spread anomali",
        "Guardia di Finanza — per i distributori specifici con anomalie più gravi",
        "Associazioni consumatori — per la tutela e l'informazione ai consumatori",
    ]
    for d in dest:
        doc.add_paragraph(d, style="List Bullet")


def _export_anomalies_csv(run_date: str) -> Path:
    """Esporta tutte le anomalie in CSV (appendice)."""
    df = query_df("""
        SELECT a.*, s.indirizzo, s.comune, s.latitudine, s.longitudine
        FROM anomalies a
        LEFT JOIN stations s ON a.id_impianto = s.id_impianto
        WHERE a.run_date = ?
        ORDER BY a.tipo_anomalia, a.z_score DESC
    """, [run_date])

    csv_path = REPORTS_DIR / f"anomalie_{run_date}.csv"
    df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    log.info("CSV anomalie esportato: %s", csv_path)
    return csv_path


def generate_report(run_date: str | None = None,
                    counts: dict | None = None,
                    days_back: int = 90) -> Path:
    """
    Genera il report DOCX completo.
    Ritorna il path del file generato.
    """
    d = run_date or date.today().isoformat()
    log.info("═══ GENERAZIONE REPORT (%s) ═══", d)

    # Se non abbiamo i conteggi, li calcoliamo dal DB
    if counts is None:
        counts_df = query_df("""
            SELECT tipo_anomalia, COUNT(*) as n
            FROM anomalies WHERE run_date = ?
            GROUP BY tipo_anomalia
        """, [d])
        counts = {}
        for _, row in counts_df.iterrows():
            counts[row["tipo_anomalia"]] = int(row["n"])
        counts["total"] = sum(counts.values())

    # Genera grafici
    charts = generate_all_charts(d, days_back)

    # Crea documento
    doc = Document()

    # Titolo
    title = doc.add_heading("AssoPrezzi — Report Anomalie Prezzi Carburanti", level=0)
    for run in title.runs:
        run.font.color.rgb = RGBColor(0x1A, 0x1A, 0x2E)

    _add_para(doc, f"Report generato il {datetime.now().strftime('%d/%m/%Y alle %H:%M')}")
    _add_para(doc, f"Dati analizzati: {d}")
    doc.add_paragraph()  # spazio

    # Sezioni
    _section_executive_summary(doc, d, counts)
    doc.add_page_break()
    _section_methodology(doc)
    doc.add_page_break()
    _section_results(doc, d, charts)
    doc.add_page_break()
    _section_conclusions(doc, d, counts)

    # Appendice
    doc.add_page_break()
    _add_heading(doc, "Appendice — Dati grezzi")
    csv_path = _export_anomalies_csv(d)
    _add_para(doc, f"File CSV con tutte le anomalie: {csv_path.name}")
    _add_para(doc, "Il CSV contiene tutti i campi inclusi coordinate GPS per geo-localizzazione.")

    # Disclaimer
    doc.add_paragraph()
    disclaimer = doc.add_paragraph()
    run = disclaimer.add_run(
        "NOTA: Questo report è generato automaticamente dal sistema AssoPrezzi. "
        "Le anomalie rilevate sono indicatori statistici che richiedono verifica "
        "e interpretazione da parte di analisti qualificati. I risultati non "
        "costituiscono prova di illecito."
    )
    run.font.size = Pt(8)
    run.font.italic = True

    # Salva
    docx_path = REPORTS_DIR / f"report_anomalie_{d}.docx"
    doc.save(str(docx_path))
    log.info("Report salvato: %s", docx_path)
    log.info("═══ REPORT COMPLETATO ═══")
    return docx_path
