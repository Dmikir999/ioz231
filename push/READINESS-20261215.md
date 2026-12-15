# Push readiness checkpoint — 2026-12-15

Status: NOT approved for public release. No production deployment or notification sending authorized.

## Integration
- Main baseline: `93b1b954d72c9ac873b9da7d5ca253cc0295718e`.
- Original PR #98 head: `e776c0ae3a49810247bf30f2b9b0941a5992954b` (39 commits ahead, 89 behind).
- Compared blob hashes at merge base, main and fix head: all ten changed paths were unchanged on main (two added tests absent on main). Transferred all ten, changing only the branch selector in CI to target the integration branch.
- Main app.mjs retains PUBLIC_PUSH_ENABLED=false; loopback push tests remain possible. Main schedule and group-selection changes preserved.
- Original PR Architecture checks and VK parser shadow tests reported success; no independent rerun on integrated revision yet.

## Open risks (static review, not reproduced)
- P1: provider acceptance followed by crash before DB commit: expired sending lease can cause duplicate submission. Check stable event identity, notification tag and deduplication semantics; exactly-once delivery cannot be inferred from provider response.
- P1: enqueue after DB state change: crash or sendBatch failure leaves queued jobs until lease expiry (3 minutes), threatening latency target. Verify recovery with fault injection, ambiguous enqueue outcomes and expiry.
- P1: source freshness: main snapshot timestamps show roughly 30-minute gaps in recent commit, not proof of detection cadence; measure actual source-to-device time. GitHub scheduled workflows do not guarantee low-latency execution.
- P1 external: physical iOS/Android delivery, Russian residential/mobile HTTPS and authenticated subscription flow unverified.
- P2: provider-wide pause for 429/401/403; verify whether one subscription error can suppress otherwise healthy recipients.
- P2: verify production quotas, current database migrations, mode and queue configuration before any rollout.

## Next checkpoint
1. Run isolated CI on integration PR and inspect job logs, test counts and failure details. Do not treat inherited PR checks as integrated evidence.
2. Reproduce open risks with D1/queue fault injection before changing runtime behavior. Test stale leases and races, provider acceptance/commit gap, cross-group membership changes, expiry and retry bounds.
3. Test physical iOS installed PWA and Android Chrome on consented devices only, using isolated endpoints/queues/data. Record source, publish, ingest, enqueue, accept and device receipt timestamps; separate accepted vs displayed. Test upgrades, offline/recovery and permissions. Measure multiple Moscow/Moscow-region ISPs; GET alone is insufficient.
4. Release only with owner approval, verified backup/rollback compatibility, isolated pilot and measured acceptance gates. Keep public UI disabled. No main merge or production rollout.

Local git clone failed due to DNS/network isolation. GitHub connector used for file-level integration. No local or physical device tests were executed in this checkpoint. No new runtime fix beyond integration claimed. No percentage of delivery reliability established.
