# Adaptation checkpoint 2026-12-11

Completed real CPU runs:
- Indexed baseline Qwen2.5 7B Q4: 0/4 on the identical diagnostic subset (0/8 on full previous development set).
- Literal-value JSON: 1/4 exact (0/3 actionable), 48846957761.
- Literal JSON with two synthetic examples: 3/4 exact (2/3 actionable), 48846957761. Normalizing only `практ` to `практика` yields 4/4 on these stored outputs; this post-hoc check is not independent validation.
- Historical retrieval of 2 examples from 10 manually source-labeled texts: 3/4 exact (2/3 actionable), 48848360764. The fourth output correctly splits both teachers and rooms but uses nominative surnames. RAG has not beaten fixed few-shot on this subset; do not silently forgive identity errors.
- Ordinary parser: 4/4 on this subset. No demonstrated incremental production benefit.
- Unconstrained natural-language replies: room notice and non-actionable notice correctly understood; both transfer notices hallucinate original pair numbers, and do not consistently preserve kind. Not merely an encoding issue.
- 474 existing regression tests passed on both completed new workflows. No Excel/application checks on the simplified output.

New model comparison workflow uses Qwen3.5 4B Q4, same cases and prompt modes. Result not yet established. Historical examples are not independently reviewed, and retrieval is a development prototype with no near-duplicate holdout guarantee. No fine-tuning until a larger representative labeled set and comparative evidence justify it. No frontend or production changes.
