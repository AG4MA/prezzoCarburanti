import React from "react";
import { StatusBar } from "expo-status-bar";
import { NavigationContainer } from "@react-navigation/native";
import { createBottomTabNavigator } from "@react-navigation/bottom-tabs";
import { Text } from "react-native";

import NearbyScreen from "./src/screens/NearbyScreen";
import SettingsScreen from "./src/screens/SettingsScreen";

const Tab = createBottomTabNavigator();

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
      <Tab.Navigator
        screenOptions={{
          headerStyle: { backgroundColor: "#0F172A" },
          headerTintColor: "#F8FAFC",
          tabBarStyle: {
            backgroundColor: "#1E293B",
            borderTopColor: "#334155",
          },
          tabBarActiveTintColor: "#22C55E",
          tabBarInactiveTintColor: "#64748B",
        }}
      >
        <Tab.Screen
          name="Nearby"
          component={NearbyScreen}
          options={{
            title: "TANQ",
            headerTitleStyle: { fontWeight: "800", fontSize: 22 },
            tabBarLabel: "Vicini",
            tabBarIcon: ({ color }) => (
              <Text style={{ fontSize: 20 }}>⛽</Text>
            ),
          }}
        />
        <Tab.Screen
          name="Settings"
          component={SettingsScreen}
          options={{
            title: "Impostazioni",
            tabBarLabel: "Settings",
            tabBarIcon: ({ color }) => (
              <Text style={{ fontSize: 20 }}>⚙️</Text>
            ),
          }}
        />
      </Tab.Navigator>
    </NavigationContainer>
  );
}
