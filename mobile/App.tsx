import React from "react";
import { StatusBar } from "expo-status-bar";
import { NavigationContainer } from "@react-navigation/native";
import { View } from "react-native";

import NearbyScreen from "./src/screens/NearbyScreen";

const DarkTheme = {
  dark: true,
  colors: {
    primary: "#22C55E",
    background: "#0F172A",
    card: "#1E293B",
    text: "#F8FAFC",
    border: "#334155",
    notification: "#EF4444",
  },
  fonts: {
    regular: { fontFamily: "System", fontWeight: "400" as const },
    medium: { fontFamily: "System", fontWeight: "500" as const },
    bold: { fontFamily: "System", fontWeight: "700" as const },
    heavy: { fontFamily: "System", fontWeight: "800" as const },
  },
};

export default function App() {
  return (
    <NavigationContainer theme={DarkTheme}>
      <StatusBar style="light" />
      <View style={{ flex: 1, backgroundColor: "#0F172A" }}>
        <NearbyScreen />
      </View>
    </NavigationContainer>
  );
}
