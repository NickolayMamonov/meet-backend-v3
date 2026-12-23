# Backend immutable release publishing

This runbook describes the future-only release controller for
`nickolaymamonov/meet-backend-v3`. It publishes a reviewed release exactly
once; it does not repair, adopt, overwrite, delete, or retag an externally
created release. Android/API fields, TIMEPAD ingestion, idempotent
`(source, sourceExternalId)` upserts, DTO boundaries, Flyway history, and
admin endpoint gates are unrelated product contracts and remain unchanged.

## Authority and protected history

`.release-please-manifest.json` and `version.json` at the exact fetched
`origin/dev` commit are the SemVer authority. The controller is serialized
with the repository release concurrency group, `queue: max`, and
`cancel-in-progress: false`. Every run recomputes its current-action relevant
release-ID set before and after Release Please. Only one positive numeric ID
newly admitted by that invocation can be materialized.

Each before/after release inventory is fetched across all API pages, normalized
from the paginated response into one release list, and schema-validated before
routing or set comparison. An empty inventory normalizes to `[]`; malformed
page or release shapes fail closed.

The permanent no-touch tuple is release ID `368531227`, version `1.1.0`,
tag `v1.1.0`, its four assets, absent ref, package aliases, and attestation
state. The durable
`docs/evidence/MEE2-48-protected-history-v1.json` snapshot and its checksum
cover that tuple and immutable predecessor release ID `367640510`, version
`1.0.1`. Compare canonical bytes before and after every hosted checkpoint.
Any mismatch is a hard stop.

The historical continuation inventory includes release ID `377201468`, tag `v1.3.0`,
version `1.3.0`, and source
`a7abfe04f6852f479291a4710ebdee23e9ae8a34`. Its exact pending draft is the
supported pending state admitted for materialization: `draft:true`,
`immutable:false`, `prerelease:false`, `published_at:null`, zero assets,
an absent tag ref, and exactly empty `$TAG`, `$VERSION`,
`sha-$SOURCE_SHA`, and `latest` registry state. An exact immutable published
object is treated as completed and sent to the normal resolver; absence is
also normal resolution, while every other object or state for this ID fails
closed. It is never deleted, recreated, retagged, or adopted through a
different tuple.

The inventory also retains release ID `421705542`, tag `v1.5.1`, version
`1.5.1`, source `51bac7c8ab8284dfbef7d72d1e6d61e5d61539ce`.
The dated v1.7.2 authority below adds one exact tuple with these same gates.
More than one pending authorized tuple blocks selection.

## Historical recovery records

### December 23, 2026: exact v1.7.2 continuation authority

Operator approved the existing guarded continuation route for release ID
`493798356`, tag `v1.7.2`, version `1.7.2`, source
`4198f8b516789470ab971ab90a0a3ce481c4b717`. Coordinator evidence records
normal controller run `51209163989` creating this empty draft, followed by
a GitHub HTML error during Release Please processing. Owner-authenticated
metadata reads and independent review confirmed a mutable, unpublished,
non-prerelease draft with zero assets. Dev CI `51209163817` succeeded.

The exact tuple is added to both the workflow inventory and helper case.
Current/source version authority, source ancestry, exact pending draft,
absent tag ref, four empty registry aliases, protected history, policy-reader,
exact-source CI, protected environment and publish-last gates apply.
A new normal dev-push workflow run uses this updated source. Delivery belongs
to the parent coordinator; server deployment requires separate authority.

Local source preparation base is
`4198f8b516789470ab971ab90a0a3ce481c4b717`, tree
`92e802bba1f34c4e07afc4477cbaa42428f1b6ad`, in worktree 595.
The source plan adds this one tuple to two inventories, extends existing
fixture/static-contract coverage and records verification here. Reviewer c16
approved the narrow prospective route before operator source authorization;
exact implementation review follows local checks.

- [x] Verify clean tracked base and preserve `.offline-tools/`.
- [x] Record bounded plan, exact authority and concrete code/test/doc paths.
- [x] Add exact tuple and static inventory assertions.
- [x] Extend exact-tuple admission, selector and guard rejection fixtures.
- [x] Run serialized offline fixtures, syntax and whitespace checks.
- [ ] Commit scoped local source and obtain independent exact-final review.

