# Renderer Integration

The open-source skeleton keeps rendering behind a command template so different labs can plug in their own browser, Expo, Flutter, or ArkTS renderer. Renderers produce screenshots only; they do not export component trees or DOM metadata.

## Web/HTML

The HTML target uses a direct Playwright renderer. It opens the generated file through a `file://` URL, sets the viewport, and saves a screenshot.

```bash
node renderers/html-render.js path/to/final.html \
  --output-dir outputs/sample_0 \
  --width 1280 \
  --height 960
```

## React Native With Expo

For React Native, UniUI uses Expo in the experiments because it is convenient for CLI automation: generated TSX can be copied into an Expo project, type-checked/compiled by the project toolchain, rendered through Expo Web, and captured with Playwright without opening a phone simulator manually. This makes batch rendering, visual feedback, and screenshot-based evaluation much easier to run from scripts.

This repository does not ship a full Expo project. Create your own Expo starter project, make its root screen import and render `components/generated/GeneratedComponent`, then point the renderer at that project.

Example:

```bash
npm install
npx create-expo-app uniui-expo-runner
cd uniui-expo-runner
npm install react-native-paper @expo/vector-icons
```

In your Expo app, render the generated component from `components/generated/GeneratedComponent`. The renderer will overwrite that file for each sample.

```bash
node ../UniUI-open-source/renderers/expo-render.js path/to/GeneratedComponent.tsx \
  --expo-dir path/to/uniui-expo-runner \
  --output-dir outputs/sample_0 \
  --device iphone
```

`configs/default.yaml` accepts commands such as:

```yaml
render:
  commands:
    html:
      - node
      - renderers/html-render.js
      - "{code}"
      - --output-dir
      - "{output_dir}"
      - --width
      - "{width}"
      - --height
      - "{height}"
    react_native:
      - node
      - renderers/expo-render.js
      - "{code}"
      - --expo-dir
      - path/to/your-expo-project
      - --output
      - "{output_dir}"
      - --timeout
      - "{timeout_ms}"
```

Available placeholders:

- `{code}`: generated source file path.
- `{output_dir}`: round-specific render directory.
- `{screenshot}`: expected rendered screenshot path.
- `{width}` and `{height}`: configured canvas size.
- `{timeout_ms}`: timeout in milliseconds.

Renderer outputs are not committed.
