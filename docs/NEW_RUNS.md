# New generation runs and model services

The public replay commands never call a model. New generation requires the reader to arrange service access, prepare authorized sources, and explicitly choose a budget. Do not run archived study coordinators to recreate expired dispatch windows or authorizations.

The reusable mobile API is `research/mobile_feedback_v17/pipeline.py`:

```python
import sys
from pathlib import Path
sys.path[:0] = ['research', 'src']
from mobile_feedback_v17.pipeline import generate_page, compile_checked

# Prepared, source-bound structures described in INPUTS.md:
# entry: receipt + preflight groups/topology/canvas
# evidence: validated source text/font advances for all groups
# client.call(logical_call, body, bindings) -> (JSON response text, metadata)
# The reader provides the transport implementation and credentials.
result = generate_page(client, 'deepseek-v4.1-flash', page_id,
                       entry, evidence, Path('outputs/new-page'))
```

`client.call` receives the exact generated structured request and image bindings; the source pipeline performs shallow batching, local batching, one logical structural correction per stage, validation/composition and deterministic RN emission. The legacy request alias above is part of the frozen policy; document the actual service model identifier and returned identity in every new run. The paper's formal identifier is `deepseek-v4.1-flash-1017`. If the provider no longer supplies the historical model, a new run is a new-model replication, not an exact endpoint reproduction.

The original transports, retry and length-ladder implementations are included for audit, but may require historical `httpx2` adapters, dispatch files, cached preparation and run-root artifacts. Reader-written transports can consume the canonical request builders, recording every physical attempt and preserving failure semantics; they must not silently treat a new transport or model version as frozen historical execution. `paper_pipeline_v1_1/requests.py` includes canonical, official JSON-object and legacy text/image encodings. Official OpenAI credentials must only be sent to `https://api.openai.com/v1`; do not reuse them with archived third-party endpoint constants.

For HTML, the exact prompt/compiler/control chain is indexed in PROMPTS.md. The bound cohort schedulers (`html50_deepseek_v1`, `html484_deepseek_v1`) retain source hashes, common source preparation, typography/compositor checks, retry gates and arm-specific feedback rules. Recreating that full historical run tree requires the obtained benchmark, source-only grouping/OCR/font preparation and the recorded release manifests. The offline package reproduces its measurements without claiming that a one-line fresh HTML study launcher exists.

For baselines, use the same source viewport/import/resource policy. Image-only receives the screenshot and canvas only. Raw perception adds the complete original perception outputs, not curated DSL evidence. Raw+feedback uses its recorded cap and retains the latest renderable visual iteration, rather than selecting the best metric score. No-feedback shares the initial structured output. DeclarUI uses its upstream templates and detection stack with the documented single-page harness substitutions. Keep retries, compiler revisions, physical requests and logical generations distinct.

A new run should write responses, validation reports, canonical DSL, emitted code, renders and metrics separately in its own output directory. Bind source hashes and transforms before model calls. Do not overwrite frozen observations, drop invalid sources, fabricate unknown settings, or add new endpoints to the saved analysis and call them historical results. No fresh paid model-generation run was performed for this release.
