export interface Station {
  id: number;
  gestore: string;
  bandiera: string; // brand (Eni, Q8, IP, etc.)
  tipoImpianto: string; // "Stradale" | "Autostradale"
  nome: string;
  indirizzo: string;
  comune: string;
  provincia: string;
  lat: number;
  lng: number;
  telefono?: string;
}

export interface Price {
  idImpianto: number;
  carburante: FuelType;
  carburanteRaw: string; // nome originale dal CSV
  prezzo: number;
  isSelf: boolean;
  data: string; // YYYY-MM-DD
}

export interface StationWithPrices extends Station {
  prices: Price[];
  bestPrice: number | null; // prezzo più basso per il carburante selezionato
  distanceKm: number | null;
}

export type FuelType = "benzina" | "gasolio" | "gpl" | "metano" | "altro";

export type SortMode = "distanza-prezzo" | "distanza" | "prezzo";

export interface UserPreferences {
  fuelType: FuelType;
  rangeKm: number;
}

export interface SearchEvent {
  timestamp: number;
  lat: number;
  lng: number;
  fuelType: FuelType;
  rangeKm: number;
  resultsCount: number;
  chosenStationId: number | null;
  chosenPrice: number | null;
}
