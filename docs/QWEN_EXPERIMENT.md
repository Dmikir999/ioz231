# Qwen hybrid — phase 1 (read-only)

No changes to production, frontend, existing update workflow or published snapshots.
The experimental workflow runs only on feature/qwen-hybrid, without secrets or write permissions.
It downloads pinned Qwen GGUF shards and CPU llama.cpp, checks SHA-256, caches weights, and processes three existing real labeled notices. No paid API or local computer needed.

The output is a candidate (never an executable operation). Literal evidence, type and shape checks are necessary, not sufficient for semantic correctness. The existing parser remains independent. The benchmark reports a selected-field projection, NOT the final full semantic accuracy. Known fixtures are development data; no claim of independent 90% is allowed. No automatic application, result cache, or live replay yet.

Next gates:
1. Confirm real inference, runtime and memory; extend benchmark to development examples with negative cases, edited relative dates, subgroup and assignment semantics.
2. Freeze independently labeled chronological holdout (at least 500 posts, duplicates/revisions kept together); compare baseline, AI, hybrid and rejection rates. Count unparsed and abstentions as failures on actionable posts.
3. Build context-aware contract adapter and validate with existing reconciler, historical workbook and operation scope; test simulation in a separate read-only workflow.
4. Only after independent >=90% complete semantic accuracy, <=1% erroneous application and no regressions: request permission for opt-in production integration.

## First real CPU run (48825747227)
465 Python tests passed, weights/runtime verified, 4.59 GB cached. Three known development posts: baseline 3/3 selected-field exact, AI 0/3 (two validation errors, one review). Times 54.72, 28.04, 69.71 seconds; approx 6.2 tokens/s. This is a feasibility success, not a quality success. V2 includes date candidates, stronger quote and surname instructions and raw candidate diagnostics. No relaxation of validation.
