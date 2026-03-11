/**
 * Data store locale — gestisce download, cache e query dei dati MIMIT.
 *
 * Architettura: tutto on-device.
 * 1. Al primo avvio o se i dati sono vecchi: scarica CSV dal MIMIT
 * 2. Parsa e indicizza in memoria (Map per lookup veloci)
 * 3. Le query nearby usano bounding box + haversine
 */

import AsyncStorage from "@react-native-async-storage/async-storage";
import { Station, Price, StationWithPrices, FuelType, UserPreferences } from "../types";
import { fetchRegistry, fetchPrices } from "./mimit";
import { haversineKm, boundingBox } from "./geo";

const LAST_UPDATE_KEY = "tanq_last_update";
const PREFS_KEY = "tanq_prefs";
const CACHE_HOURS = 20; // aggiorna se dati più vecchi di 20 ore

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
  return { fuelType: "benzina", rangeKm: 10, selfOnly: true };
}

export async function savePreferences(prefs: UserPreferences): Promise<void> {
  await AsyncStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
}

async function needsUpdate(): Promise<boolean> {
  try {
    const raw = await AsyncStorage.getItem(LAST_UPDATE_KEY);
    if (!raw) return true;
    const lastUpdate = parseInt(raw);
    const hoursSince = (Date.now() - lastUpdate) / (1000 * 60 * 60);
    return hoursSince > CACHE_HOURS;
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
 * Cerca distributori vicini, filtrati e ordinati per prezzo.
 */
export function searchNearby(
  lat: number,
  lng: number,
  prefs: UserPreferences
): StationWithPrices[] {
  if (!isLoaded) return [];

  const { fuelType, rangeKm, selfOnly } = prefs;
  const bbox = boundingBox(lat, lng, rangeKm);

  const results: StationWithPrices[] = [];

  for (const [id, station] of stationsMap) {
    // Quick bounding box filter
    if (
      station.lat < bbox.minLat ||
      station.lat > bbox.maxLat ||
      station.lng < bbox.minLng ||
      station.lng > bbox.maxLng
    )
      continue;

    // Precise haversine
    const dist = haversineKm(lat, lng, station.lat, station.lng);
    if (dist > rangeKm) continue;

    // Filter prices
    const allPrices = pricesByStation.get(id) || [];
    const filteredPrices = allPrices.filter((p) => {
      if (p.carburante !== fuelType) return false;
      if (selfOnly && !p.isSelf) return false;
      return true;
    });

    // Best price for selected fuel
    let bestPrice: number | null = null;
    for (const p of filteredPrices) {
      if (bestPrice === null || p.prezzo < bestPrice) {
        bestPrice = p.prezzo;
      }
    }

    results.push({
      ...station,
      prices: allPrices, // tutte le voci prezzo per detail view
      bestPrice,
      distanceKm: Math.round(dist * 10) / 10,
    });
  }

  // Ordina: prima quelli con prezzo, poi per prezzo crescente
  results.sort((a, b) => {
    if (a.bestPrice === null && b.bestPrice === null)
      return (a.distanceKm || 0) - (b.distanceKm || 0);
    if (a.bestPrice === null) return 1;
    if (b.bestPrice === null) return -1;
    return a.bestPrice - b.bestPrice;
  });

  return results;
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
