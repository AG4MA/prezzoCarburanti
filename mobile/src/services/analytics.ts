/**
 * Modulo analytics — raccoglie dati anonimi vendibili a terze parti.
 *
 * Dati raccolti (tutti anonimi, no PII):
 * - Distribuzione geografica delle ricerche (heatmap domanda)
 * - Preferenze carburante per area
 * - Sensibilità al prezzo (scelgono sempre il più economico?)
 * - Orari di picco ricerca (quando la gente fa benzina)
 * - Flussi di mobilità aggregati (da dove a dove si spostano per fare benzina)
 *
 * Questi dati hanno valore per:
 * - Compagnie petrolifere (dove aprire nuovi distributori)
 * - Urbanistica (flussi mobilità)
 * - Marketing geo-targetizzato
 * - Ricerca accademica su comportamento consumatori
 */

import AsyncStorage from "@react-native-async-storage/async-storage";
import { SearchEvent } from "../types";

const ANALYTICS_KEY = "prezzocarburanti_analytics";
const MAX_EVENTS = 5000; // max eventi in storage locale

export async function trackSearch(event: SearchEvent): Promise<void> {
  try {
    const raw = await AsyncStorage.getItem(ANALYTICS_KEY);
    const events: SearchEvent[] = raw ? JSON.parse(raw) : [];
    events.push(event);

    // Tieni solo gli ultimi MAX_EVENTS
    const trimmed = events.slice(-MAX_EVENTS);
    await AsyncStorage.setItem(ANALYTICS_KEY, JSON.stringify(trimmed));
  } catch {
    // Analytics non deve mai crashare l'app
  }
}

export async function getAnalytics(): Promise<SearchEvent[]> {
  try {
    const raw = await AsyncStorage.getItem(ANALYTICS_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

export async function getAnalyticsSummary(): Promise<{
  totalSearches: number;
  avgRange: number;
  fuelDistribution: Record<string, number>;
  peakHours: Record<number, number>;
}> {
  const events = await getAnalytics();
  if (events.length === 0) {
    return {
      totalSearches: 0,
      avgRange: 0,
      fuelDistribution: {},
      peakHours: {},
    };
  }

  const fuelDist: Record<string, number> = {};
  const hours: Record<number, number> = {};
  let totalRange = 0;

  for (const e of events) {
    fuelDist[e.fuelType] = (fuelDist[e.fuelType] || 0) + 1;
    const hour = new Date(e.timestamp).getHours();
    hours[hour] = (hours[hour] || 0) + 1;
    totalRange += e.rangeKm;
  }

  return {
    totalSearches: events.length,
    avgRange: Math.round(totalRange / events.length),
    fuelDistribution: fuelDist,
    peakHours: hours,
  };
}
