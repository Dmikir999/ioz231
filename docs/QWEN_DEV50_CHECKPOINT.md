# Qwen expanded development checkpoint

## Evidence
- Run 48852498350: 480 regression tests passed; Qwen3.5 4B with RAG and with historical Excel prompt context both 3/4 exact; three candidates validated. Context in the prompt could invent a lesson kind absent from the source. Keep Excel for independent checks.
- Frozen development set: 50 archived posts from 2024, 24 concrete changes, 11 unspecified changes, 15 negative. Source-read preliminary labels by assistant, no independent human review; whitespace transcribed and one job contact block redacted. One unsupported concrete case remains an error. This set is development-only, not final holdout.
- Run 48854724290 fixed examples: 31/50 (62%), concrete changes 5/24 (20.8%), negative 15/15, unspecified 11/11. Existing-parser projection 12/50 is not production accuracy: all negative cases scored incorrect under current projection; all-group archive scope differs from live schedule scope and projection omits supported operation fields. Do not claim production superiority.
- RAG at checkpoint: 29/40 completed, concrete 4/15, negative 14/14, unspecified 11/11; ten cases pending. See run for final logs.
- Main errors: copying new pairs into old pairs, omitted rooms, misclassified instead-date appointments, subgroup/scope confusion, invented fields, missed pending and remote changes.

## V3
One Qwen only; required literal lists including empty arrays; closed lesson-kind vocabulary; explicit roles and instead-date rule; three chronologically retrieved examples from 37 source-read historical labels. Narrow text-evidence repair evaluated separately before/after. Run 48856273341 started; results not yet certified. V3 still cannot represent every archive relation (e.g. complex multi-date mappings, mixed unspecified plus concrete, some teacher replacements); avoid automatic application. Same development set reused for tuning, not independent test. No fine-tuning or publication.

## Reserved evaluation
400 candidate posts in local reserve, 70 preliminary source readings (46 actionable, 11 negative, 9 unspecified, 3 unavailable, 1 needs full annotation); 330 unannotated. No independently human-reviewed labels or verified application effects yet. Final release targets 90/98/99 remain open. No UI or main changes.
