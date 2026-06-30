# UniUI

UniUI is a research prototype for multi-platform UI code generation from screenshots. It follows the pipeline described in the paper:

1. Visual analysis: use UI element detection and functional grouping results as perception inputs.
2. DSL synthesis: generate a shallow page-level DSL, generate local DSL children for complex groups, then merge them into one semantic-aware DSL.
3. Code generation: translate the unified DSL to Web, React Native, Flutter, or ArkTS.
4. Visual feedback: render generated code, compare screenshots in an isolated defect-report conversation, then repair code from that report.
5. Evaluation: compute visual and structural metrics without storing benchmark outputs in this repository.

This directory is an open-source cleanup of the original experimental code. It intentionally excludes datasets, generated results, logs, notebooks, API keys, and local environment artifacts.

```text
Screenshot + grouping/UIED outputs
        |
        v
Shallow DSL -> Local DSLs -> Unified semantic-aware DSL
        |
        v
Target code generation: HTML / React Native / Flutter / ArkTS
        |
        v
Render screenshot -> isolated defect report -> code repair
        |
        v
Evaluation scripts
```

## Directory Layout

```text
UniUI-open-source/
  configs/                 Example configuration files
  examples/                Minimal sample manifest format
  preprocessing/           Notes for external grouping/UIED preprocessing
  prompts/                 All prompts used by each pipeline stage
  renderers/               Renderer helper scripts and integration notes
  scripts/                 Standalone scoring/evaluation scripts
  src/uniui/               Main pipeline and reusable utilities
```

## Important Notes

- The current release is organized for clarity first; it is not guaranteed to run end-to-end without connecting your own detection/grouping tools, renderers, datasets, and model credentials.
- Pipeline code never embeds full prompts. Prompts are loaded from `prompts/` by file path.
- Model credentials and endpoints are not included. Users should obtain their own `base_url` and API key. The code supports GPT-style models through the OpenAI SDK and Qwen models through the DashScope SDK.
- Result directories are ignored by `.gitignore`. Keep benchmark outputs outside the repository or under ignored folders.
- React Native rendering is designed around Expo. Expo makes React Native suitable for CLI workflows: generated TSX can be copied into a starter project, compiled, rendered through Expo Web, and screenshotted automatically for feedback and scoring.
- The renderers only produce screenshots. They do not export component trees or DOM metadata. Visual feedback uses an isolated image-comparison call whose defect report is then inserted into the main code-repair context.
- See `REPRODUCIBILITY.md` for the artifact scope and reproduction notes.

## Preprocessing

UniUI starts after visual analysis. First run the grouping/UIED preprocessing tool to obtain functional grouping results and atomic element detection results, then pass those files to the pipeline.

The datasets/tools used by the paper come from:

- Design2Code for Web screenshots/source HTML.
- The grouping/UIED preprocessing artifact distributed separately at:

```text
https://figshare.com/s/1bae19e8622feba74445
```

See `preprocessing/README.md` for the expected output layout and the generic `scripts/run_grouping.py` wrapper.

## Expected Inputs

For each sample, UniUI expects paths to:

- `screenshot`: the original UI screenshot.
- `grouping_json`: functional group metadata, for example from GUIGroup.
- `grouping_image`: screenshot with group annotations.
- `uied_json`: atomic UI element detection metadata.
- `uied_image`: screenshot with atomic detection annotations.

The exact detector format can vary. The current code keeps normalization points explicit so adapters can be added without changing prompt or generation logic.

## Models

The paper evaluates a GPT-family model and a Qwen-family model. This release keeps the model layer configurable:

- model names containing `qwen` use the DashScope SDK,
- model names containing `claude` use the Anthropic SDK,
- all other model names use the OpenAI SDK.

Set `model.provider: auto` in the config to use this name-based routing. Users should provide their own keys/endpoints either through config fields or environment variables:

```bash
# GPT-style models
set OPENAI_API_KEY=...
set OPENAI_BASE_URL=...

# Qwen models through DashScope
set DASHSCOPE_API_KEY=...
set DASHSCOPE_BASE_URL=...
```

Example configs are provided in `configs/gpt_example.yaml` and `configs/qwen_example.yaml`.

## Typical Flow

Install the package in editable mode from this directory, or set `PYTHONPATH=src`:

```bash
pip install -e .
```

```bash
python -m uniui.pipeline \
  --config configs/default.yaml \
  --sample-id 0 \
  --target react_native \
  --screenshot data/screenshots/0.png \
  --grouping-json data/grouping/0_function.json \
  --grouping-image data/grouping/0.png \
  --uied-json data/uied/0.json \
  --uied-image data/uied/0.png
```

The command above documents the intended flow. Before running it in a fresh environment, connect the configured input paths, renderer command, model backend, and package dependencies. See `examples/sample_manifest.json` for the expected sample-level paths.

## Web/HTML Rendering

The Web target is parallel to the mobile targets: use `--target html`, the `prompts/codegen/html_tailwind.md` prompt, and the HTML renderer to capture generated pages with Playwright.

```bash
npm install
node renderers/html-render.js outputs/0/final.html \
  --output-dir outputs/0/render \
  --width 1280 \
  --height 960
```

## React Native Rendering

Create an Expo starter project yourself and make its root screen render `components/generated/GeneratedComponent`. UniUI's renderer overwrites that generated component file for each sample and captures the Expo Web output with Playwright:

```bash
npm install
node renderers/expo-render.js outputs/0/final.tsx \
  --expo-dir path/to/your-expo-project \
  --output-dir outputs/0/render \
  --device iphone
```

See `renderers/README.md` for the command template used by the pipeline.

## Evaluation

Visual metrics:

```bash
python scripts/evaluate_visual.py --input-dir path/to/source_images --output-dir path/to/generated --result-name final.png --csv evaluation.csv
```

HTML code/structural metrics:

```bash
python scripts/evaluate_html.py \
  --source-html-root path/to/source_html \
  --generated-html-root path/to/generated_html \
  --output-csv html_metrics.csv \
  --ignore-struct-tags
```

Both scripts write only new CSV summaries and do not include any existing result files.
