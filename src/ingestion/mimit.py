"""Download e parsing dei CSV open data MIMIT (Osservaprezzi Carburanti)."""

import csv
import io
import logging
from datetime import date, datetime
from pathlib import Path

import requests

from config import MIMIT_PRICES_URL, MIMIT_REGISTRY_URL, RAW_DIR
from src.database.db import get_conn, upsert_stations, insert_prices

log = logging.getLogger(__name__)

TIMEOUT = 120  # secondi — i file possono essere grandi
HEADERS = {
    "User-Agent": "AssoPrezzi/1.0 (fuel-price-anomaly-detector)"
}


def _download(url: str, dest: Path) -> Path:
    """Scarica un file da URL e lo salva in dest."""
    log.info("Download %s ...", url)
    resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT, stream=True)
    resp.raise_for_status()
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "wb") as f:
        for chunk in resp.iter_content(chunk_size=1 << 16):
            f.write(chunk)
    log.info("Salvato %s (%d bytes)", dest, dest.stat().st_size)
    return dest


def _detect_separator(first_line: str) -> str:
    """Rileva il separatore (pipe o punto e virgola o virgola)."""
    if "|" in first_line:
        return "|"
    if ";" in first_line:
        return ";"
    return ","


def _normalize_col(name: str) -> str:
    """Normalizza nome colonna: lowercase, strip, underscore."""
    return name.strip().lower().replace(" ", "_")


def _skip_metadata_lines(lines: list[str]) -> list[str]:
    """Salta righe di metadata (es. 'Estrazione del ...') prima dell'header CSV."""
    for i, line in enumerate(lines):
        # L'header CSV contiene 'impianto' o 'carburante' o 'prezzo'
        low = line.lower()
        if "impianto" in low or "carburante" in low or "prezzo" in low:
            return lines[i:]
    return lines  # fallback: ritorna tutto


# ── Anagrafica Impianti ─────────────────────────────────────────────────

def download_registry(target_date: date | None = None) -> Path:
    d = target_date or date.today()
    dest = RAW_DIR / "mimit" / f"anagrafica_{d.isoformat()}.csv"
    if dest.exists():
        log.info("Anagrafica già scaricata: %s", dest)
        return dest
    return _download(MIMIT_REGISTRY_URL, dest)


def parse_registry(filepath: Path) -> list[dict]:
    """Parsa il CSV anagrafica e ritorna lista di dict pronti per DB."""
    text = filepath.read_text(encoding="utf-8", errors="replace")
    lines = text.strip().splitlines()
    if not lines:
        log.warning("File anagrafica vuoto: %s", filepath)
        return []

    lines = _skip_metadata_lines(lines)
    sep = _detect_separator(lines[0])
    reader = csv.DictReader(lines, delimiter=sep)

    # Mappa colonne attese → nomi possibili nel CSV
    col_map = {}
    raw_fields = [_normalize_col(f) for f in (reader.fieldnames or [])]
    field_mapping = {
        "id_impianto": ["idimpianto", "id_impianto", "id"],
        "gestore": ["gestore"],
        "bandiera": ["bandiera", "flag", "brand"],
        "tipo_impianto": ["tipoimpianto", "tipo_impianto", "tipo"],
        "nome": ["nomeimpianto", "nome_impianto", "nome"],
        "indirizzo": ["indirizzo", "address"],
        "comune": ["comune"],
        "provincia": ["provincia"],
        "latitudine": ["latitudine", "lat"],
        "longitudine": ["longitudine", "lng", "lon"],
    }
    for target, candidates in field_mapping.items():
        for c in candidates:
            if c in raw_fields:
                # trova il nome originale (case-preserving)
                idx = raw_fields.index(c)
                col_map[target] = (reader.fieldnames or [])[idx]
                break

    stations = []
    for row in reader:
        try:
            lat_str = row.get(col_map.get("latitudine", ""), "")
            lon_str = row.get(col_map.get("longitudine", ""), "")
            stations.append({
                "id_impianto": int(row.get(col_map.get("id_impianto", ""), 0)),
                "gestore": row.get(col_map.get("gestore", ""), "").strip(),
                "bandiera": row.get(col_map.get("bandiera", ""), "").strip(),
                "tipo_impianto": row.get(col_map.get("tipo_impianto", ""), "").strip(),
                "nome": row.get(col_map.get("nome", ""), "").strip(),
                "indirizzo": row.get(col_map.get("indirizzo", ""), "").strip(),
                "comune": row.get(col_map.get("comune", ""), "").strip(),
                "provincia": row.get(col_map.get("provincia", ""), "").strip(),
                "latitudine": float(lat_str.replace(",", ".")) if lat_str else None,
                "longitudine": float(lon_str.replace(",", ".")) if lon_str else None,
            })
        except (ValueError, KeyError) as e:
            log.debug("Riga anagrafica saltata: %s", e)
            continue

    log.info("Parsate %d stazioni da %s", len(stations), filepath)
    return stations


