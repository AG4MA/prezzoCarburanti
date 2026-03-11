import React from "react";
import { View, Text, StyleSheet } from "react-native";

interface Props {
  price: number | null;
  size?: "small" | "large";
}

function priceColor(price: number): string {
  // Verde = economico, Rosso = caro (benzina range ~1.50-2.10)
  if (price < 1.60) return "#22C55E";
  if (price < 1.75) return "#84CC16";
  if (price < 1.85) return "#EAB308";
  if (price < 1.95) return "#F97316";
  return "#EF4444";
}

export default function PriceTag({ price, size = "small" }: Props) {
  if (price === null) {
    return (
      <View style={[styles.tag, styles.tagEmpty]}>
        <Text style={styles.dash}>—</Text>
      </View>
    );
  }

  const color = priceColor(price);
  const isLarge = size === "large";

  return (
    <View style={[styles.tag, { backgroundColor: color + "20", borderColor: color }]}>
      <Text
        style={[
          styles.price,
          { color, fontSize: isLarge ? 28 : 18 },
        ]}
      >
        €{price.toFixed(3)}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  tag: {
    paddingHorizontal: 12,
    paddingVertical: 4,
    borderRadius: 8,
    borderWidth: 1.5,
    alignItems: "center",
    justifyContent: "center",
  },
  tagEmpty: {
    backgroundColor: "#1E293B",
    borderColor: "#334155",
  },
  price: {
    fontWeight: "800",
    fontVariant: ["tabular-nums"],
  },
  dash: {
    color: "#64748B",
    fontSize: 16,
  },
});
