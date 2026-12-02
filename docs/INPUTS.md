# Acquiring and preparing evaluation inputs

No benchmark screenshot, source artwork, raw OCR text corpus, or participant record is bundled. Numeric observations and SHA-256 manifests are public. Project MIT licensing does not grant rights over third-party screen content.

## HTML: 484 Design2Code pages

Obtain the benchmark through the [Design2Code upstream instructions](https://github.com/NoviScl/Design2Code) and its [dataset distribution](https://huggingface.co/datasets/SALT-NLP/Design2Code). Review the upstream [DATA_LICENSE](https://github.com/NoviScl/Design2Code/blob/main/DATA_LICENSE), separately from its code license. Do not substitute live websites: fonts, content, or responsive state may have changed. Preserve the original benchmark page IDs; the cohort has nonconsecutive IDs, not 1–484.

`replication/html_input_manifest.json` lists all 484 IDs, canonical canvases and reference PNG hashes from the frozen evaluation cases. The reference is the cleaned full-page screenshot, with its recorded size; it is not uniformly 1280×960. Reference HTML is evaluation-side material and must not be supplied to a generation condition. `research/html484_deepseek_v1/prepare.py`, `html50_deepseek_v1/prepare.py`, and the bound source-preparation modules define the exact historical source preparation. Compare the obtained/prepared images to the manifest rather than silently replacing them with a new capture.

## Mobile: 228 application screenshots

The paper combines 143 selected component-oriented LDT screenshots from the GUIGroup collection and 85 separately collected English-language application screenshots. The older prototype links to the [GUIGroup/LDT Figshare distribution](https://figshare.com/s/1bae19e8622feba74445). This legacy share URL could not be independently resolved during release preparation; use the GUIGroup authors' current distribution/access process and inspect its terms before downloading. No claim of unrestricted redistribution is made.

The 85 separately collected screenshots do not have an established public download or redistribution permission in the retained materials. Contact the UniUI authors through the repository for authorized access or provide your own screenshots as a **new cohort**. A substitute screenshot does not reproduce the published cohort. The release therefore reproduces saved statistics publicly, while exact fresh generation of all 228 screens remains conditional on authorized source access. This is an explicit data-access limitation.

`replication/mobile_input_manifest.json` identifies every source by hash, resolution, crop, canonical canvas and transform. Page IDs 1–85 belong to the English-source stratum; 86–228 are historical sources. All methods for one source use the same application-content transform. Frozen top-crop presets are 96 px for 1440×2560, 48 for 1080×1920, 120 for 1200×2670 and 240 for 2400×5340, with no side/bottom crop. Use each receipt's canvas rather than forcing a universal height. This resolution policy can remove application content and is not general OS-bar segmentation.

Place authorized originals under a private directory as `<page>.png`. To prepare mobile references:

```sh
python scripts/prepare_inputs.py --manifest replication/mobile_input_manifest.json \
  --input data/mobile-originals --output outputs/mobile-prepared
```

The command rejects source-hash/size drift, applies the bound crop and LANCZOS resize, and writes preparation receipts. Re-encoded PNG file hashes can depend on Pillow; the receipt records whether the output file matches the retained reference hash. Investigate any mismatch before treating a new run as exact replication.

## Perception and grouping

Source screenshots alone are insufficient for the frozen UniUI generation API. Prepare GUIGroup functional groups, original OCR/UIED, reviewed source topology, crop images, and measured source text evidence. Preserve original detector outputs and hashes. Source group IDs and coordinates are local to the page. Overlapping ownership without an explicit source-reviewed layer relation must fail; do not delete groups or relax the 12-group limit to improve success.

The frozen entry structure is visible in `replication/dsl/examples/mobile_context.json` and in the entirely synthetic `examples/synthetic/perception.json`. Source adapters and checks are `research/viewport_v2/dsl.py`, `viewport_v4/topology.py`, `mobile_source_adapter_v21.py`, and `viewport_v8/source_advance_evidence_v3.py`. Historical cached detector preparation is not part of the reported model-request cost. Running GUIGroup or other learned detectors may require their own services, weights and permissions; none is silently invoked by the offline scripts.

For DeclarUI, obtain [the upstream repository](https://github.com/security-pride/DeclarUI) at commit `a4df6254dd81de7e26695f4e5c35922ac3a4dcab`, together with its Grounding DINO and SAM prerequisites under their own terms. The snapshot did not establish a top-level redistribution license for upstream prompt files; this package supplies our harness adaptations and exact upstream paths instead of relicensing those templates.
