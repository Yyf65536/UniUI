import React from "react";
import { SafeAreaView, StyleSheet, Text, View } from "react-native";

export default function SampleComponent() {
  return (
    <SafeAreaView style={styles.screen}>
      <View style={styles.card}>
        <Text style={styles.title}>UniUI</Text>
        <Text style={styles.body}>React Native automated rendering is ready.</Text>
        <View style={styles.badge}>
          <Text style={styles.badgeText}>Expo Web smoke test</Text>
        </View>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: "#ecfdf5",
  },
  card: {
    width: 315,
    padding: 28,
    borderRadius: 24,
    backgroundColor: "white",
    boxShadow: "0 18px 45px rgba(5, 150, 105, 0.16)",
  },
  title: { color: "#064e3b", fontSize: 34, fontWeight: "800" },
  body: { marginTop: 12, color: "#475569", fontSize: 16, lineHeight: 24 },
  badge: {
    alignSelf: "flex-start",
    marginTop: 18,
    paddingHorizontal: 14,
    paddingVertical: 10,
    borderRadius: 999,
    backgroundColor: "#059669",
  },
  badgeText: { color: "white", fontWeight: "700" },
});
