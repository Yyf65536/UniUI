# Reproducibility Notes

This repository is intended to document and release the UniUI implementation logic, prompts, renderer wrappers, and evaluation scripts used by the paper. It is not a fully bundled benchmark artifact.

## Included

- Main UniUI orchestration code in `src/uniui/`.
- Stage prompts for DSL synthesis, code generation, direct baselines, visual defect reporting, and code repair.
- Renderer wrappers for HTML and React Native through Expo Web.
- Evaluation scripts for visual metrics and HTML code/structural metrics.
- A command-template wrapper for external grouping/UIED preprocessing tools.

## Not Included

- Benchmark datasets.
- Generated results, logs, notebooks, screenshots, or CSV files.
- Model API keys.
- The external grouping/UIED tool and its environment.
- A full Expo runner project.

## Dataset Sources

The paper uses:

- Design2Code for the Web benchmark, including screenshots and source HTML used by HTML structural metrics.
- The separately distributed grouping/UIED artifact at `https://figshare.com/s/1bae19e8622feba74445` for the preprocessing stage.

These datasets/tools should be downloaded from their original sources and kept outside this repository or under ignored local data directories.

## Model Configuration

The paper reports results with one GPT-family model and one Qwen-family model. This repository does not include model credentials or endpoint URLs.

The implementation supports name-based routing when `model.provider` is `auto`:

- `qwen` in the model name routes to the DashScope SDK.
- `claude` in the model name routes to the Anthropic SDK.
- otherwise the OpenAI SDK is used for GPT-style models.

Users should provide `api_key` and `base_url` in a private config file or through environment variables:

- `OPENAI_API_KEY`, `OPENAI_BASE_URL`
- `DASHSCOPE_API_KEY`, `DASHSCOPE_BASE_URL`
- `ANTHROPIC_API_KEY`, `ANTHROPIC_BASE_URL`

See `configs/gpt_example.yaml` and `configs/qwen_example.yaml`.

## Recommended Reproduction Order

1. Prepare screenshots and, for Web evaluation, source HTML files if available.
2. Run the external grouping/UIED preprocessing tool.
3. Confirm each sample has:
   - original screenshot,
   - grouping JSON,
   - grouping visualization image,
   - UIED/atomic JSON,
   - UIED/atomic visualization image.
4. Configure `configs/default.yaml` or create a new config for your model and renderer paths.
5. Run `python -m uniui.pipeline` for a small sample first.
6. Inspect `shallow_dsl.json`, `unified_dsl.json`, generated code, rendered screenshots, and defect reports.
7. Run evaluation scripts on generated outputs.

## Visual Feedback Design

Visual feedback is intentionally split into two LLM calls:

1. Image-only defect report:
   - input: original screenshot and rendered screenshot,
   - output: short textual defect report.
2. Code repair:
   - input: current code and defect report,
   - output: revised code.

Renderers only produce screenshots. They do not export component trees or DOM metadata.

## Why Expo For React Native

React Native code is rendered through Expo Web because Expo is practical for CLI workflows: generated TSX can be copied into a prepared Expo starter project, compiled by the project toolchain, rendered without manual simulator control, and captured with Playwright for automated feedback/evaluation.

## Artifact Claim

For a paper artifact or open-source evidence, this repository is suitable for showing:

- the complete UniUI pipeline structure,
- all major prompts separated from code,
- how external grouping outputs enter the pipeline,
- how HTML and mobile targets are generated/rendered,
- how visual feedback is isolated,
- how reported metrics are computed.

To support full numerical reproduction, release or document the exact datasets, model versions, renderer environments, and external grouping/UIED tool configuration alongside this repository.
