import React from "react";
import { View, useWindowDimensions } from "react-native";
import { SafeAreaProvider } from "react-native-safe-area-context";
import GeneratedComponent from "./components/generated/GeneratedComponent";

export default function App() {
  const { width, height } = useWindowDimensions();
  return (
    <SafeAreaProvider initialMetrics={{ frame: { x: 0, y: 0, width, height }, insets: { top: 0, right: 0, bottom: 0, left: 0 } }}>
      <View testID="app-root" style={{ flex: 1 }}>
        <GeneratedComponent />
      </View>
    </SafeAreaProvider>
  );
}