Local verification on December 23:

- Native Git Bash: empty-release continuation fixtures, controller output
  contract and bootstrap verifier PASS. The new tuple admits its exact empty
  draft and rejects tuple/state/asset/tag/registry/ancestry/version drift.
  Published completion and multiple-pending selector cases also pass.
- Fifteen broader offline fixture scripts PASS: continuation classification,
  page normalization, pre-action routing, descriptor resolution/schema,
  registry state, tag refs, protected snapshot, reader credential routing,
  publication tooling routing, post-publication routing, mutation policy,
  current-action freshness, controller queue and artifact-attestation gate.
- Immutable-release policy and proof fixtures PASS. The credential-reader
  fixture skips under native Git Bash for POSIX path semantics; its Ubuntu WSL
  run PASS using the existing local jq adapter and fake transport.
- Changed shell-file syntax, ShellCheck at warning severity and
  `git diff --check` PASS. Default ShellCheck reports informational diagnostics
  for literal shell/jq contract snippets. Local actionlint rejects the existing
  `concurrency.queue: max` key identically on base and edited workflow.
- All fixture transports are local/fake. Release publication evidence belongs
  to the subsequent normal hosted controller and its immutable-proof gates.

Release ID `371012814` was the prior quarantined `v1.2.0` continuation,
with source `9b6d2b06c0336ab8d153564dcf6328e81c4d7b36`. That tuple is
historical evidence only; it is not an authorization for the current
`v1.3.0` continuation.

Release ID `368531227`, tag `v1.1.0`, version `1.1.0`, and source
`36ffd11ea4d35147f1df9c1cafa6a330300c1339` remain permanently no-touch.
Their four assets, absent ref, package aliases, draft state, and attestation
state are protected by the canonical snapshot and must remain byte-for-byte
unchanged.

Release ID `432691220`, tag `v1.7.0`, version `1.7.0`, and application source
`9362e47e64c402d7eb38fd2c7e0420e7b01e78a0` completed the one-time recovery
through run `41726352439` (attempt 1, success). The release became immutable
at `2026-11-03T22:14:50Z`; its image-index digest is
`sha256:511b3561fd87e7c635b07c90b8d75a817c873734befc4779158e7e80b389c636`,
with selected `linux/amd64` manifest
`sha256:9f2950900fac96be9dad62038f9d0fe62dc442ea38e4b04c51841f58cf31a72b`.
This is a closed historical record, not a continuing recovery authority.

## Normal controller routes

1. `action`: invoke the pinned Release Please action, even when the current
   authority is already published. This permits later commits to create the
   next future release PR.
2. `materialize`: only a newly admitted current-action draft with exact tag,
   version, source SHA, numeric release ID, absent release tag ref, and empty
   asset inventory.
3. `completed`: only after Release Please ran and read-only checks prove that
   no release was created and protected history is equal.

A stale draft, partial asset inventory, populated ref, unexpected release,
wrong source, ambiguous release, or malformed response blocks the run before
Release Please or any writer. A terminal partial is left unchanged and
requires separately authorized incident work; a subsequent normal commit does
not authorize adoption.

## Immutable-policy prerequisite and credential order

The repository immutable-releases setting is enabled by a separately approved
repository owner/admin credential. That credential never enters Actions and no
workflow/helper performs a settings mutation.

After infrastructure is merged, provision and install the dedicated GitHub App
`meet-backend-immutable-policy-reader` **only** on
`nickolaymamonov/meet-backend-v3`, with Administration read-only. The hosted
installation uses the registered slug `meet-backend-policy-reader` (App ID
`4596738`) for that same policy-reader application. Metadata read is implicit;
there are no other configurable permissions. Store only the App ID as the
Actions variable `IMMUTABLE_POLICY_READER_APP_ID`. Store the private key only
as the protected release-environment secret
`IMMUTABLE_POLICY_READER_PRIVATE_KEY`.

