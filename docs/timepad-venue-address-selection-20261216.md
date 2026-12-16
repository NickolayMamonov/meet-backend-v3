# Timepad venue grammar and candidate selection

## Binding and authority

- Worktree: `C:/Users/whysoezzy/.kent/worktrees/mee2-61/595`.
- Branch: `fix/timepad-venue-address-selection-20261216`.
- Base: `e760e3686129c1ce61217d1619c19511b8d419c9`.
- Base tree: `8f3e650fd7ba89b004b3c709a598daaba504af62`.
- Tracked checkout was clean before branching; `.offline-tools/` is preserved.
- An explicitly permitted `git fetch origin dev` supplied the base object;
  normal branch creation selected that exact revision.
- Coordinator authority/evidence:
  `C:/Users/whysoezzy/Documents/meets/meeting-coordination/agent-system/timepad-catalog-readiness-20261216.md`
  and adjacent `timepad-public-complete-result-20261216.json`.
- Authority covers local preparation, tests and independent review. Parent
  owns the plan approval gate before implementation. Live grants are consumed.

## Actual evidence and source findings

The saved public result contains two physical addresses with zero coordinates:
`ул.Волочаевская 5, к.1` and
`Ленинградский проспект, д. 36, стр. 41`.
These are observed input strings. Candidate payloads and proposed test points
will be generated fixtures.

`TimepadVenueMatcher.parseRoad` splits on spaces, accepts улица/ул. only and
returns the road stem with its street type discarded. Compact ул.Волочаевская
fails its stem grammar; проспект is explicitly rejected.
`parseHouse` supports a base number and optional structure; corpus is absent.
`parseCandidate` consumes `address.road` and `address.house_number` as strings.
`select` requires every returned candidate to match the expected venue, eligible
Moscow/Russia exact-point building/venue metadata and identical decimal points.

`IngestionService.runTimepad` currently chooses the first `needsPoint` event.
`MeetingUpsertService.prepareTimepadPoint` calls `geocodeTimepad`, which parses
the address before requesting LocationIQ. Unsupported first addresses therefore
consume the single selection opportunity even though they trigger zero requests.
Coordinate preparation occurs before catalog apply and row locking.

## Proposed implementation, pending independent plan approval

1. Extend the immutable venue identity with explicit road type (STREET/AVENUE)
   and independent nullable corpus and structure components.
   Preserve existing untyped input street compatibility by interpreting a
   missing input road type as STREET. Candidate road type remains mandatory.
   An avenue always requires an explicit avenue marker on input and candidate.
2. Recognize bounded road markers at the beginning or end only:
   улица, ул. (including compact prefix ул.), and проспект.
   Exactly one explicit marker is allowed. Preserve NFC, case and whitespace
   normalization, length bounds, stem restrictions, punctuation rejection and
   the distinction between е and ё. Other road types remain rejected.
   Replace the existing suffix-enumeration parser with the bounded tokenization
   algorithm specified below before enabling selector-wide grammar filtering.
3. Replace the house pair with a typed house identity: base integer, optional
   corpus, optional structure. Keep positive integer/length/leading-zero bounds.
   Accept corpus markers корпус/корп./к. and compact Cyrillic к; support
   `5, к.1`, `5 корпус 1`, `5 к 1`, `5к1`.
   Preserve structure markers строение/стр./стр and Cyrillic с forms, including
   `36, стр. 41` and `36с41`. Permit at most one corpus followed by at most one
   structure. Reject repeated/reordered components, missing numbers, slash
   numbers, house letters, Latin lookalikes and trailing unit/office text.
   The same component grammar parses candidate house_number.
4. Select the first accepted event satisfying both existing `needsPoint` and
   `TimepadVenueMatcher.parseInput(address) != null`, using local parsing only.
   Keep one call to prepareTimepadPoint and at most one geocoder operation per
   complete run, including failed lookups. Preserve accepted-event order,
   incomplete-run behavior, saved-coordinate reuse, interruption handling,
   admission locking, row-lock boundaries and failed-lookup zero fallback.
   Keep geocodeTimepad's own input validation for direct callers.
5. Add generated fixture coverage and run the checks below. Source delivery
   requires an independent review on the final exact commit/tree.

## Parser algorithm and work bound

The existing input parser enumerates delimiters and normalizes/parses each
suffix, allowing quadratic work. The proposed replacement uses these steps:

1. Reject a raw string with more than 4096 UTF-16 code units immediately;
   a valid 2048-code-point input cannot exceed that length. Then validate the
   existing 2048-code-point limit and forbidden control/format/surrogate code
   points in a single traversal. Normalize NFC/case/whitespace once.
   Candidate road and house strings retain their 128-code-point bounds.
2. Consume the existing optional Russia and Moscow prefixes once, with anchored
   comparisons. Lex the remaining string once into tokens for letter/mark runs,
   ASCII digit runs, spaces, comma, period and hyphen. Preserve token positions
   and adjacency so punctuation and required separators remain enforceable.
   Reject every unsupported character. Each token consumes at least one code
   unit; token count is bounded by normalized string length.
