# Reproducibility levels

1. **Saved numerical replay:** all 112 primary paired comparisons, deterministic bootstrap/sign tests, request counts, manuscript table reconstruction, external RN-Web and 60-design backend summaries. Requires only public numeric inputs and Python packages.
2. **Contract/compiler replay:** 42 expected legal/illegal DSL probes, exact native-to-wire decoding and canonical lowering checks, and a synthetic example compiled to RN, Flutter and ArkUI. No model or third-party screenshot is needed.
3. **Current renderer smoke tests:** HTML, RN-Web, Flutter Web where available. These use the current dependency locks; no claim that these locks reconstruct the entire historical execution environment.
4. **Fresh experimental generation:** requires authorized benchmark source screenshots, cached detection/grouping/evidence preparation, model credentials, and target SDKs. It incurs reader-controlled service cost. This release did not issue new model requests. Original study schedulers are retained for audit, with their historical tree/window requirements explicit.
5. **Native target reproduction:** requires HarmonyOS API26 tools/emulator for ArkUI and the Android toolchain for the original Flutter native study. Flutter Web smoke tests are separate from the paper's Android evidence.

The release does not claim that private screenshots, historical model weights, GUIGroup services, or proprietary platform SDKs have become freely redistributable. See docs/INPUTS.md and docs/BACKENDS.md for exact boundaries.
