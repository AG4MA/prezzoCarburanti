import React, { useEffect, useState } from "react";
import {
  View,
  Text,
  StyleSheet,
  Switch,
  ScrollView,
} from "react-native";
import Slider from "@react-native-community/slider";
import { UserPreferences, FuelType } from "../types";
import { getPreferences, savePreferences, getStats } from "../services/store";
import { getAnalyticsSummary } from "../services/analytics";
import FuelSelector from "../components/FuelSelector";

export default function SettingsScreen() {
  const [prefs, setPrefs] = useState<UserPreferences>({
    fuelType: "benzina",
    rangeKm: 10,
    selfOnly: true,
  });
  const [stats, setStats] = useState({ stations: 0, prices: 0, loaded: false });
  const [analyticsCount, setAnalyticsCount] = useState(0);

  useEffect(() => {
    (async () => {
      const p = await getPreferences();
      setPrefs(p);
      setStats(getStats());
      const summary = await getAnalyticsSummary();
      setAnalyticsCount(summary.totalSearches);
    })();
  }, []);

  const updatePrefs = async (updates: Partial<UserPreferences>) => {
    const newPrefs = { ...prefs, ...updates };
    setPrefs(newPrefs);
    await savePreferences(newPrefs);
  };

  return (
    <ScrollView style={styles.container}>
      <Text style={styles.sectionTitle}>CARBURANTE</Text>
      <FuelSelector
        selected={prefs.fuelType}
        onSelect={(fuel: FuelType) => updatePrefs({ fuelType: fuel })}
      />

      <Text style={styles.sectionTitle}>RAGGIO RICERCA</Text>
      <View style={styles.rangeRow}>
        <Text style={styles.rangeValue}>{prefs.rangeKm} km</Text>
      </View>
      <View style={styles.sliderContainer}>
        <Text style={styles.sliderLabel}>1</Text>
        <Slider
          style={styles.slider}
          minimumValue={1}
          maximumValue={50}
          step={1}
          value={prefs.rangeKm}
          onSlidingComplete={(val: number) => updatePrefs({ rangeKm: val })}
          minimumTrackTintColor="#22C55E"
          maximumTrackTintColor="#334155"
          thumbTintColor="#22C55E"
        />
        <Text style={styles.sliderLabel}>50</Text>
      </View>

      <Text style={styles.sectionTitle}>PREFERENZE</Text>
      <View style={styles.switchRow}>
        <Text style={styles.switchLabel}>Solo self-service</Text>
        <Switch
          value={prefs.selfOnly}
          onValueChange={(val: boolean) => updatePrefs({ selfOnly: val })}
          trackColor={{ false: "#334155", true: "#22C55E40" }}
          thumbColor={prefs.selfOnly ? "#22C55E" : "#64748B"}
        />
      </View>

      <Text style={styles.sectionTitle}>DATABASE LOCALE</Text>
      <View style={styles.infoCard}>
        <InfoRow label="Distributori" value={stats.stations.toLocaleString()} />
        <InfoRow label="Record prezzi" value={stats.prices.toLocaleString()} />
        <InfoRow label="Stato" value={stats.loaded ? "Caricato" : "Non caricato"} />
        <InfoRow label="Ricerche effettuate" value={analyticsCount.toString()} />
      </View>

      <Text style={styles.sectionTitle}>INFO</Text>
      <View style={styles.infoCard}>
        <Text style={styles.infoText}>
          Dati forniti dal MIMIT (Ministero delle Imprese e del Made in Italy)
          tramite l'Osservaprezzi Carburanti. Licenza IODL 2.0.
        </Text>
        <Text style={styles.infoText}>
          I prezzi sono aggiornati quotidianamente (dati delle ore 8 del giorno
          precedente).
        </Text>
      </View>

      <View style={{ height: 60 }} />
    </ScrollView>
  );
}

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.infoRow}>
      <Text style={styles.infoLabel}>{label}</Text>
      <Text style={styles.infoValue}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#0F172A",
  },
  sectionTitle: {
    color: "#64748B",
    fontSize: 12,
    fontWeight: "700",
    letterSpacing: 1,
    paddingHorizontal: 16,
    paddingTop: 24,
    paddingBottom: 8,
  },
  rangeRow: {
    alignItems: "center",
    paddingVertical: 4,
  },
  rangeValue: {
    color: "#22C55E",
    fontSize: 28,
    fontWeight: "800",
  },
  sliderContainer: {
    flexDirection: "row",
    alignItems: "center",
    paddingHorizontal: 16,
  },
  slider: {
    flex: 1,
    height: 40,
  },
  sliderLabel: {
    color: "#64748B",
    fontSize: 12,
    width: 24,
    textAlign: "center",
  },
  switchRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    backgroundColor: "#1E293B",
    marginHorizontal: 16,
    padding: 16,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#334155",
  },
  switchLabel: {
    color: "#F8FAFC",
    fontSize: 15,
  },
  infoCard: {
    backgroundColor: "#1E293B",
    marginHorizontal: 16,
    borderRadius: 12,
    padding: 16,
    borderWidth: 1,
    borderColor: "#334155",
  },
  infoRow: {
    flexDirection: "row",
    justifyContent: "space-between",
    paddingVertical: 6,
  },
  infoLabel: {
    color: "#94A3B8",
    fontSize: 14,
  },
  infoValue: {
    color: "#F8FAFC",
    fontSize: 14,
    fontWeight: "600",
  },
  infoText: {
    color: "#94A3B8",
    fontSize: 13,
    lineHeight: 18,
    marginBottom: 8,
  },
});
