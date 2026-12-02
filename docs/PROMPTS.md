# Prompt and configuration inventory

The actual frozen experiment uses prompt builders embedded in the modules below. They replace the retired generic Markdown prompt tree. Concrete recorded text-only requests are in `replication/dsl/prompts/`; schemas with `g04/g05` are bound request instances, not universal fixed group names.

| Condition/stage | Released source |
| --- | --- |
| UniUI mobile shallow/local | `research/paper_pipeline_v1_1/requests.py`, `viewport_v8/producer_v14.py`, `mobile_feedback_v17/schema.py`, `paper_pipeline_v1_1/stage.py` |
| Mobile screenshot-only / raw perception | `research/mobile_paper20_v1/prompts.py`: `CODE_INSTRUCTION`, `baseline`, `code_body` |
| Mobile raw-perception visual feedback | same module: `feedback`; original bounds/orchestration in `mobile228_feedback_v17/run.py` |
| Mobile no visual feedback | shared initial DSL and deterministic compiler in `mobile_feedback_v17/pipeline.py` |
| UniUI mobile visual DSL feedback | `research/mobile_feedback_v17/{repair,transactions,pipeline}.py`, and imported feedback validators |
| HTML structured generation | `research/html50_deepseek_v1/runner.py`, `html_generation_v5/method_v11.py`, imported `method_v6/v9/v10.py`, `paper_pipeline_html_v1/generation_v2.py` |
| HTML image-only | `research/html_generation_v5/image_only_baseline_v1.py`: `PROMPT`, `request` |
| HTML raw perception | `research/html_generation_v5/raw_perception_baseline_v1.py`: `request` |
| HTML raw + feedback | `research/html_generation_v5/ablation_controls_v2.py`: `feedback_request` |
| RN-Web DeclarUI adaptation | `research/mobile_declarui20_v1/prompts.py`, `mobile_declarui60_v1/prompts.py`, `mobile_declarui228_night/job.py` |
| Flutter direct/DeclarUI | `research/mobile_flutter20_v1/direct.py`, `mobile_flutter60_v1/prompts.py`, `mobile_declarui_flutter20_v1/` |
| ArkTS direct/DeclarUI | `archive/arkts60/prompts.py`: native contract plus upstream template substitutions |
| ArkTS DSL backend | `archive/arkts60/compiler.py`, portable `backends/arkts_compiler.py` |

DeclarUI upstream prompt templates are resolved from commit `a4df6254dd81de7e26695f4e5c35922ac3a4dcab`: `Scripts/data_preprocess/component_extraction/component_analysis/prompt_repo/{RN,Flutter,ArkTS}_Split2TypePrompt.txt`, `Scripts/code_generation/utils/prompt_templates/{RN_gpt,Flutter,ArkTS}/FirstPrompt.txt`, and `.../RefineCompileErrorPrompt.txt`. The adaptations specify a one-node/no-edge transition graph, common import/control/callback policy, bounded neutral artwork footprints, transport fields and compiler-only revisions (up to three). Fetch these files yourself under upstream access terms; they are not replaced by invented equivalent wording.

All primary conditions use the paper identifier `deepseek-v4.1-flash-1017`. Historical requested names include `deepseek-v4.1-flash`, and response names include `deepseek-flash`; those strings remain in source and observations. They do not establish immutable provider weights. `configs/revision.json` describes the shared experimental settings; the full observation inventory is `replication/saved/configuration.json`.

Recorded primary requests use low reasoning effort and zero SDK retries. Temperature, top-p and generation seed were not explicitly recorded; they are **unknown**, not temperature=0 or seed=20261118. The latter is an analysis seed. Output caps/ladders and transient/length retries are separately recorded. Raw-feedback ceilings are conservative logical bounds rather than matched actual cost. No-feedback and feedback share the same initial structured outputs.

## Schema and validation layers

Native transport schemas encode sparse optional fields with explicit nulls. `research/mobile_responses_v5/schema.py` decodes declared optional-null absence. Wire validation and source-owned root binding use `viewport_v8/owned_root_wire.py`; canonical semantic checks use `viewport_v3/contracts.py`, `viewport_v4/contracts.py` and `viewport_v8/pre_render.py`. Typed style narrowing is retained in `mobile_feedback_v17/schema.py`.

The supplied concrete schemas cover mobile shallow/local, native transport, canonical trees and HTML local output. `replication/dsl/field_inventory.json` lists allowed fields by node kind. `scripts/check_dsl.py` executes all 42 saved valid/invalid probes, including root ownership, graph structure, style types, bounds, depth, cardinality, gradients and exact canonical replay. It compares newly observed pass/fail outcomes against the saved expectations rather than merely counting archived successes.
