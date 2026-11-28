# Timepad MVP first-launch operations

The feed is source-disabled by default. This document is operational guidance,
not launch approval. Do not enable `TIMEPAD_ENABLED` until the operator has
separately approved the exact image, schema compatibility, asset URL, and
single-instance deployment.

## Preconditions

- Confirm the immutable backend image and source revision match the reviewed
  release, and that its additive V11 migration is compatible with the deployed
  database. Existing Timepad rows remain hidden until a complete observation
  accepts them.
- Publish and verify the three owned assets at
  `{TIMEPAD_ASSET_BASE_URL}/timepad-assets/v1/{it,product,design}.png` over
  HTTPS. The configured base URL has no path, query, fragment, or credentials.
- Keep `TIMEPAD_ENABLED=false` until launch approval. Configure any provider
  token only through the deployment secret store; never place it in a command,
  ticket, log, or this runbook.
- Run exactly one backend instance while Timepad scheduling or admin ingestion
  can run. The admission guard is process-local and is not a distributed lock.
- Before the first migration-capable startup, disable every competing
  automatic deployment or rollback route, including `deploy-production`,
  `promote-dev-digest-to-test-vps`, and legacy deployment/SMTP
  reconfiguration paths. Record the disabled state with the release evidence.
  Only the reviewed `manual-stop` deployment path is authorized afterward.
  This operational restriction is not a security boundary: an operator able to
  run an old script can bypass it. If that path cannot be isolated, do not
  launch.

## Failure handling

The first cutover predecessor does not enforce Timepad visibility. Automatic
binary rollback after V11 may therefore expose stale rows. The first release
must use `failure_policy=manual-stop`; the rollback drill is incompatible and
must remain disabled. Once deployment mutation begins, a failure stops the
backend and reports `manual_intervention_required`. Diagnose manually and
restore service only with a separately reviewed forward image that preserves
the visibility contract.

There is no automatic rollback, database reset, down migration, destructive
restore, or volume removal. A failed stop is an incident, not a successful
recovery. Feed disablement does not immediately hide rows already accepted:
their eligibility expires 72 hours after the last complete accepted snapshot.
For emergency withdrawal, stop the backend.

## Limits and evidence

Discovery requests Timepad's IT/internet category (`category_ids=452`), excluding
children (`379`), without a city filter so eligible online events are discoverable
outside Moscow. The unchanged five-page/500-event limit is global: a larger or
incomplete snapshot fails closed and does not partially update the catalog.

Local venue classification accepts a validated physical Moscow address first.
Otherwise, only an exact trimmed, case-insensitive `Online` or `Онлайн` marker
in the structured city or address identifies an online event, regardless of the
organizer's city. Online entries are stored with the project-authored address
`Онлайн`, `isOnline=true`, and zero coordinates even if Timepad supplies a
point. Physical Moscow entries retain their validated address and source-point
behavior. Empty, ambiguous, near-match, or non-Moscow physical venues are
rejected; title or description prose is never a venue signal.

The independent local policy still requires a professional IT signal and rejects
children/school events, including saved-ID refreshes. Product/UX-only events are
not in scope; an explicit organizer `18+` label is not required. The generic
IT/internet category alone never establishes professional eligibility; a specific
IT keyword in the title or category text is required. Audience matching is
conservative: ambiguous `child`/`children` wording is excluded unless followed
by a recognized technical noun (for example process, coroutine, or props). This
can omit adult events whose audience is unclear; text and provider labels are
not proof of the organizer's actual audience.

The feed fails closed on incomplete snapshots and bounded catalog limits.
No qualifying catalog is not evidence of success; do not invent events or
weaken policy to populate the app. The 72-hour expiry bounds stale exposure
since the last accepted observation, not organizer truth. Repeatedly accepted
misleading facts and already in-flight push sends cannot be recalled.

Saved Timepad rows are requested with explicit `starts_at_min` and
`starts_at_max` date-only values. The bounds are derived in the configured
Moscow zone from the captured run time and every stored saved-event start:
the earlier date is expanded by one day, and the later of the stored dates or
the 180-calendar-day discovery horizon is expanded by one day. One immutable
pair is reused for every saved-ID batch; the existing all-ID completeness
checks and 500-ID cap remain in force. End times do not affect request bounds.

This is a bounded client request strategy, not a guarantee of Timepad's
undocumented date-range behavior or universal reschedule recovery. A provider
rejection or any omitted, unknown, private, or otherwise unavailable saved ID
still fails the entire snapshot: no catalog changes or eligibility refresh
occur, and valid discovery results in that incomplete response are not applied.
An out-of-window reschedule can therefore continue to block all catalog
updates until the provider returns a complete saved-ID snapshot. Omission is
never interpreted as cancellation or permission to delete saved history.

Provider access, credentials, live import, VM use, production migration, and
actual enablement require separate operator authorization. This source change
does not claim those checks have occurred.
