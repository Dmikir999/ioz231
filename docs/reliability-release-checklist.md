# Reliability release gates

- Record exact candidate SHA and current main SHA. Require successful Architecture checks and VK parser shadow tests on the candidate and recheck if either code changes.
- Independently label original unseen VK posts before inspecting parser output. Report sample size, exact field matches, false applications, missed changes and review outcomes separately. No automatic application with ambiguous evidence.
- Check actual IOZ-231 cases separately from other groups; do not remap groups for accuracy scoring.
- Verify Safari/PWA on physical iPhone: date, filter, swipe, scroll, pull refresh and background refresh.
- Do not merge while any critical regression or required gate is unresolved.
- Before merge record last verified production code SHA and published schedule metadata. Merge only after checking current main and candidate compatibility.
- Verify deployment and public schedule against committed snapshot; verify source status and applied changes.
- If regression occurs, revert the integration merge using a new commit (no force push); preserve subsequent verified schedule data and source history. Resolve any conflicts explicitly, run CI and verify redeployment. Never blindly restore old schedule JSON.
- Git commit is the production snapshot boundary. A failed runner must not push partial files; local multi-file replacement is not a transaction.
- Monitor next scheduled updates; GitHub cron latency is not guaranteed.