3. Locate the first digit-run token. Road stems in this profile contain letters,
   marks, hyphens and spaces only, so the first number is the unique possible
   base-house number. A final `дом` or `д.` introducer immediately before it is
   consumed as house syntax. Consume at most one road/house delimiter comma,
   preserving its surrounding spacing rules. Require a space/comma delimiter
   or a properly delimited house introducer; `Волочаевская5` rejects.
   Parse the road token slice once, recognizing only a single supported type
   at either edge and checking every stem token. Compact `ул.` is allowed at
   the leading edge. Preserve historic reserved-word/type rejection.
4. Parse the house token slice once with a finite sequence: optional introducer,
   base number, optional corpus marker/number, optional structure marker/number,
   end of input. Recognize multi-token dotted markers with fixed lookahead.
   Every number is a positive ASCII integer of at most six digits with no
   leading zero. Reject extra commas, components, tokens or unsupported
   adjacency. Candidate house_number uses this same house-token parser.
5. Candidate road uses the same road-token parser with a mandatory type.
   Materialize the road stem and number/component strings once after validation.
   Retain complete tuple equality and existing candidate/coordinate safeguards.

There is a fixed number of forward passes per bounded string. Each token is
visited a constant number of times, with fixed lookahead and no delimiter
enumeration, alternative split search, suffix normalization, nested rescanning,
recursive parsing or backtracking grammar. Time and temporary storage are O(N)
per string; selector parsing work is O(sum N) across accepted events and stops
at the first supported eligible event. For the existing maximum of 1000
observations this is at most 1000 bounded inputs of 2048 raw code points,
plus a constant number of reparses for the selected event. Oversized strings
reject before normalization. NFC/case output is processed once even when Unicode
normalization changes its length. Limits remain input limits with full rejection;
valid input is never truncated to fit.

## Candidate contract and unverified assumptions

The existing LocationIQ adapter requests addressdetails=1, normalizeaddress=1,
normalizecity=0, matchquality=1, limit=2 and Russian language/country filters.
Its actual candidate contract requires:

- `address.road`: a string containing an explicit supported road type and stem,
  e.g. `Волочаевская улица` or `Ленинградский проспект`.
- `address.house_number`: a string carrying the full base/corpus/structure
  identity, e.g. `5к1` or `36 стр 41`, parsed by the closed grammar.
- Existing country_code=ru, normalized city=москва, matchcode=exact,
  matchtype=point and matchlevel=building/venue checks.
- Existing bounded, finite, nonzero valid coordinates; all returned candidates
  (maximum two) agree on venue and exact decimal coordinates.

No actual LocationIQ response for either observed input has been inspected.
Combined house_number and explicit road-type serialization above are required
supported fixture representations, with live compatibility unverified.
Separate provider corpus/structure fields, numeric JSON house_number, absent
candidate type and alternative road aliases cannot establish the required
identity under this plan. No field guessing or query/transport expansion is
proposed. Existing timeouts, response bounds, spacing, concurrency, retries and
logical operation limits retain their current settings.

Two tradeoffs require visibility at the plan gate:

- Existing untyped street inputs keep their historical STREET interpretation.
  Candidate STREET vs AVENUE equality becomes explicit.
- Local grammar filtering resolves unsupported-address starvation. A supported
  first event whose lookup repeatedly fails can still take the one opportunity
  each run. Cross-run fairness would require a separate selection policy and
  state decision; this plan preserves current deterministic ordering.

## Authorized change proposal

Production:
- `src/main/kotlin/dev/whysoezzy/meet/ingestion/TimepadVenueMatcher.kt`
- `src/main/kotlin/dev/whysoezzy/meet/ingestion/IngestionService.kt`

Tests:
- `src/test/kotlin/dev/whysoezzy/meet/ingestion/TimepadVenueMatcherTest.kt`
- `src/test/kotlin/dev/whysoezzy/meet/ingestion/TimepadIngestionOrchestrationTest.kt`
- `src/test/kotlin/dev/whysoezzy/meet/ingestion/GeocodingServiceTest.kt`

Documentation: this file. Any further source scope needs evidence and parent
confirmation before editing.

## Acceptance and verification

- Parse both exact observed addresses into distinct road-type/road/house/
  corpus/structure tuples. Preserve supported historical street/structure forms.
- Generated candidate pairs accept matching input with eligible metadata;
  road/type/house/corpus/structure omissions or differences reject. Corpus and
  structure cannot substitute for one another.
- Reject unsupported types, malformed/multiple markers and components, controls,
  oversized strings, punctuation, Latin lookalikes and ambiguous splits.
- Add maximal-length adversarial cases: many alternating letter/space tokens,
  many numeric/component-like tokens, a near-valid long road with invalid final
  house component, exact 2048-code-point supported/unsupported inputs and
  2049-code-point rejection. Include supplementary Unicode near the UTF-16
  fast-rejection boundary and preserve existing NFC/е-versus-ё assertions.
  Inspect implementation for the fixed-pass/token-consumption invariant and
  absence of per-delimiter parsing; use a generous aggregate test timeout as a
  secondary regression alarm, with correctness assertions independent of timing.
