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
      <View style={styles.leftSection}>
        <View style={[styles.rankBadge, isTop3 && styles.rankBadgeTop]}>
          <Text style={[styles.rankText, isTop3 && styles.rankTextTop]}>
            {rank}
          </Text>
        </View>
      </View>

      <View style={styles.centerSection}>
        <Text style={styles.brand} numberOfLines={1}>
          {station.bandiera || station.gestore}
        </Text>
        <Text style={styles.address} numberOfLines={1}>
          {station.indirizzo}
        </Text>
        <Text style={styles.location} numberOfLines={1}>
          {station.comune} ({station.provincia})
        </Text>
        {station.distanceKm !== null && (
          <Text style={styles.distance}>
            📍 {station.distanceKm} km
          </Text>
        )}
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
    backgroundColor: "#1E293B",
  },
  leftSection: {
    marginRight: 12,
  },
  rankBadge: {
    width: 28,
    height: 28,
    borderRadius: 14,
    backgroundColor: "#334155",
    alignItems: "center",
    justifyContent: "center",
  },
  rankBadgeTop: {
    backgroundColor: "#22C55E",
  },
  rankText: {
    color: "#94A3B8",
    fontSize: 13,
    fontWeight: "700",
  },
  rankTextTop: {
    color: "#FFFFFF",
  },
  centerSection: {
    flex: 1,
    marginRight: 12,
  },
  brand: {
    color: "#F8FAFC",
    fontSize: 15,
    fontWeight: "700",
  },
  address: {
    color: "#94A3B8",
    fontSize: 12,
    marginTop: 2,
  },
  location: {
    color: "#64748B",
    fontSize: 11,
    marginTop: 1,
  },
  distance: {
    color: "#3B82F6",
    fontSize: 12,
    marginTop: 4,
    fontWeight: "600",
  },
  rightSection: {
    alignItems: "flex-end",
  },
});