# ── Prezzi ───────────────────────────────────────────────────────────────

def download_prices(target_date: date | None = None) -> Path:
    d = target_date or date.today()
    dest = RAW_DIR / "mimit" / f"prezzi_{d.isoformat()}.csv"
    if dest.exists():
        log.info("Prezzi già scaricati: %s", dest)
        return dest
    return _download(MIMIT_PRICES_URL, dest)


def _normalize_fuel_type(raw: str) -> str:
    """Normalizza il tipo di carburante a chiave standard."""
    r = raw.strip().lower()
    if "benzina" in r and "special" not in r and "blue" not in r:
        return "benzina"
    if "gasolio" in r or "diesel" in r:
        return "gasolio"
    if "gpl" in r:
        return "gpl"
    if "metano" in r or "gnc" in r or "cng" in r:
        return "metano"
    return r  # mantieni originale per tipi meno comuni


def _parse_date(raw: str) -> str | None:
    """Prova a parsare una data in diversi formati comuni."""
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%Y",
                "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw.strip(), fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def parse_prices(filepath: Path) -> list[dict]:
    """Parsa il CSV prezzi e ritorna lista di dict pronti per DB."""
    text = filepath.read_text(encoding="utf-8", errors="replace")
    lines = text.strip().splitlines()
    if not lines:
        return []

    lines = _skip_metadata_lines(lines)
    sep = _detect_separator(lines[0])
    reader = csv.DictReader(lines, delimiter=sep)

    raw_fields = [_normalize_col(f) for f in (reader.fieldnames or [])]
    col_map = {}
    field_mapping = {
        "id_impianto": ["idimpianto", "id_impianto"],
        "carburante": ["desccarburante", "desc_carburante", "carburante", "tipo_carburante"],
        "prezzo": ["prezzo", "price"],
        "is_self": ["isself", "is_self", "self"],
        "data": ["dtcomu", "dt_comu", "data_comunicazione", "data"],
    }
    for target, candidates in field_mapping.items():
        for c in candidates:
            if c in raw_fields:
                idx = raw_fields.index(c)
                col_map[target] = (reader.fieldnames or [])[idx]
                break

    prices = []
    for row in reader:
        try:
            raw_prezzo = row.get(col_map.get("prezzo", ""), "")
            prezzo = float(raw_prezzo.replace(",", "."))
            if prezzo <= 0 or prezzo > 10:  # sanity check
                continue

            raw_self = row.get(col_map.get("is_self", ""), "")
            is_self = 1 if raw_self.strip().lower() in ("1", "true", "si", "sì") else 0

            raw_date = row.get(col_map.get("data", ""), "")
            data_com = _parse_date(raw_date)
            if not data_com:
                continue

            prices.append({
                "id_impianto": int(row.get(col_map.get("id_impianto", ""), 0)),
                "carburante": _normalize_fuel_type(
                    row.get(col_map.get("carburante", ""), "")
                ),
                "prezzo": prezzo,
                "is_self": is_self,
                "data_comunicazione": data_com,
            })
        except (ValueError, KeyError) as e:
            log.debug("Riga prezzi saltata: %s", e)
            continue

    log.info("Parsati %d record prezzi da %s", len(prices), filepath)
    return prices


# ── Pipeline completa ────────────────────────────────────────────────────

def ingest_mimit(target_date: date | None = None):
    """Scarica, parsa e inserisce dati MIMIT nel database."""
    log.info("=== Inizio ingestion MIMIT ===")

    # Anagrafica
    try:
        reg_path = download_registry(target_date)
        stations = parse_registry(reg_path)
        if stations:
            with get_conn() as conn:
                upsert_stations(conn, stations)
    except Exception as e:
        log.error("Errore ingestion anagrafica: %s", e)

    # Prezzi
    try:
        prices_path = download_prices(target_date)
        prices = parse_prices(prices_path)
        if prices:
            with get_conn() as conn:
                insert_prices(conn, prices)
    except Exception as e:
        log.error("Errore ingestion prezzi: %s", e)

    log.info("=== Fine ingestion MIMIT ===")