- Preserve ambiguity checks, decimal-coordinate equality, metadata rejection,
  coordinate validation and zero fallback.
- Orchestration fixtures: unsupported first then supported later selects later
  once; multiple unsupported first entries behave the same; all unsupported,
  online, source-point or reusable-point events cause zero enrichment attempts;
  several supported events cause at most one attempt even when it returns null
  or throws. Incomplete runs cause zero attempts. Original accepted catalog
  contents still reach apply.
- Exercise the maximum observation-size selector with 999 unsupported
  maximal-length addresses followed by one supported event. Assert that the
  final event alone is prepared, preparation occurs once, and the complete
  original snapshot reaches apply. An all-unsupported 1000-event variant
  prepares zero points. Use a generous aggregate timeout to expose accidental
  quadratic suffix enumeration while preserving deterministic selection checks.
- Exercise both actual input strings through generated candidate fixtures in
  GeocodingServiceTest. Parent explicitly confirmed existing local loopback
  fake-HTTP and isolated disposable local PostgreSQL test fixtures are included
  in local test authority. External/provider/production HTTP or SQL, SSH and
  device actions require separate permission.
- Run focused matcher/orchestration tests with Gradle offline and cached JDK21/
  dependencies; capture infrastructure blockers. Run the existing geocoder
  transport suite, broader non-Postgres suite and relevant disposable local
  PostgreSQL integration fixtures with existing project tooling when available.
- Run `git diff --check`, inspect exact scope, commit locally, obtain exact-head
  independent review and report commit/tree/file hashes/results/limitations.

## Checklist

- [x] Read saved evidence, verify clean binding and create base-aligned branch.
- [x] Read matcher, geocoder, preparation, orchestration and relevant tests.
- [x] Draft source-derived bounded plan and explicit candidate assumptions.
- [x] Parent independent plan review and implementation approval. Reviewer c16
  approved plan SHA256
  `ab2c3644793309f0d92d48e59b0fbf4ab30ded7017cc253acc25a8de2fdab33f`
  with zero blockers; parent explicitly authorized implementation.
- [x] Parent confirmed loopback fake-HTTP and disposable local PostgreSQL tests.
- [x] Revise plan after independent review: fixed-pass token parser, linear
  selector work bound and maximal-input/1000-event regression coverage.
- [x] Implement approved source/test scope.
- [x] Verify approved local checks and record limitations.
- [x] Commit implementation and obtain independent exact-source-revision review.
  Final documentation-only revision confirmation is included in delivery evidence.

Implementation checkpoint: the road identity carries explicit STREET/AVENUE
and corpus/structure separately. A forward lexer and first-number split replace
suffix enumeration; finite house parsing consumes at most two ordered
components. Candidate selection filters unsupported grammar locally before
its single preparation attempt. New fixtures cover both observed input forms,
exact candidate mismatches, maximal input and 1000-event scans. All five
source/test paths follow the approved scope.

## Verification results

- Focused offline Gradle test run (matcher, orchestration, geocoder): PASS,
  build 1m5s. A subsequent marker-validation adjustment and allocation cleanup
  were included in the complete-suite reruns below.
- Complete non-Postgres suite:
  `gradlew.bat --offline test -PskipPostgresTests --console=plain`.
  PASS in 41s on final source; 623 tests, 1 skipped, zero failures/errors.
  Earlier full run also passed in 40s.
- Final-source suite reports: matcher 8 tests/0.326s; orchestration
  30 tests/0.173s; geocoder 16 tests/21.519s, all zero failures/errors/skips.
  Maximal-input and 1000-event selector cases are included.
- `gradlew.bat --offline postgresTest --tests *TimepadCatalogPostgresTest
  --console=plain`: environment-blocked. Nine tests failed during Spring
  context initialization because Testcontainers could not find a Docker
  environment. Local Docker Desktop Linux-engine named pipe is absent.
  These assertions therefore require a working disposable local database
  fixture environment for acceptance evidence.
- `git diff --check`: PASS. Existing Kotlin annotation target warnings occurred
  during compilation. Verification used cached Gradle/JDK21 dependencies.
- Tests use fictional candidate coordinates. Actual LocationIQ candidate
  serialization/configuration and factual points for the two inputs are
  unverified. Local grammar filtering preserves one-attempt deterministic
  selection; supported addresses with repeatedly unsuccessful lookups can
  continue taking that opportunity on later runs.

## Independent source review

Reviewer `c16b05bb-b89a-463c-9066-cb2918331d26` approved source commit
`5c6e9334729a696ab3c439372df93fe20ab2566c`, tree
`b1a008eb8c917503645e2dbd503fc788bb6be5be`, with zero blocking correctness,
regression, safety or maintainability findings. Reviewer independently reran
the affected offline matcher/orchestration/geocoder suites: 8/30/16 tests,
all passed; diff whitespace check passed. The PostgreSQL fixture limitation
and unverified actual provider serialization are included in that review.
