# Saved-result reproduction packet

This packet reproduces exploratory analysis of the recorded HTML and mobile experiments. It does not call a model API, render a new endpoint, alter a frozen experiment, or estimate repeat-generation variability.

Use Python 3.12 with NumPy 2.3.5, then run:

```sh
python analyze_saved.py
```

The script reads `analysis_input.json` and writes `analysis_results.json` in the same directory. It uses 10,000 deterministic paired bootstrap resamples per comparison, retains all14 metrics, and checks 112 primary sample sizes/mean differences against the frozen reports. Exact two-sided sign tests use Holm adjustment across56 comparisons separately in each domain. Confidence intervals are pointwise and do not account for application/site clustering; sign tests and mean intervals address different quantities. Source/provider sensitivity analyses are descriptive and post hoc.

`analysis_input.json` contains normalized scores, request records, configuration evidence, and reference summaries. `source_bindings.json` identifies source file hashes; `method_binding_manifests.json` preserves the recorded experimental code/data bindings with the repository root normalized to `$EXPERIMENT_REPO`. `configuration.json` distinguishes observed settings from missing provenance. Internal run identifiers remain here for traceability, rather than as method names in the manuscript.

The HTML accounting includes the retained50 and continued434 request histories. The mobile analysis covers model requests for all 228 screens. For the first 85 screens, all 425 screen–condition records were matched to the final evaluation by status, metrics, render path, and image hash when available. The archived direct controls contributed 486 requests. The structured runs contributed 113 requests for the first 20 screens and 404 for the next 65. The final deterministic replay on the first 20 screens made no additional model calls. The other 143 screens contributed 1,792 requests, including resumed work. Request IDs are unique across these histories, and all 2,795 mobile requests have token and service-time records. Cached OCR and UI detection and page rendering are outside the inference totals. Token values absent from the logs remain unknown. Service time is measured per request; concurrent request times cannot be summed into elapsed page latency. Neither domain has verified billed USD amounts.

No verified app/site cluster map or repeated-generation records are supplied. These development-exposed observations cannot establish held-out generalization, an isolated DSL causal effect, native-device fidelity, same-design cross-backend transfer, or developer-editing benefits.

This saved-result packet is included in the public revision replication package. Current clean-checkout checks and the limits on new generation/native environments are documented in ../../docs/VERIFICATION.md and ../../REPRODUCIBILITY.md.
