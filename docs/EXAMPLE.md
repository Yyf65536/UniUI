# Worked synthetic example

Inputs are `examples/synthetic/source.png` (320×160), `source.html` (project-authored source), `perception.json` (one functional group, button box and OCR label), `saved_shallow.json` and `saved_local.json` (hand-authored response fixtures). These contain no benchmark image or external artwork. The screenshot and perception are fixed inputs; the saved responses are replayed rather than inferred afresh.

Run `python scripts/worked_example.py --render` after the README installation. The stages are:

1. Validate shallow planning against the actual group list.
2. Construct a page-bound wire schema and validate the saved local response. Root width/height belong to the host. Lower local nodes to the canonical hierarchy.
3. Compose `uniui-viewport-v4` with the source topology and bind the shallow/local/source hashes.
4. Use the frozen `mobile_feedback_v17` RN compiler to emit one default-exported screen, stable IDs and a `continue` action callback. No generated source is repaired after compilation.
5. Capture the source HTML with Playwright, type-check and render the RN component with Expo Web at the identical canvas, then compute RGB SSIM, MAE and RMSE over the full frame.

Exact expected outputs: valid pipeline; three canonical nodes (root, button, label); named component `G01Continue`; `onAction("continue")` binding; no network/model generation. Representative output files are `expected-unified-dsl.json`, `expected-GeneratedScreen.tsx`, `expected-render.png`, and `expected-scores.json` in the fixture directory.

On the release macOS environment (Python 3.12 / NumPy 2.3.5 / Pillow 12.0.0 / scikit-image 0.25.2, Node 22.23.2, Playwright 1.63.0, Expo 57.0.21), RGB SSIM was **0.9893452755**, MAE **0.0030240247**, RMSE **0.0406017324**. Pixel values can differ with font/OS/browser changes; these observed values are not cross-machine exact assertions. Structural invariants and finite score checks are enforced. The reference is independently authored HTML, not the generated RN render copied to both sides.

`python scripts/compile_targets.py outputs/example/unified-dsl.json --output outputs/targets` additionally emits RN TSX, Flutter Dart and ArkUI ETS from the exact same canonical DSL, with compiler proofs. See BACKENDS.md for the render/build commands. Rendering this small fixture does not establish same-design transfer quality for the benchmark or fresh model-generation accuracy.
