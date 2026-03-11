/**
 * Download e parsing dei CSV MIMIT direttamente sul dispositivo.
 *
 * I file vengono scaricati una volta al giorno e cachati localmente.
 * Il parsing avviene in-memory (i file sono ~4MB, gestibile).
 */

import { Platform } from "react-native";
import { Station, Price, FuelType } from "../types";

const PRICES_URL =
  "https://www.mimit.gov.it/images/exportCSV/prezzo_alle_8.csv";
const REGISTRY_URL =
  "https://www.mimit.gov.it/images/exportCSV/anagrafica_impianti_attivi.csv";

// On web the browser blocks cross-origin requests to mimit.gov.it (no CORS headers).
// Free proxies fail on ~4MB CSVs, so we use a local proxy (cors-proxy.js) for web dev.
const LOCAL_CORS_PROXY = "http://localhost:9999/";
async function fetchWithProxy(url: string): Promise<string> {
  if (Platform.OS !== "web") {
    const resp = await fetch(url);
    return resp.text();
  }
  const resp = await fetch(LOCAL_CORS_PROXY + encodeURIComponent(url));
  return resp.text();
}

function normalizeFuelType(raw: string): FuelType {
  const r = raw.trim().toLowerCase();
  if (r.includes("benzina") && !r.includes("special") && !r.includes("blue"))
    return "benzina";
  if (r.includes("gasolio") || r.includes("diesel")) return "gasolio";
  if (r.includes("gpl")) return "gpl";
  if (r.includes("metano") || r.includes("gnc") || r.includes("cng"))
    return "metano";
  return "altro";
}

function parseDate(raw: string): string | null {
  // "23/02/2026 21:30:06" → "2026-02-23"
  const m = raw.trim().match(/^(\d{2})\/(\d{2})\/(\d{4})/);
  if (m) return `${m[3]}-${m[2]}-${m[1]}`;
  // "2026-02-23" già ok
  if (/^\d{4}-\d{2}-\d{2}/.test(raw.trim())) return raw.trim().slice(0, 10);
  return null;
}

function detectSep(headerLine: string): string {
  if (headerLine.includes("|")) return "|";
  if (headerLine.includes(";")) return ";";
  return ",";
}

function skipMetadata(lines: string[]): string[] {
  for (let i = 0; i < Math.min(5, lines.length); i++) {
    const low = lines[i].toLowerCase();
    if (low.includes("impianto") || low.includes("carburante")) {
      return lines.slice(i);
    }
  }
  return lines;
}

export async function fetchRegistry(): Promise<Station[]> {
  const text = await fetchWithProxy(REGISTRY_URL);
  let lines = text.trim().split("\n");
  lines = skipMetadata(lines);
  if (lines.length < 2) return [];

  const sep = detectSep(lines[0]);
  const header = lines[0].split(sep).map((h) => h.trim().toLowerCase());

  const idx = {
    id: header.findIndex((h) => h.includes("idimpianto") || h === "id"),
    gestore: header.findIndex((h) => h.includes("gestore")),
    bandiera: header.findIndex((h) => h.includes("bandiera")),
    tipo: header.findIndex((h) => h.includes("tipo")),
    nome: header.findIndex((h) => h.includes("nome")),
    indirizzo: header.findIndex((h) => h.includes("indirizzo")),
    comune: header.findIndex((h) => h.includes("comune")),
    provincia: header.findIndex((h) => h.includes("provincia")),
    lat: header.findIndex((h) => h.includes("latitudine")),
    lng: header.findIndex((h) => h.includes("longitudine")),
    telefono: header.findIndex((h) => h.includes("telefono")),
  };

  const stations: Station[] = [];
  for (let i = 1; i < lines.length; i++) {
    const cols = lines[i].split(sep);
    try {
      const lat = parseFloat(
        (cols[idx.lat] || "").replace(",", ".").trim()
      );
      const lng = parseFloat(
        (cols[idx.lng] || "").replace(",", ".").trim()
      );
      if (isNaN(lat) || isNaN(lng)) continue;

      stations.push({
        id: parseInt(cols[idx.id]?.trim() || "0"),
        gestore: cols[idx.gestore]?.trim() || "",
        bandiera: cols[idx.bandiera]?.trim() || "",
        tipoImpianto: cols[idx.tipo]?.trim() || "",
        nome: cols[idx.nome]?.trim() || "",
        indirizzo: cols[idx.indirizzo]?.trim() || "",
        comune: cols[idx.comune]?.trim() || "",
        provincia: cols[idx.provincia]?.trim() || "",
        lat,
        lng,
        telefono: idx.telefono >= 0 ? cols[idx.telefono]?.trim() || undefined : undefined,
      });
    } catch {
      continue;
    }
  }
  return stations;
}

export async function fetchPrices(): Promise<Price[]> {
  const text = await fetchWithProxy(PRICES_URL);
  let lines = text.trim().split("\n");
  lines = skipMetadata(lines);
  if (lines.length < 2) return [];

  const sep = detectSep(lines[0]);
  const header = lines[0].split(sep).map((h) => h.trim().toLowerCase());

  const idx = {
    id: header.findIndex((h) => h.includes("idimpianto") || h === "id"),
    carb: header.findIndex(
      (h) => h.includes("carburante") || h.includes("desc")
    ),
    prezzo: header.findIndex((h) => h.includes("prezzo")),
    self: header.findIndex((h) => h.includes("self")),
    data: header.findIndex((h) => h.includes("dtcomu") || h.includes("data")),
  };

  const prices: Price[] = [];
  for (let i = 1; i < lines.length; i++) {
    const cols = lines[i].split(sep);
    try {
      const prezzo = parseFloat(
        (cols[idx.prezzo] || "").replace(",", ".").trim()
      );
      // Prezzi realistici: benzina/gasolio €1.0–€3.5, GPL €0.50–€2.0, metano €0.50–€3.5
      // Sotto €0.50 è sicuramente un errore nel dataset MIMIT
      if (isNaN(prezzo) || prezzo < 0.5 || prezzo > 5) continue;

      const rawSelf = (cols[idx.self] || "").trim();
      const isSelf = rawSelf === "1" || rawSelf.toLowerCase() === "true";

      const rawDate = cols[idx.data] || "";
      const data = parseDate(rawDate);
      if (!data) continue;

      const carburanteRaw = (cols[idx.carb] || "").trim();

      prices.push({
        idImpianto: parseInt(cols[idx.id]?.trim() || "0"),
        carburante: normalizeFuelType(carburanteRaw),
        carburanteRaw,
        prezzo,
        isSelf,
        data,
      });
    } catch {
      continue;
    }
  }
  return prices;
}
