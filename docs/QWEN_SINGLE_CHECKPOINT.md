# Single Qwen checkpoint

## Observed results
- Qwen3.5 4B Q4: simplified JSON 2/4, two fixed examples 4/4 (3/3 actionable), run 48849404047; 474 regression tests passed. Known development data, limited projection. Qwen2.5 fixed examples 3/4, no incremental gain over ordinary parser (4/4).
- Single-model prototype: 19 source-read historical examples, chronological retrieval; one ambiguous previous example removed. Literal facts only; independently checks explicit groups, names, dates, pair numbers, rooms and kind. Fail closed; no schedule application.
- Run 48851963923 logs contain all eight diagnostic responses, summary RAG 3/4 and RAG+context 3/4, 479 tests passed. Workflow was cancelled by superseding guard changes; do not mark as successful CI overall.
- Context availability only one of four posts (20505): historical Excel snapshot 2026-11-27 from aab0f8b5040676aa13ee2fff2b372a8e33157f81 includes four matching group/date rows. RAG alone returned nominative surname; RAG+context also invented lecture type, although source is unspecified. Both rejected. Prefer fixed examples provisionally, keep context separate for identity validation until improved evidence. Do not forgive identity errors or missing kind.
- New guard checks source row identities on historical snapshots only. Run 48852498350 started; regression step passed, full inference not yet confirmed at checkpoint.

## Independent evaluation preparation (local protected reserve)
Full archive 4797 posts, SHA256 1fd7bf7fb02115eec815cb3494e7fadec2bcf5b5848137b12664badfb6659929. Provisional reserve of 400 posts dated 2025 onward, 396 clusters. 425 known exposed IDs excluded (available reports and fixture IDs only; complete prior exposure registry not established). Exact and likely near-duplicate clusters grouped; independent review still needed. 26 posts with empty text retained as unknown, not negatives. First 30 source readings annotated by assistant before inference, not human reviewed; 370 unannotated, no final accuracy claim. Holdout texts and labels intentionally not added to public experiment branch.

## Release gates
Strict full semantic exact >=90% on actionable posts, >=99% correct non-actionable, >=98% application precision on independently verified historical effects; missed/abstained actionable counted as failures. Separate unresolved/attachment cases, coverage, confidence intervals. No claim until 300–500 independently checked labels and complete exposure audit, full schema/adapter and actual replay exist. No QLoRA yet. No production changes.
