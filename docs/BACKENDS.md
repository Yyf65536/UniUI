# Backend setup and rendering commands

Use a disposable checkout. Each shared runner serializes its own work and restores the component it temporarily replaces. Do not launch concurrent builds against the same runner. Generated diagnostics and screenshots are written under ignored `outputs/`.

## HTML and RN-Web

Verified current toolchain: Node 22.23.2, Playwright 1.63.0, Expo 57.0.21, React 19.2.3 / RN 0.86.3 (full transitive versions in the lockfiles). Install:

```sh
npm ci
npm ci --prefix renderers/expo-runner
npx playwright install chromium
```

Render self-contained HTML and a default-exported RN component:

```sh
node renderers/html-render.js renderers/fixtures/sample.html \
  --output-dir outputs/smoke/html --width 390 --height 844
node renderers/expo-render.js outputs/targets/GeneratedScreen.tsx \
  --expo-dir renderers/expo-runner --output-dir outputs/targets/rn \
  --width 320 --height 160 --timeout 120000
```

Use the bound source canvas for every real page. HTML's `--full-page` option must be selected consistently with the source policy. The RN wrapper type-checks before capture and records browser/runtime errors. RN-Web is a browser execution, not a native Android/iOS measurement. Do not bypass type checking to turn failures into successes.

## Flutter

Install the official Flutter SDK (current verification: Flutter 3.47.2 / Dart 3.13.2) and add `flutter/bin` to PATH. The runner includes `pubspec.yaml` and `pubspec.lock`. It analyzes the generated entry point and builds a release Web bundle:

```sh
node renderers/flutter-render.js renderers/fixtures/sample.dart \
  --flutter-dir renderers/flutter-runner --output-dir outputs/smoke/flutter \
  --width 375 --height 812 --timeout 180000
python scripts/compile_targets.py outputs/example/unified-dsl.json --output outputs/targets
node renderers/flutter-render.js outputs/targets/main.dart \
  --flutter-dir renderers/flutter-runner --output-dir outputs/targets/flutter \
  --width 320 --height 160 --timeout 180000
```

The included compiler returns a `GeneratedScreen` library; `compile_targets.py` adds a small `MaterialApp` entry point for this Web runner. Source canvas, callbacks and DSL remain unchanged.

The paper's Flutter backend study used **native Android**, not Flutter Web. To reproduce a native view, obtain an Android SDK/JDK and an emulator configured to the receipt's logical viewport and density, create an independent Flutter Android shell, install the emitted library under `lib/`, and use the corresponding entry point. The recorded native harness is `research/mobile_flutter20_v1/runtime.py`; it binds the app viewport, disables synthetic system chrome, builds with `flutter build apk --release`, installs with `adb install -r`, starts its activity, captures via `adb exec-out screencap -p`, and maps the bound physical canvas once with LANCZOS. Its original package/run paths are historical, not a turnkey fresh Android workspace. A generic local capture sequence after configuring the same shell is:

```sh
flutter pub get
flutter build apk --release
adb -s "$ANDROID_SERIAL" install -r build/app/outputs/flutter-apk/app-release.apk
adb -s "$ANDROID_SERIAL" shell am start -n org.uniui.research.mobile_flutter20/.MainActivity
adb -s "$ANDROID_SERIAL" exec-out screencap -p > native-full.png
```

Review target identity and exact viewport before scoring. Merely producing an APK or screenshot is not target success.

## ArkTS / ArkUI native API26

Obtain Huawei's official HarmonyOS API26 Command Line Tools (Hvigor/ohpm/ArkTS compiler), compatible JDK, and DevEco/HarmonyOS emulator under their terms. Set `DEVECO_CLT` to the tools root, `JAVA_HOME` to the JDK, and add a compatible Node to PATH. No SDK, signing credential, HAP, emulator image, or device identity is redistributed.

The independent public runner uses bundle `com.uniui.replication`, preserving the existing experimental app. Compile the same canonical DSL and build an unsigned HAP:

```sh
python scripts/compile_targets.py outputs/example/unified-dsl.json --output outputs/targets
python scripts/render_arkts.py outputs/targets/GeneratedScreen.ets \
  --output outputs/smoke/arkts-build --build-only
```

Internally the runner uses:

```sh
"$DEVECO_CLT/bin/ohpm" install
"$DEVECO_CLT/bin/hvigorw" assembleHap --mode module \
  -p module=entry@default -p product=default -p buildMode=debug --parallel --incremental
```

For a configured fullscreen emulator at twice the logical canvas and 320dpi:

```sh
"$DEVECO_CLT/sdk/default/openharmony/toolchains/hdc" list targets
python scripts/render_arkts.py outputs/targets/GeneratedScreen.ets \
  --output outputs/smoke/arkts-native --width 320 --height 160 --device YOUR_TARGET
```

The capture command installs, launches `EntryAbility`, retrieves `uitest screenCap` and `dumpLayout`, checks physical screenshot dimensions, and downsamples without image registration. Review `benchmark-root` bounds and target identity from the layout/screenshot before scoring. The script flags identity review as required. Configure platform signing if your device requires it; the release contains no signing profile. Native build passed during release checks; no HarmonyOS device/emulator was connected, so this release does not claim a new native capture.

## Historical versus current dependencies

`replication/saved/configuration.json` explicitly records that the complete historical Node/Python lock identity is unavailable. Saved captures identify Chromium 153.0.8010.12 where metadata exists. The current lockfiles are independently tested support environments and must not be substituted for missing historical provenance. The pinned Expo dependency graph reports npm advisories; it is retained for reproducibility and intended for isolated local rendering, not a production service.
