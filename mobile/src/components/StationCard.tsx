import React from "react";
import { View, Text, StyleSheet, TouchableOpacity } from "react-native";
import { StationWithPrices } from "../types";
import PriceTag from "./PriceTag";

interface Props {
  station: StationWithPrices;
  onPress: (station: StationWithPrices) => void;
  rank: number;
}

export default function StationCard({ station, onPress, rank }: Props) {
  const isTop3 = rank <= 3;

  return (
    <TouchableOpacity
      style={[styles.card, isTop3 && styles.cardHighlight]}
      onPress={() => onPress(station)}
      activeOpacity={0.7}
    >
      <View style={styles.iconSection}>
        <Text style={styles.icon}>{"\u26FD"}</Text>
      </View>

      <View style={styles.centerSection}>
        <Text style={styles.brand} numberOfLines={1}>
          {station.bandiera || station.gestore}
        </Text>
        <Text style={styles.name} numberOfLines={1}>
          {station.nome || station.indirizzo}
        </Text>
        <Text style={styles.address} numberOfLines={1}>
          {station.indirizzo}, {station.comune} ({station.provincia})
        </Text>
        <View style={styles.metaRow}>
          {station.distanceKm !== null && (
            <Text style={styles.distance}>{station.distanceKm} km</Text>
          )}
          {station.telefono ? (
            <Text style={styles.phone}>{station.telefono}</Text>
          ) : null}
        </View>
      </View>

      <View style={styles.rightSection}>
        <PriceTag price={station.bestPrice} />
      </View>
    </TouchableOpacity>
  );
}

const styles = StyleSheet.create({
  card: {
    flexDirection: "row",
    alignItems: "center",
    backgroundColor: "#1E293B",
    marginHorizontal: 16,
    marginVertical: 4,
    borderRadius: 12,
    padding: 12,
    borderWidth: 1,
    borderColor: "#334155",
  },
  cardHighlight: {
    borderColor: "#22C55E40",
  },
  iconSection: {
    width: 40,
    alignItems: "center",
    marginRight: 10,
  },
  icon: {
    fontSize: 28,
  },
  centerSection: {
    flex: 1,
    marginRight: 10,
  },
  brand: {
    color: "#F8FAFC",
    fontSize: 15,
    fontWeight: "700",
  },
  name: {
    color: "#CBD5E1",
    fontSize: 13,
    marginTop: 2,
  },
  address: {
    color: "#64748B",
    fontSize: 11,
    marginTop: 1,
  },
  metaRow: {
    flexDirection: "row",
    gap: 12,
    marginTop: 5,
  },
  distance: {
    color: "#3B82F6",
    fontSize: 12,
    fontWeight: "600",
  },
  phone: {
    color: "#94A3B8",
    fontSize: 12,
  },
  rightSection: {
    alignItems: "flex-end",
  },
});