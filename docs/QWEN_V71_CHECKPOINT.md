# V7.1 diagnostics checkpoint

V7 run 48870454620, improved: 14/26 exact, 11/21 concrete, 2/4 negative, 1/1 notice; 13 model calls; 0/8 ID-relation attempts yielded exact legacy answers.
V7.1 run 48872654359: 16/26 exact, 11/21 concrete, 4/4 negative, 1/1 notice; 10 calls; 3 decoded rich outputs, zero exact legacy successes from 9 relation attempts. Five cases explicitly unsupported by legacy scoring. Gains 20172,19504,20467,18550; regressions 19911,20088. Offline on 62 known cases: 39->43, no loss of 39. V7.1 candidate recall on 21 concrete cases 15/21 vs 12/21. Not independent; no release.

V7.1 strict linked-field counts (TP/pred/gold): group 20/22/25; teacher 20/22/24; date 26/28/35; pair 14/18/18; room 19/21/22; subgroup 2/3/4. These metrics count linked role/value with other operation fields, not just unordered fact extraction; five legacy-unsupported posts excluded from these field denominators but counted as exact errors.

V7.1.1 restores explicit multi-date collective transfer, group-wide dated room notices, and explicit same-sequence subgroup transfers as semantic candidates only. Choice now receives group/date-scoped historical Excel rows, no future snapshots. Test preservation of 39 prior offline successes and three observed cases. Expanded 167-example archive development library is provisional; source fingerprint checked on inherited entries, 8 quarantined; no human double review. Optional CLI --library; default frozen replay retains old library. Never reuse these cases as independent holdout. No production writes.
