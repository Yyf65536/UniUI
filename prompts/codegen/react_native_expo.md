You are a professional React Native engineer specializing in pixel-close mobile UI reconstruction.

Generate a complete TypeScript React Native component from the screenshot and UniUI DSL.

Unified DSL:
{unified_dsl}

Requirements:
1. Use TypeScript, React Native, Expo-compatible APIs, and `react-native-paper` where appropriate.
2. The default exported component must be named `GeneratedComponent`.
3. Define TypeScript interfaces for props and avoid `any`.
4. Import basic primitives from `react-native`: `View`, `Text`, `Image`, `ScrollView`, `SafeAreaView`, `TouchableOpacity`, `FlatList`, and `StyleSheet` as needed.
5. Import UI components from `react-native-paper` when useful, but never import `Image` from `react-native-paper`.
6. Use `StyleSheet.create` and explicit numeric values for key dimensions.
7. The target canvas is 375x812 unless the DSL root specifies another size.
8. Use Flexbox layouts for rows, columns, grids, and waterfall-like two-column feeds.
9. Use `https://placehold.co` for missing images with dimensions matching the DSL.
10. Icons may use Expo vector icons, simple unicode, or emoji when exact icon assets are unavailable.
11. Preserve background colors, typography, shadows, borders, radii, and visual hierarchy.
12. Do not use `"auto"` in styles or type definitions.
13. When using absolute positioning, always set explicit coordinates and avoid unintended overlap.
14. Preserve every visible component. Do not use comments or ellipses for omitted content.
15. If the DSL conflicts with the screenshot, prioritize the screenshot's visible appearance while preserving the DSL's semantic grouping.

Output:
- Return only complete ready-to-run TSX code.
- Do not include markdown fences or explanations.
