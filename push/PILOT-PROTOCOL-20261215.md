# Physical device and closed pilot protocol — 2026-12-15

**NOT authorized to deploy.** Public application, existing Cloudflare bindings, real subscriptions and main remain untouched.

## Stage A — isolation (owner authorization required)
- Prepare a separate HTTPS origin, separate Worker deployment, separate D1 and Queue, separate VAPID pair, separate admin token and rate-limit namespace. Use no production secrets, database IDs, queue names, or deployments. Do not copy real subscriptions. Check that the isolated Worker accepts only the pilot origin and rejects production origin; make source fixtures synthetic. Existing client currently hardcodes production origin/URL or localhost; prepare separate build-time staging substitutions, and verify exact origins with tests before installing on phones. Never activate PUBLIC_PUSH_ENABLED in production. Existing pilot proxy experiment is disabled by default, excludes known production origin and upstream, and is not connected to the client or Worker. Validate its event adapter on actual Yandex runtime, egress to isolated Worker, end-to-end status/sync/remove, privacy and rate limits before use. Configure logging to exclude request bodies, keys, capabilities, endpoints and IPs. CORS is not authentication; use controlled access and a bounded invite enrollment mechanism.
- For real delivery, use only consented devices in the separate environment. Operator creates synthetic schedule change with unique event ID and known group/date, never use production /test or /poll. Prove ordinary users cannot be in pilot audience; before first send inspect isolated DB counts and pilot allowlist. Worker MODE=pilot currently does not enqueue regular events: choose explicit controlled synthetic fixture ingestion in separate deployment and test its isolation; do not turn production mode on to work around this. No existing physical pilot implementation is claimed ready.
- Preflight: migrations on empty D1, no production bindings, public bell hidden, CI green at exact revision, backup and rollback, verify expired events not accepted, no real source dispatch token, no unintended provider sends. Stop on any failure.

## Stage B — physical matrix
Use iOS installed PWA on supported iOS (16.4+), Android Chrome PWA, actual OS versions recorded. On both:
1. First install, permission allow, select one group, status confirmed. Install/update historical staged build and check retained intent.
2. Add second group; generate one distinct synthetic event per group plus an event for an unsubscribed group. Expect only subscribed groups.
3. Repeat with app foreground, closed, screen locked, after reboot, Wi-Fi then mobile, offline then restored (both within and after expiry).
4. Remove one group, verify other still active; remove all, verify no further push; reconnect and confirm no replay before subscription.
5. Rotate staging VAPID key, revoke permission, restore permission; verify no false active state or destruction on transient config errors.
6. Inject duplicate queue delivery, ambiguous ack, temporary provider error, D1 failure and concurrent tabs only in staging. Verify no foreign group, no stale event, no unexplained duplicate.
7. Tap notifications for a different group and date; verify calendar and correct group/date. Generate three consecutive distinct changes; verify each unique event.
8. Repeat staged status/sync/remove through direct route and candidate proxy, from actual Moscow/MO Wi-Fi and mobile operators. Capture DNS/TLS/HTTP errors by stage; no real user data.

Record source UTC, detected UTC, recognized UTC, snapshot UTC, publish UTC, ingest UTC, enqueue UTC, provider accepted UTC, device display UTC, click group/date. Sync clocks and record uncertainty; manually observed display is distinct from service-worker receipt. Use pseudonymous participant codes, no endpoints/owner/key/IP, no unnecessary personal data. Measure all events including missed ones; never silently exclude failures. Report Wi-Fi and carrier separately, platform and route, unavailable windows, number eligible/accepted/received/within 180s. With no automatic device receipt telemetry yet, manually observe device display; automated receipt only after privacy/security review. No automatic invisible receipt pushes.

CSV header:
participant_code,os,os_version,app_version,network,route,scenario,event_id,group,source_utc,detected_utc,recognized_utc,snapshot_utc,publish_utc,ingest_utc,enqueue_utc,accepted_utc,display_utc,expected,observed,duplicate_count,click_correct,error_stage,notes

## Stage C — 7–14-day pilot
3–5 consenting volunteers; include iPhone and Android, different Wi-Fi/mobile providers if actually available. Participants install only pilot URL, agree to synthetic notifications and may withdraw at any time. No consent = no enrollment. Provide simple on/off steps and a contact for reporting errors. At least daily synthetic scenarios distributed across open/closed/locked and networks; do not send at night unless agreed. Keep data only for pilot and analysis, delete after agreed retention.
- Stop immediately on foreign-group notification, real-user delivery, exposure of secrets, unexpected quota cost, unauthorized subscription mutation, or reproducible P0/P1. Disable synthetic event creation and staging queue consumer, set staging kill switch, revoke pilot admin token if needed; remove participants' staging subscriptions on withdrawal. Never mutate production.
- Exit criteria: green exact-head CI, no reproducible P0/P1, all physical matrix cells pass or documented limitation with no release, no wrong groups/duplicates in observed sample, successful enrollment and stable subscriptions. Report observed rates and one-sided exact 95% confidence bounds; with zero failures, 299 independent successes needed to establish lower bound >=99%, 59 for >=95%. Repeated observations from few phones are correlated; pilot cannot establish population 99%. Count missing eligible deliveries in denominator. Source-to-device >=95% in 180s is separate, not implied by provider acceptance.

## Stage D — release and rollback (separate approval)
1. Review exact integration SHA and main diff, all required CI, known risks, physical results and latency evidence. Stop for unresolved significant issues.
2. Confirm actual account plan and free quotas, D1 schema/migrations and compatibility with previous code; encrypted/access-controlled backup of required DB data only. Test restoration on separate database, not production.
3. Prepare previous Worker version, previous frontend build, backward-compatible D1 migration strategy, and queue drain/disable commands; no destructive migration without separate plan. Confirm rollback cannot resurrect opted-out users.
4. Isolated deployment, real physical tests, pilot, review. No automatic public enable.
5. Owner explicitly approves merge/deployment and separately public UI. Roll out gradually; monitor aggregate errors, age of queue, per-provider accepted/rejected/expired, freshness and actual cost. No unnecessary identifiers.
6. On regression, hide public controls/stop new fanout (do not delete existing subscription records), disable sender if unsafe, roll back version only after schema compatibility verified. Existing pending jobs must not replay stale or cross-group notifications. Preserve opt-outs and investigate. Re-enable only after regression tests and owner approval.

## Open engineering gates
- Instrument source-to-device path and distinguish source detection, recognition, publication, queue, provider acceptance and actual display; prove 180s target or document impossibility.
- Build and verify staged frontend/Worker origin, synthetic driver, receipt journal and isolated route, including actual Yandex egress and Cloudflare rate-limit behavior. Current proxy prototype alone is not proof.
- Complete D1 failure/lease races, corruption and randomized client matrix, provider acceptance-before-commit ambiguity, load for 20 and all three groups, account quotas, independent DNS/TLS and mobile carrier checks. No full release readiness conclusion.
