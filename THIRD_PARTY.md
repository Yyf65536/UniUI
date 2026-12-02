# Third-party access and attribution

UniUI-authored code, measurements and synthetic fixtures are covered by the repository MIT license. External packages, datasets and platform tools retain their own licenses and access conditions.

- [Design2Code](https://github.com/NoviScl/Design2Code): acquire benchmark material through upstream; its DATA_LICENSE is separate from its code license. No benchmark images, websites, or artwork are bundled here.
- GUIGroup/LDT: acquire through the authors' distribution and inspect its terms. The old Figshare share URL is documented in INPUTS.md but was not independently resolvable during this release.
- [DeclarUI](https://github.com/security-pride/DeclarUI), pinned upstream commit `a4df6254dd81de7e26695f4e5c35922ac3a4dcab`: we distribute our single-screen harness adaptations and upstream path inventory, not upstream prompt/template contents or detector weights. A top-level redistribution license was not established in the retained checkout. Its Grounding DINO and SAM dependencies have separate terms.
- React, React Native, Expo, Playwright and their dependencies: installed from npm using included package-lock files. No node_modules, browser binary or platform prebuild is committed.
- Flutter/Dart and HarmonyOS/ArkUI: obtain SDKs from their official distributors. Runner source and synthetic icon rectangles are supplied; SDKs, emulator images, signing profiles and HAP/APK binaries are excluded.
- NumPy, jsonschema, Pillow, scikit-image and transitive Python dependencies: installed through requirements.txt. Optional full-image measurements additionally use PyTorch, torchvision, LPIPS, pytorch-msssim, and Apple Vision, with separately acquired pretrained weights.

The separately collected English mobile screenshots have no established public redistribution permission in this package. Exact fresh benchmark generation requires authorized access; the public saved numerical analysis does not require those pixels. No participant raw questionnaires are included.
