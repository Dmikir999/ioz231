# Qwen diagnostics audit — 2026-12-11

## Evidence
- Run 48828310436: 0/8 exact on a development projection, baseline 7/8, six structurally rejected, one semantic mismatch, one unnecessary review. Not a held-out accuracy estimate.
- Four rejected outputs used actual pair values where the decoder expected zero-based indices (20384, 20382, 20383, 19893). The schema allowed arbitrary integers. Several also hallucinated source pairs or merged teacher-specific operations; simply translating the indices is not safe.
- 20505: correct group, surname, date, room and type; wrong date role (destination instead of source) only.
- 20046: scheduled lessons mislabeled transfers, separate teacher/room relationships lost.
- 19962: subgroup propagated incorrectly and a group-specific assignment lost.
- 19869: correctly empty operations but unnecessary review flag.
- Run 48825747227: 0/3 exact, two validation failures, one review; cancellation 20481 was semantically identified but review flag and initials mismatch blocked exact scoring.
- Run 48839425306: no distinct alternatives; no actual Qwen call. 478 regression tests passed. A later candidate branch run 48845593127 failed with KeyError date in a test; do not treat as passed.
- llama.cpp logs show loaded model, completed generation, no context truncation in examined run. Chat template and quantization effect not yet isolated.

## New diagnostic
scripts/qwen_diagnostics.py compares natural Russian, simplified literal-value JSON, and the same JSON with two synthetic examples on four known development posts. No production writes, no external inference API. Plain responses require semantic review; simplified projection is not a full contract, and this small set cannot certify generalization. Run 48846957761.

## Next experiments / gates
1. Compare exact semantic interpretation, schema compliance, unsupported/review, runtime separately; inspect raw responses. Test same model/runtime with official template, and alternative model and quantization under same benchmark.
2. Prefer literal-value extraction, normalize dates and identities in deterministic code. Preserve source evidence and all relationships, independently validate against historical timetable. Never silently accept a corrected malformed answer.
3. Evaluate few-shot then retrieval of independently verified historical examples (chronological split, duplicates and edits grouped). No leakage into test; reserve separate holdout.
4. Compare intent classification, relation extraction, candidate selection (measure oracle candidate coverage before model), and targeted fallback. Compare ordinary parser improvements independently.
5. Consider RuBERT or QLoRA only after diagnosing inference. Report strict full-post exact on actionable posts, missed and false operations, abstentions, net corrections/regressions and Excel application safety. No publication without permission.
