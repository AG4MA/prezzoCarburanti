import React, { useEffect, useState, useCallback } from "react";
import {
  View,
  Text,
  FlatList,
  StyleSheet,
  ActivityIndicator,
  RefreshControl,
  Alert,
} from "react-native";
import * as Linking from "expo-linking";
import { StationWithPrices, UserPreferences } from "../types";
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
    rangeKm: 10,
    selfOnly: true,
  });
  const [coords, setCoords] = useState<{ lat: number; lng: number } | null>(
    null
  );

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
        const results = searchNearby(pos.lat, pos.lng, savedPrefs);
        setStations(results);

        if (results.length === 0) {
          setStatus(
            `Nessun distributore trovato entro ${savedPrefs.rangeKm} km`
          );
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
        const results = searchNearby(coords.lat, coords.lng, newPrefs);
        setStations(results);
      }
    },
    [prefs, coords]
  );

  const onStationPress = useCallback(
    (station: StationWithPrices) => {
      // Apri navigazione
      const url = `https://www.google.com/maps/dir/?api=1&destination=${station.lat},${station.lng}`;

      Alert.alert(
        station.bandiera || station.gestore,
        [
          `${station.indirizzo}`,
          `${station.comune} (${station.provincia})`,
          "",
          station.bestPrice ? `Miglior prezzo: €${station.bestPrice.toFixed(3)}` : "",
          station.distanceKm ? `Distanza: ${station.distanceKm} km` : "",
        ]
          .filter(Boolean)
          .join("\n"),
        [
          { text: "Chiudi", style: "cancel" },
          {
            text: "🗺️ Naviga",
            onPress: () => Linking.openURL(url),
          },
        ]
      );

      // Track scelta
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

  if (loading) {
    return (
      <View style={styles.center}>
        <ActivityIndicator size="large" color="#22C55E" />
        <Text style={styles.statusText}>{status}</Text>
      </View>
    );
  }

  return (
    <View style={styles.container}>
      <FuelSelector selected={prefs.fuelType} onSelect={onFuelChange} />

      {stations.length > 0 && (
        <Text style={styles.resultCount}>
          {stations.length} distributori entro {prefs.rangeKm} km
          {stations[0]?.bestPrice &&
            ` · Miglior prezzo: €${stations[0].bestPrice.toFixed(3)}`}
        </Text>
      )}

      {status ? (
        <View style={styles.center}>
          <Text style={styles.statusText}>{status}</Text>
        </View>
      ) : (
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
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#0F172A",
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
});
