# V8 / V8.1 checkpoint — no deployment

Base: 9a03629de141a248752670fc5ada25655ba62878 (V7.1.1).
V7.1.1 run 48874121245: 19/26 exact (14/21 concrete), seven model calls, zero net improvement versus offline. Remaining errors:
- 19591: first-arm room and subgroup incorrectly inherited by second teacher. Fixed by strictly bounded deterministic local appointment grammar.
- 19776: collective transfer without unique source-destination bijection. Requires rich scope representation, not guessing.
- 18534: mixed concrete and notice; no unique explicit date.
- 18674: mixed concrete and notice across four group sections.
- 19384: recurring end plus remaining appointments.
- 19897: exact time and consultation missing in legacy format.
- 20319: appointment vs room change, gold follows convention, not uniquely supported by text.
Five legacy unsupported cases count as errors, not exclusions.

Development-only library: 167 distinct IDs, 111 concrete, 29 notices, 27 negative; 8 quarantined in V7.1.1. Labels provisional, not independent gold. V8 retrieves 2–3 same-question examples only if unique legacy gold choice exists, excludes current ID, near copies, future revisions; does not certify all labels.

V8 code is shadow-only. Existing deterministic decisions are preserved. No relation-generation fallback, only fixed candidate index, no edits by model. V8.1 permits scope redistribution of one fact across fixed arms and a single appointment/room role question. Excel is scoped and screened by pre-publication snapshots; absent data never votes. The rich schema redesign is not completed.

First matched experiment run 48881097306 (commit b6cc02a7419ead41ee6d2b806b7b4e94f9d636d0): 554 tests passed; all four modes 87/112, zero questions, one correction (19591), no regressions. V8.1 run 48881311917 (commit 82b2ea357d089fc4ab4a1c81ea388dac6f351b13): 554 tests passed. 112 distinct known development cases from dev50, new40 (36), new30 (26); 70 concrete, 27 negative, 15 notice, 12 unsupported. This is NOT a fresh 100 difficult posts benchmark or independent holdout.
| Mode | Exact | Concrete | Negative | Model calls | Processing seconds |
|---|---:|---:|---:|---:|---:|
| V7.1.1 offline baseline | 86/112 | 49/70 | 22/27 | 0 | not measured |
| V8.1 rules | 87/112 | 50/70 | 22/27 | 0 | 0.361 |
| V8.1 Excel | 87/112 | 50/70 | 22/27 | 0 | 0.4169 |
| V8.1 Qwen | 87/112 | 50/70 | 22/27 | 4 | 15.1803 |
| V8.1 full | 88/112 | 51/70 | 22/27 | 4 | 53.0912 |
All modes zero regressions vs old deterministic exact cases. Full mode gain ID 20359 is convention-only, excluded from example library for ambiguity; does NOT establish real Qwen improvement. No historical Excel context was available for any of the 112 cases: no estimate of real Excel effect possible. Qwen token counts 1115 vs full 1850; measured server peak RSS 7109424 kB and 5644700 kB respectively. Runtime excludes model startup. No paid API. Additional two V8.1 unit tests committed separately.

Blockers: only 51 distinct posts across current three checked-in group files; full 4797-post archive not present in the inspected V7.1.1 tree. No matching historic base snapshots covering these 112 cases. No verified independent 300–500 case labels or effect labels. Direct git network unavailable in execution container; GitHub connector used for writes and CI evidence. Independent claims must wait for real blinded labels, immutable source/label hashes and historical Excel snapshots. Development IDs, near duplicates, prior evaluation IDs, edited versions and example library must be excluded from a new reserve. Separate semantic exactness from applied-change precision, coverage and true negative recall; abstentions are not correct concrete recognition. No production writes or merge. 90/98/99 targets not reached or certified. Keep model off by default until a positive verified paired result; prioritize deterministic rich scope schema and independent labeling.
