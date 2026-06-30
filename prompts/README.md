# Prompt Organization

Pipeline code loads every full prompt from this directory. Keep prompt edits here so experiments can compare prompt versions without touching source code.

- `dsl/spec.md`: shared semantic-aware DSL schema.
- `dsl_synthesis/shallow_dsl.md`: page-level group backbone generation.
- `dsl_synthesis/local_dsl.md`: local children generation for a functional group.
- `codegen/*.md`: DSL-to-code prompts for each target backend.
- `refinement/defect_report.md`: image-only comparison prompt run in an isolated LLM call.
- `refinement/*_visual.md`: code repair prompts that consume `{defect_report}` and `{current_code}` only.
- `baselines/*.md`: direct prompting baselines without DSL.

Prompt files may use Python `str.format` placeholders such as `{dsl_spec}`, `{grouping_json}`, `{parent_dsl}`, `{atomic_components}`, `{unified_dsl}`, `{current_code}`, and `{defect_report}`.
