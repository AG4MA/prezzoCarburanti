import React from "react";
import { View, Text, TouchableOpacity, StyleSheet } from "react-native";
import { FuelType } from "../types";

interface Props {
  selected: FuelType;
  onSelect: (fuel: FuelType) => void;
}

const FUELS: { key: FuelType; label: string; emoji: string }[] = [
  { key: "benzina", label: "Benzina", emoji: "⛽" },
  { key: "gasolio", label: "Gasolio", emoji: "🛢️" },
  { key: "gpl", label: "GPL", emoji: "🔵" },
  { key: "metano", label: "Metano", emoji: "🟢" },
];

export default function FuelSelector({ selected, onSelect }: Props) {
  return (
    <View style={styles.container}>
      {FUELS.map(({ key, label, emoji }) => {
        const active = selected === key;
        return (
          <TouchableOpacity
            key={key}
            style={[styles.pill, active && styles.pillActive]}
            onPress={() => onSelect(key)}
          >
            <Text style={styles.emoji}>{emoji}</Text>
            <Text style={[styles.label, active && styles.labelActive]}>
              {label}
            </Text>
          </TouchableOpacity>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: "row",
    paddingHorizontal: 16,
    paddingVertical: 8,
    gap: 8,
  },
  pill: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    paddingVertical: 10,
    borderRadius: 10,
    backgroundColor: "#1E293B",
    borderWidth: 1.5,
    borderColor: "#334155",
    gap: 4,
  },
  pillActive: {
    backgroundColor: "#22C55E15",
    borderColor: "#22C55E",
  },
  emoji: {
    fontSize: 14,
  },
  label: {
    color: "#94A3B8",
    fontSize: 13,
    fontWeight: "600",
  },
  labelActive: {
    color: "#22C55E",
  },
});
