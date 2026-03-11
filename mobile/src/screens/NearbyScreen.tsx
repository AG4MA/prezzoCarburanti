import React, { useEffect, useState, useCallback } from "react";
import {
  View,
  Text,
  FlatList,
  StyleSheet,
  ActivityIndicator,
  RefreshControl,
  Alert,
  TouchableOpacity,
} from "react-native";
import * as Linking from "expo-linking";
import { StationWithPrices, UserPreferences, SortMode } from "../types";
import { getCurrentPosition } from "../services/location";
import { loadData, searchNearby, getPreferences } from "../services/store";
import { trackSearch } from "../services/analytics";
import StationCard from "../components/StationCard";
import FuelSelector from "../components/FuelSelector";

export default function NearbyScreen() {
  const [stations, setStations] = useState<StationWithPrices[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [status, setStatus] = useState("Caricamento...");
  const [prefs, setPrefs] = useState<UserPreferences>({
    fuelType: "benzina",
    rangeKm: 50,
  });
  const [coords, setCoords] = useState<{ lat: number; lng: number } | null>(
    null
  );
  const [sortMode, setSortMode] = useState<SortMode>("distanza-prezzo");

  const doSearch = useCallback(
    async (forceRefresh = false) => {
      try {
        if (forceRefresh) {
          setRefreshing(true);
        } else {
          setLoading(true);
        }

        // Carica dati MIMIT (usa cache se fresco)
        await loadData((msg) => setStatus(msg));

        // GPS
        setStatus("Ottenimento posizione GPS...");
        const pos = await getCurrentPosition();
        if (!pos) {
          setStatus("Posizione non disponibile. Attiva il GPS.");
          return;
        }
        setCoords(pos);

        // Carica preferenze
        const savedPrefs = await getPreferences();
        setPrefs(savedPrefs);

        // Cerca
        setStatus("Ricerca distributori vicini...");
        const results = searchNearby(pos.lat, pos.lng, savedPrefs, sortMode);
        setStations(results);

        if (results.length === 0) {
          setStatus("Nessun distributore trovato");
        } else {
          setStatus("");
        }

        // Analytics
        trackSearch({
          timestamp: Date.now(),
          lat: pos.lat,
          lng: pos.lng,
          fuelType: savedPrefs.fuelType,
          rangeKm: savedPrefs.rangeKm,
          resultsCount: results.length,
          chosenStationId: null,
          chosenPrice: null,
        });
      } catch (e: any) {
        setStatus(`Errore: ${e.message}`);
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    []
  );

  useEffect(() => {
    doSearch();
  }, []);

  const onFuelChange = useCallback(
    (fuel: typeof prefs.fuelType) => {
      const newPrefs = { ...prefs, fuelType: fuel };
      setPrefs(newPrefs);
      if (coords) {
        const results = searchNearby(coords.lat, coords.lng, newPrefs, sortMode);
        setStations(results);
      }
    },
    [prefs, coords, sortMode]
  );

  const onSortChange = useCallback(
    (mode: SortMode) => {
      setSortMode(mode);
      if (coords) {
        const results = searchNearby(coords.lat, coords.lng, prefs, mode);
        setStations(results);
      }
    },
    [prefs, coords]
  );

  const onStationPress = useCallback(
    (station: StationWithPrices) => {
      const name = station.bandiera || station.gestore;
      Alert.alert(
        "Navigazione",
        `Vuoi aprire il navigatore per raggiungere ${name}?`,
        [
          { text: "Annulla", style: "cancel" },
          {
            text: "Apri navigatore",
            onPress: () => {
              const url = `https://www.google.com/maps/dir/?api=1&destination=${station.lat},${station.lng}`;
              Linking.openURL(url);
            },
          },
        ]
      );

      trackSearch({
        timestamp: Date.now(),
        lat: coords?.lat || 0,
        lng: coords?.lng || 0,
        fuelType: prefs.fuelType,
        rangeKm: prefs.rangeKm,
        resultsCount: stations.length,
        chosenStationId: station.id,
        chosenPrice: station.bestPrice,
      });
    },
    [coords, prefs, stations]
  );

  return (
    <View style={styles.container}>
      <View style={styles.header}>
        <Text style={styles.headerTitle}>⛽ PrezzoCarburanti</Text>
      </View>

      <FuelSelector selected={prefs.fuelType} onSelect={onFuelChange} />

      <View style={styles.sortRow}>
        {([
          { key: "distanza-prezzo" as SortMode, label: "Distanza + Prezzo" },
          { key: "distanza" as SortMode, label: "Distanza" },
          { key: "prezzo" as SortMode, label: "Prezzo" },
        ]).map(({ key, label }) => (
          <TouchableOpacity
            key={key}
            style={[styles.sortBtn, sortMode === key && styles.sortBtnActive]}
            onPress={() => onSortChange(key)}
          >
            <Text style={[styles.sortLabel, sortMode === key && styles.sortLabelActive]}>
              {label}
            </Text>
          </TouchableOpacity>
        ))}
      </View>

      {loading ? (
        <View style={styles.center}>
          <ActivityIndicator size="large" color="#22C55E" />
          <Text style={styles.statusText}>{status}</Text>
        </View>
      ) : status ? (
        <View style={styles.center}>
          <Text style={styles.statusText}>{status}</Text>
        </View>
      ) : (
        <>
          {stations.length > 0 && (
            <Text style={styles.resultCount}>
              {stations.length} distributori vicini
            </Text>
          )}
          <FlatList
            data={stations}
            keyExtractor={(item) => item.id.toString()}
            renderItem={({ item, index }) => (
              <StationCard
                station={item}
                onPress={onStationPress}
                rank={index + 1}
              />
            )}
            refreshControl={
              <RefreshControl
                refreshing={refreshing}
                onRefresh={() => doSearch(true)}
                tintColor="#22C55E"
              />
            }
            contentContainerStyle={styles.list}
          />
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#0F172A",
  },
  header: {
    paddingTop: 56,
    paddingBottom: 8,
    paddingHorizontal: 16,
    backgroundColor: "#0F172A",
  },
  headerTitle: {
    color: "#F8FAFC",
    fontSize: 26,
    fontWeight: "800",
    letterSpacing: 1,
  },
  center: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#0F172A",
    padding: 32,
  },
  statusText: {
    color: "#94A3B8",
    fontSize: 14,
    marginTop: 16,
    textAlign: "center",
  },
  resultCount: {
    color: "#64748B",
    fontSize: 12,
    paddingHorizontal: 16,
    paddingBottom: 4,
  },
  list: {
    paddingBottom: 24,
  },
  sortRow: {
    flexDirection: "row",
    paddingHorizontal: 16,
    paddingBottom: 8,
    gap: 8,
  },
  sortBtn: {
    flex: 1,
    paddingVertical: 8,
    borderRadius: 8,
    backgroundColor: "#1E293B",
    borderWidth: 1,
    borderColor: "#334155",
    alignItems: "center",
  },
  sortBtnActive: {
    backgroundColor: "#3B82F620",
    borderColor: "#3B82F6",
  },
  sortLabel: {
    color: "#94A3B8",
    fontSize: 12,
    fontWeight: "600",
  },
  sortLabelActive: {
    color: "#3B82F6",
  },
});
