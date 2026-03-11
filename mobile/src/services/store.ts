/**
 * Data store locale — gestisce download, cache e query dei dati MIMIT.
 *
 * Architettura: tutto on-device.
 * 1. Al primo avvio o se i dati sono vecchi: scarica CSV dal MIMIT
 * 2. Parsa e indicizza in memoria (Map per lookup veloci)
 * 3. Le query nearby usano bounding box + haversine
 */

import AsyncStorage from "@react-native-async-storage/async-storage";
import { Station, Price, StationWithPrices, FuelType, UserPreferences, SortMode } from "../types";
import { fetchRegistry, fetchPrices } from "./mimit";
import { haversineKm, boundingBox } from "./geo";

const LAST_UPDATE_KEY = "prezzocarburanti_last_update";
const PREFS_KEY = "prezzocarburanti_prefs";

/**
 * MIMIT pubblica i prezzi una volta al giorno alle 08:00 ora di Roma (07:00 UTC).
 * Refresh necessario solo se l'aggiornamento salvato è precedente all'ultima pubblicazione.
 */
function lastMimitPublishTime(): number {
  const PUBLISH_HOUR_UTC = 7; // 08:00 CET / 09:00 CEST (±1h accettabile)
  const now = new Date();
  const todayPublish = new Date(Date.UTC(
    now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(),
    PUBLISH_HOUR_UTC, 0, 0, 0
  ));
  if (now < todayPublish) {
    todayPublish.setUTCDate(todayPublish.getUTCDate() - 1);
  }
  return todayPublish.getTime();
}

// In-memory store
let stationsMap = new Map<number, Station>();
let pricesByStation = new Map<number, Price[]>();
let isLoaded = false;
let isLoading = false;

export function getLoadingState() {
  return { isLoaded, isLoading };
}

export async function getPreferences(): Promise<UserPreferences> {
  try {
    const raw = await AsyncStorage.getItem(PREFS_KEY);
    if (raw) return JSON.parse(raw);
  } catch {}
  return { fuelType: "benzina", rangeKm: 50 };
}

export async function savePreferences(prefs: UserPreferences): Promise<void> {
  await AsyncStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
}

async function needsUpdate(): Promise<boolean> {
  try {
    const raw = await AsyncStorage.getItem(LAST_UPDATE_KEY);
    if (!raw) return true;
    const lastUpdate = parseInt(raw);
    return lastUpdate < lastMimitPublishTime();
  } catch {
    return true;
  }
}

/**
 * Carica i dati MIMIT. Scarica da remoto se necessario.
 * Callback onProgress per aggiornare l'UI.
 */
export async function loadData(
  onProgress?: (msg: string) => void
): Promise<void> {
  if (isLoaded || isLoading) return;
  isLoading = true;

  try {
    const update = await needsUpdate();

    if (update || stationsMap.size === 0) {
      onProgress?.("Scaricamento anagrafica distributori...");
      const stations = await fetchRegistry();

      onProgress?.("Scaricamento prezzi del giorno...");
      const prices = await fetchPrices();

      // Indicizza
      stationsMap = new Map();
      for (const s of stations) {
        stationsMap.set(s.id, s);
      }

      pricesByStation = new Map();
      for (const p of prices) {
        if (!pricesByStation.has(p.idImpianto)) {
          pricesByStation.set(p.idImpianto, []);
        }
        pricesByStation.get(p.idImpianto)!.push(p);
      }

      await AsyncStorage.setItem(LAST_UPDATE_KEY, Date.now().toString());
      onProgress?.(
        `Caricati ${stations.length} distributori e ${prices.length} prezzi`
      );
    }

    isLoaded = true;
  } finally {
    isLoading = false;
  }
}

/**
 * Trova i 10 distributori migliori in base al criterio scelto.
 */
export function searchNearby(
  lat: number,
  lng: number,
  prefs: UserPreferences,
  sortMode: SortMode = "distanza-prezzo"
): StationWithPrices[] {
  if (!isLoaded) return [];

  const { fuelType } = prefs;

  // Fase 1: bounding box per escludere il grosso senza haversine
  let radiusKm = sortMode === "prezzo" ? 100 : 50;
  let bb = boundingBox(lat, lng, radiusKm);
  let candidates: { id: number; station: Station; dist: number }[] = [];

  for (const [id, station] of stationsMap) {
    if (
      station.lat < bb.minLat || station.lat > bb.maxLat ||
      station.lng < bb.minLng || station.lng > bb.maxLng
    ) continue;
    const dist = haversineKm(lat, lng, station.lat, station.lng);
    candidates.push({ id, station, dist });
  }

  // Se troppo pochi candidati, allarga il raggio
  if (candidates.length < 10) {
    radiusKm = 200;
    bb = boundingBox(lat, lng, radiusKm);
    candidates = [];
    for (const [id, station] of stationsMap) {
      if (
        station.lat < bb.minLat || station.lat > bb.maxLat ||
        station.lng < bb.minLng || station.lng > bb.maxLng
      ) continue;
      const dist = haversineKm(lat, lng, station.lat, station.lng);
      candidates.push({ id, station, dist });
    }
  }

  // Fase 2: filtra per carburante e calcola bestPrice
  const withPrices: StationWithPrices[] = [];
  for (const c of candidates) {
    const allPrices = pricesByStation.get(c.id) || [];
    const filteredPrices = allPrices.filter((p) => p.carburante === fuelType);
    if (filteredPrices.length === 0) continue;

    let bestPrice: number | null = null;
    for (const p of filteredPrices) {
      if (bestPrice === null || p.prezzo < bestPrice) {
        bestPrice = p.prezzo;
      }
    }

    withPrices.push({
      ...c.station,
      prices: allPrices,
      bestPrice,
      distanceKm: Math.round(c.dist * 10) / 10,
    });
  }

  // Fase 3: ordina in base al criterio
  if (sortMode === "distanza") {
    withPrices.sort((a, b) => (a.distanceKm || 0) - (b.distanceKm || 0));
  } else if (sortMode === "prezzo") {
    withPrices.sort((a, b) => (a.bestPrice || 99) - (b.bestPrice || 99));
  } else {
    // "distanza-prezzo": punteggio combinato normalizzato
    const maxDist = Math.max(...withPrices.map((s) => s.distanceKm || 0), 1);
    const maxPrice = Math.max(...withPrices.map((s) => s.bestPrice || 0), 1);
    const minPrice = Math.min(...withPrices.map((s) => s.bestPrice || 99));
    const priceRange = maxPrice - minPrice || 1;
    withPrices.sort((a, b) => {
      const scoreA = ((a.distanceKm || 0) / maxDist) + ((((a.bestPrice || 99) - minPrice) / priceRange));
      const scoreB = ((b.distanceKm || 0) / maxDist) + ((((b.bestPrice || 99) - minPrice) / priceRange));
      return scoreA - scoreB;
    });
  }

  return withPrices.slice(0, 10);
}

/** Statistiche generali per la schermata settings/info. */
export function getStats(): {
  stations: number;
  prices: number;
  loaded: boolean;
} {
  return {
    stations: stationsMap.size,
    prices: Array.from(pricesByStation.values()).reduce(
      (sum, arr) => sum + arr.length,
      0
    ),
    loaded: isLoaded,
  };
}
