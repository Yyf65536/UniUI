# UniUI — TSE revision replication package

This release accompanies the revised UniUI study: 484 HTML pages, 228 mobile screens rendered through RN-Web, and a separate 60-design backend study. The paper's model identifier is **deepseek-v4.1-flash-1017**. Recorded aliases and missing settings remain unchanged in the saved observations.

The package supports offline reconstruction of the reported comparisons and a complete synthetic screenshot → perception → saved DSL response → validation → compiled interface → render → score example. It includes the actual experimental source snapshots, prompt builders, schemas, semantic validators, feedback code, measurements, and backend adapters. No model calls are needed for the commands below.

## Reproduce saved results

Use Python 3.12 from a fresh checkout:

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python replication/saved/analyze_saved.py
python scripts/check_dsl.py
python scripts/build_result_tables.py
python scripts/build_result_tables.py --check
python scripts/rebuild_measurements.py
python scripts/worked_example.py
python scripts/compile_targets.py outputs/example/unified-dsl.json --output outputs/targets
```

Expected: **112/112 primary paired comparisons**, **42/42 DSL probes**, nine generated LaTeX files, and 5,084 per-page measurement rows in `replication/tables/per_page.csv`. The additional RN-Web comparator uses 134 common image renders / 133 text measurements. The backend script verifies 21 primary/ablation metric summaries plus the native six-arm intersection, execution denominators, and failures against `frozen_mobile60.json`.

The 112 comparisons are four comparators × 14 metrics × two domains. HTML uses the common-five-condition render set with metric-specific finite denominators; mobile uses comparator-specific paired finite sets. Failure scores remain missing. Success denominators remain 484, 228, or 60 as appropriate. See [measurements and limitations](docs/MEASUREMENTS.md).

## Render and score the worked example

Install Node 22, then the locked renderer packages and Chromium:

```sh
npm ci
npm ci --prefix renderers/expo-runner
npx playwright install chromium
python scripts/worked_example.py --render
```

The 320×160 synthetic source contains a blue `Continue` button. Its hand-authored perception and saved response files live in `examples/synthetic/`. The script runs the released frozen mobile contracts, composes `uniui-viewport-v4`, and invokes the deterministic RN compiler before rendering. It writes `outputs/example/{source.png,unified-dsl.json,GeneratedScreen.tsx,validation.json,scores.json}` and `rn/GeneratedScreen.png`.

Expected exact structural output: `pipeline_valid=true`, `node_count=3`, `named_components=["G01Continue"]`, and an `onAction("continue")` callback. Pixel scores depend on fonts, browser, and OS; [the example guide](docs/EXAMPLE.md) records the verified environment and observed scores. This fixture replays manually authored responses; it is not a fresh model-generation experiment or a benchmark sample.

## Find the research artifacts

| Location | Contents |
| --- | --- |
| `replication/saved/` | Normalized per-page scores, request accounting, configuration, source/method bindings, deterministic 112-comparison analysis |
| `replication/dsl/` | Recorded prompts, concrete native/wire/canonical schemas, examples, field inventory, 42 contract probes |
| `research/`, `src/` | First-party frozen implementation and imported source dependencies; see `replication/source_inventory.json` |
| `archive/arkts60/`, `backends/` | Recorded ArkUI adapter/analysis and portable compiler extraction |
| `renderers/` | HTML, RN-Web and Flutter Web helpers with locked runner manifests |
| `replication/tables/` | Rebuilt manuscript LaTeX tables, CSV measurements, external-baseline and backend summaries |
| `configs/`, `docs/PROMPTS.md` | Method/configuration inventory and source locations for all baselines |

[Input acquisition and preparation](docs/INPUTS.md) describes Design2Code, GUIGroup/LDT, the separately collected mobile stratum, hash checks, cropping, and preprocessing. [Backend setup](docs/BACKENDS.md) gives HTML, RN-Web, Flutter and ArkTS commands. [New runs](docs/NEW_RUNS.md) explains the reusable generation API and external prerequisites.

## Scope

The original June prototype and GPT/Qwen-centric examples were superseded; they remain in Git history at `b522a8e`. This revision uses the frozen study sources, not the former generic pipeline as a substitute for the experiments. Historical study coordinators reference their original run trees and execution windows; they are audit sources rather than portable batch launchers. The supported offline commands above do not depend on those trees.

Benchmark images, upstream model weights/templates, credentials, transport logs, participant responses, and manuscript working files are not redistributed. The mobile cohort is not fully downloadable from this repository; exact fresh generation requires authorized source access and a reader-supplied model/platform environment. Historical runtime identity and immutable provider model weights are not established. Current renderer checks do not establish a fresh reproduction of all benchmark endpoints, native equivalence, or general responsive behavior.

See [release verification](docs/VERIFICATION.md), [artifact review](docs/RELEASE_REVIEW.md), [third-party notices](THIRD_PARTY.md), and [reproducibility scope](REPRODUCIBILITY.md). Project-authored code and synthetic fixtures are distributed under [MIT](LICENSE); upstream assets retain their own terms.
