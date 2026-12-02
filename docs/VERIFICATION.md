# Release verification — 2 December 2026

Verification uses an independent release checkout and a new Python 3.12 virtual environment with the requirements.txt pins. npm/Expo dependencies were installed with npm ci from the included locks. Existing external SDK/browser installations were used, without altering experimental run trees. A subsequent clean Git clone is used for the final README replay.

Observed checks:

- 112/112 primary comparisons match frozen n and mean differences; all analysis/request accounting assertions pass. HTML 7,948 / mobile 2,795 physical requests remain unchanged.
- 42/42 DSL probes re-executed against source and agree with archived legal/illegal expectations.
- Nine primary HTML/mobile LaTeX files rebuilt and checked. 5,084 per-page CSV rows exported. RN228 external comparison preserves 134 image / 133 text observations; all 60-design execution denominators, 21 primary/ablation metric summaries and native six-arm intersection match the frozen snapshot.
- Synthetic screenshot/perception/saved-response replay validates and compiles through the mobile frozen compiler; it emits three canonical nodes and a named callback-bearing RN component.
- HTML Playwright capture and RN-Web TypeScript/Expo capture pass. Synthetic RGB SSIM 0.9893452755, MAE 0.0030240247, RMSE 0.0406017324 on this environment.
- Same canonical DSL compiles to RN, Flutter and ArkUI. Flutter fixture and DSL-generated Flutter entry point both analyze without errors, build release Web bundles and capture. The DSL library retains 12 informational Dart lint findings; these are not build errors or silently changed frozen source.
- ArkUI DSL output builds successfully as an unsigned API26 HAP in the independent `com.uniui.replication` project. No connected HarmonyOS device/emulator was available (`hdc list targets` was empty), so native installation/launch/screenshot commands were not executed.

External conditions: exact fresh benchmark generation requires authorized images, prepared detector/evidence inputs and a reader-provided model service. The complete historical runtime identity and immutable provider weights remain unknown. Flutter Web smoke tests do not rerun the native Android experiment. No new paid model experiment was launched. Native target identity must still be reviewed when readers capture a device view.

Repository publication is checked by reading GitHub main/commit/tag after pushing. No protected-branch bypass or force update is used. The revision tag identifies this package and these stated boundaries; it does not certify a fresh generation of the complete benchmark.