The resolved order is: (1) owner/admin enables immutable releases under the
separate approval, (2) Actions mints a short-lived single-repository
installation token requesting Administration read, (3) the credential
verifier reads authenticated installation and repository metadata and
normalizes exact effective Administration `read`, implicit Metadata `read`,
and no configurable write permissions, (4) the policy guard performs a
GET-only read and requires `enabled=true`, and only then (5) Release Please
or publication may proceed. Missing, wrong-repository, unavailable,
write-capable, or uncertain credentials fail closed.

The reader token is passed only to GET-only policy guards. Helpers reject
PUT, PATCH, and DELETE before network I/O. Policy guards run at admission,
before every external writer, and immediately adjacent to the final release
PATCH. A prior successful read is never cached as publication authority.

## One-shot publication

The materialization job reruns Backend CI against the exact source SHA,
builds one `linux/amd64` image with only `$TAG`, `$VERSION`, and
`sha-$SOURCE_SHA` aliases, and verifies runtime, OCI provenance, SBOM, and
registry identity. It creates exactly these four release assets in fixed
order:

* `release-manifest.json`
* `image-index.json`
* `image-inspect.txt`
* `SHA256SUMS`

The final release PATCH is publish-last. Before release assets are uploaded,
the workflow creates and verifies a GitHub workflow artifact attestation for
the generated image-index evidence, and records `artifactAttestation:true` in
the manifest only after that gate succeeds. The current tag ref must be absent
before the first writer is admitted. Immediately before the first image push
and each later writer, the job re-fetches policy and the live numeric release.
Immediately before the final PATCH, it again proves
`refs/tags/v1.1.0` and `refs/tags/$TAG` are absent and applies the shared
permanent deny policy. No shell command or writer intervenes between the final
guard and PATCH.

After PATCH, repository-owned release/ref/package/asset/attestation writers
are forbidden. GitHub's server-side automatic immutable-release attestation
created as the expected consequence of PATCH is allowed and is consumed
read-only. The workflow-created artifact attestation is strictly pre-PATCH;
the workflow does not create a post-PATCH attestation. After the single final
PATCH, only bounded read-only observation may wait for `immutable=true` and
the automatic attestation to become visible. Exhausting that bound fails the
run without retrying PATCH or invoking another writer.

## Immutable proof

`scripts/verify-immutable-release-proof.sh` requires the expected repository,
explicit tag `<tag>`, positive numeric release ID, and source SHA. It fetches
the numeric release, resolves the explicit tag back to the same ID, requires
`immutable=true`, and verifies the automatic release attestation. It invokes
each asset check exactly as:

```text
gh release verify-asset <tag> <asset-path> --repo nickolaymamonov/meet-backend-v3
```

An omitted or wrong tag, or a latest release that resolves to an unrelated
release, cannot pass. The normalized proof binds repository, tag, release ID,
source, attestation/bundle identity where exposed, each asset name, API digest,
and downloaded SHA-256. It contains no raw API response or secret. Uploading
the checksummed `MEE2-48-<tag>-immutability-proof` artifact is the only
repository-owned control-plane write after PATCH.

## Terminal partial and rollback

If any external object for the current tuple exists and the run stops, do not
rerun it. Leave the draft and all external objects unchanged. Collect only
allowlisted read-only release/ref/package/attestation evidence and the Actions
run URL,
then open separately authorized incident work. Before any current-tuple external
write, the infrastructure PR may be reverted normally after protected-history
equality is proven. After PATCH, no release rollback or compensating mutation
is part of this ticket.

## Verification

Run `git diff --check`, `bash -n scripts/*.sh`, ShellCheck, the immutable
credential/proof fixtures, release route/schema/mutation/ref/registry tests,
`scripts/verify-release-please-bootstrap.sh --auto-state`, `./gradlew test`,
and `./gradlew clean build` when Docker/PostgreSQL prerequisites permit.
Hosted rollout requires Backend CI plus independent QA, code, and compliance
review. Never record App private keys, tokens, OTPs, JWTs, refresh tokens,
database credentials, or provider tokens in evidence.
