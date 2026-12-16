# Transaction Classification — Security and Privacy Design

**Version:** 0.6 (draft)  
**Date:** 2026-12-15  
**Status:** Proposed design; implementation and verification pending  
**Scope:** Local-first MVP (P0), shared workspaces (P1), optional hosted deployment and AI (P2).

> **v0.6 baseline:** P0 reads CSV and writes CSV and QIF; additional formats are extensibility candidates, not commitments. The local authenticated, offline workflow is the release boundary. See the [documentation index](README.md) and [Open Decisions](Open_Decisions.md) for provisional design defaults and validation gates. All documents remain design drafts; no implementation or compliance claim is implied.

## 1. Purpose and companion documents

This document defines the security boundaries, privacy controls, threat model and release gates for the open-source financial transaction classification engine. It supplements the v0.6 Requirements, Technology and Standards, System Architecture, Database Design, API Specification, Taxonomy Design and Engine Design documents. It resolves several deferred security design questions as proposals; it does not silently change the companion contracts. The requirements FR-001–038 and NFR-01–12 remain authoritative. No controls described here have been implemented or verified.

Goals: preserve confidentiality of bank statements and derived data, prevent unauthorized changes to financial facts and classifications, make recovery reliable, minimize collection and transmission, and keep the core application usable offline. Security must not require a paid service, AI provider, or cloud account.

Non-goals: protecting an unlocked machine from its administrator or malware with equivalent privileges; bank connectivity or payment initiation; claiming regulatory certification; guaranteeing secure erasure from arbitrary hardware; supporting public hosting in P0. This is not a payment processor and should not collect card security codes or online banking credentials.

## 2. Standards and verification approach

| Reference | Application |
|---|---|
| OWASP ASVS 5.0 | Applicable control checklist; target applicable Level 2 controls before hosted/multi-user release |
| OWASP API Security Top 10 | Object-level and function-level authorization, resource limits and API inventory |
| OWASP Top 10 | General application risk awareness |
| STRIDE | Threat elicitation at trust boundaries |
| Twelve-Factor App | External configuration, explicit dependencies, disposable processes and safe logging |
| RFC 9457 | Consistent, sanitized API errors |
| RFC 9110 | HTTP semantics, preconditions and status codes |
| OWASP password storage guidance | Argon2id through a maintained library if password authentication is adopted |
| SPDX or CycloneDX | Software bill of materials |

ASVS is a verification framework, not a certification claim. Maintain a control register with reference, applicability, owner, implementation location, test evidence and exception rationale. Pin exact checklist version in the repository. Use documented exceptions rather than marking unimplemented controls as passed.

## 3. Data inventory and privacy classification

| Data | Sensitivity | Handling |
|---|---|---|
| Public merchant names, reference codes, original starter templates | Public, subject to licensing | Versioned packs; redistribution only with verified rights |
| User identity, workspace membership, account labels | Private | Authorized access only; minimize identifiers |
| Original statement files, source rows, descriptions, amounts, dates | Highly sensitive | Private storage, workspace isolation, no telemetry |
| Rules, reviews, transaction-code assertions, export mappings | Sensitive | Workspace scoped; may reveal spending behavior |
| Embeddings, prompts, model outputs, training data and learned statistics | Highly sensitive | Same protections and deletion obligations as source records |
| Session tokens, passwords, signing keys, DB credentials | Secret | Never log or export; restricted storage and rotation |
| Operational logs and metrics | Internal; potentially sensitive | Allowlisted fields, limited retention |
| Database dumps, artifact backups and exported CSVs | Highly sensitive | Encrypted backup, authorized retrieval, expiry |

A public merchant pack must not contain personal aliases, account references, source transaction examples, private embeddings or user-specific corrections. A merchant name alone may be public, but a person's relationship with that merchant is private. Transaction history may reveal sensitive personal characteristics even without explicit identity fields. Do not collect or infer such characteristics for profiling.

## 4. Trust boundaries and deployment

```mermaid
flowchart LR
    B[Authenticated local browser] -->|Session and CSRF| A[FastAPI / React origin]
    F[Untrusted statement or pack] --> A
    A --> D[(Private PostgreSQL)]
    A --> S[Private artifact storage]
    W[Worker inside the application] --> D
    W --> S
    W -. opt-in local inference .-> M[Ollama]
    D --> K[Encrypted backup destination]
    S --> K
    A -. explicit download .-> X[External budgeting application]
```

P0 binds the published application port to `127.0.0.1` only (IPv6 loopback only if explicitly configured). Containers may listen on internal interfaces; database and model ports are not published to the host by default. Same-origin production UI avoids unnecessary CORS. Development origins are explicit and never carried into production. Validate Host against configured local names and Origin against the exact configured origin; do not trust arbitrary forwarded headers. Loopback is not a substitute for authentication. Do not use host networking or mount the Docker socket. Use separate persistent volumes for database and private artifacts, outside web roots.

P1 shared access requires secure transport for non-loopback connections, reviewed authentication and authorization, and tenant-isolation tests. P2 public hosting requires a separate deployment profile, HTTPS, controlled reverse proxy, rate limiting, encrypted storage/backups, operations ownership and independent review. Merely changing the bind address must not enable public mode; refuse unsupported exposure configurations at startup.

## 5. Local authentication and session lifecycle (P0)

Proposed bootstrap: an explicit interactive administration command creates the first local owner only when no owner exists. It prompts for a password without echoing it; never accept secrets as command-line arguments or write them into logs. Run the command through the release environment (for example, `docker compose run --rm app ...`). Serialize bootstrap in a DB transaction to prevent competing owners. No default password, public registration, or unauthenticated setup endpoint. Provide a similarly explicit local reset command, restricted to operators with deployment access; reset revokes all existing sessions. Document Windows-friendly instructions. OS/host administrators remain within the trusted computing base.

Use a maintained password hashing implementation with Argon2id, random salts and parameter versioning; tune resource requirements on supported hardware. Require a minimum proposed 15 characters for password-only authentication, accept long passphrases and password-manager paste, avoid arbitrary composition rules, and rate-limit authentication. Do not store plaintext or reversible passwords. Use generic authentication errors. No cloud identity is required for P0.

Generate opaque session tokens with at least 256 bits of cryptographic randomness; store only token digests and server-side metadata (user ID, creation, last activity, expiry, revocation). Rotate on login and privilege changes, revoke on logout and password reset. Browser cookie: HttpOnly, SameSite=Strict, Path=/, host-only (no Domain), Secure whenever HTTPS is used. Local HTTP is a deliberate loopback-only exception; do not claim it provides transport encryption. HTTPS deployments use a `__Host-` cookie where supported. Never store session tokens in localStorage or URLs. Use a per-session synchronizer CSRF token, returned through the authenticated session endpoint with `Cache-Control: no-store`; require it on unsafe requests, validate Origin and reject cross-site requests. Login also requires strict origin validation; reject ambiguous or missing browser origins on unsafe operations unless a separately reviewed non-browser authentication path exists.

Proposed defaults: 30-minute idle timeout, 12-hour absolute lifetime; configurable with documented risk. Rate-limit login by principal and client context with bounded backoff; avoid permanent lockout. Session expiration is checked on every protected request. Do not let background polling indefinitely extend idle time; define activity semantics explicitly. P0 does not expose personal API keys. P1 evaluate local accounts versus OIDC; OIDC, if selected, uses a maintained implementation and authorization code flow with PKCE, state and nonce. Hosted deployment should require MFA for privileged operators and evaluate MFA for users.

## 6. Workspace authorization and database isolation

Every request must establish authenticated principal, workspace membership, action permission and resource ownership. Treat route IDs, request bodies, pagination cursors, filters, artifact IDs and job identifiers as untrusted. Use an explicit `AuthorizedWorkspaceContext` in application services and repositories; never infer authority from a client-supplied ID. Public taxonomy releases are read-only to ordinary users; private assertions and mappings remain workspace scoped.

| Operation | P0 owner / P1 owner | P1 member (proposed) | Non-member |
|---|---|---|---|
| Read transactions and review queue | Allow | Allow | Deny |
| Import, classify, confirm/correct | Allow | Allow | Deny |
| Manage categories, payees and workspace rules | Allow | Deny by default; evaluate delegation | Deny |
| Export/download financial data | Allow | Deny by default; explicit future permission | Deny |
| Manage memberships and workspace settings | Allow | Deny | Deny |
| Purge workspace, restore backup | Owner with reauthentication; restore also requires operator | Deny | Deny |
| Install global community/reference releases | Deployment operator only | Deny | Deny |

Use 401 for unauthenticated requests, 403 for forbidden actions on accessible resources, 404 for foreign-workspace or nonexistent resources. Do not expose existence through counts, error details, timing-sensitive lookups or exports. Apply the same policy to bulk endpoints, search, job progress and downloads. If role changes or membership revocation occur, queued privileged jobs must not continue under obsolete authority; recheck before execution and sensitive commits, cancel/fence when access is withdrawn.

Database controls: composite workspace foreign keys and scoped uniqueness constraints, bound SQL parameters, least-privilege runtime role without schema ownership or superuser rights, separate migration/backup roles, no public DB access. P1 proposes PostgreSQL RLS as defense in depth: transaction-local workspace context, policies on all private tables, non-owner runtime role without BYPASSRLS, explicit tests for connection pool reuse and missing scope. If FORCE ROW LEVEL SECURITY is used, test owner and maintenance paths separately. RLS does not replace application authorization. Do not let workers use broad unscoped queries for private payloads; queue claiming may use narrowly privileged metadata access followed by workspace-scoped execution.

## 7. Threat model (STRIDE)

| ID | Threat / category | Boundary or asset | Primary mitigation | Phase |
|---|---|---|---|---|
| T01 | Spoofing local owner | Browser/session | Explicit bootstrap, password hashing, session expiry and rotation | P0 |
| T02 | Cross-site requests or DNS rebinding | Local HTTP | Host/Origin allowlists, CSRF, same-origin cookies | P0 |
| T03 | Tampering with another workspace | API/DB | Scoped queries, composite FKs, authorization tests; RLS in P1 | P0/P1 |
| T04 | Repudiation of category edits | Review workflow | Append-only decisions, actor/revision, compensating undo | P0 |
| T05 | Disclosure via logs or errors | Diagnostics | Allowlisted structured events, sanitized errors | P0 |
| T06 | Denial of service by oversized file | Upload/parser | Stream limits, row/field quotas, bounded workers | P0 |
| T07 | SQL injection or regex exhaustion | Rules and search | Bound parameters, typed DSL, restricted regex engine | P0 |
| T08 | Formula injection or stored XSS | Export/UI | Safe CSV mode, escaped rendering, CSP | P0 |
| T09 | Path traversal or unauthorized download | Artifact storage | Generated IDs, private paths, authenticated streams | P0 |
| T10 | Background job overwrites review | Job/transaction | Single worker, revision and lock checks, atomic writes; leases and fencing before a second worker | P0 |
| T11 | Malicious reference or merchant pack | Community boundary | Declarative schema, pinned checksums, provenance, preview | P0/P1 |
| T12 | Prompt injection and data exfiltration | Optional model | No tools/network, bounded input, validated outputs | P2 |
| T13 | Backup theft or incomplete purge | Storage | Encryption, restore tests, retention and purge manifest | P0 |
| T14 | Dependency compromise | CI/release | Lockfiles, scanning, SBOM, scoped CI permissions | P0 |
| T15 | Elevation through admin endpoints | Hosted/shared environment | Role policy, reauthentication, independent security review | P1/P2 |

Residual risks include compromised hosts, misleading bank data, ambiguous purchases, previously downloaded exports and copies held outside application control. Track severity and owners in the threat register; revise at changes to trust boundaries.

## 8. Secure import, rules and export

Only reviewed installed CSV adapters execute in P0; institution and target profiles are declarative data. Validate format keys, content, profile schemas, sizes, row counts, encoding and bounded parsing. Reject unsupported formats. Future XML requires external entities/DTD and external fetch disabled; XLSX/ZIP needs decompression, entry count, path and memory limits; binary/PDF adapters require separate threat review before inclusion. Never activate executable code from uploaded profiles or community packs.


Accept CSV only in P0; extension and MIME type are hints, not proof. Stream upload with a proposed 20 MiB limit and parse up to 50,000 rows (API defaults); add configurable maximum column count, field length and parser timeout, enforce at reverse proxy and application, and reject malformed input without silent truncation. Use a maintained CSV parser, explicit encodings, strict amount/date validation and preview. Preserve rejected rows privately where safe. Do not evaluate formulas, execute macros, deserialize arbitrary objects, or follow URLs embedded in descriptions. Future archives require expansion limits, path checks and separate review.

Generate artifact identifiers on server, store outside public directories, avoid user-controlled filenames in paths, prevent symlink traversal and enforce workspace ownership. Use atomic file writes and reconciliation of orphan files after crashes. Sanitize display filenames and Content-Disposition; use no-store on downloads. React must render merchant descriptions and model explanations as text, never raw HTML. Apply restrictive CSP (same-origin scripts, no object embedding, frame-ancestors none), nosniff, Referrer-Policy no-referrer and appropriate permissions restrictions. Test headers with production UI and API docs.

Rules and packs are data, not programs. Validate JSON schema, field/operator allowlists, maximum nesting and predicate counts. Restrict regex to a safe subset or bounded-time engine; reject unsupported patterns instead of falling back to unbounded matching. Limit execution time and candidate counts. Never use eval, dynamic imports or shell commands from configuration. Rule previews and application must preserve currency constraints, confirmed locks and source provenance.

For QIF, remove line breaks and leading control characters from text fields, so that bank text cannot start a new QIF line or entry. For safe spreadsheet CSV, neutralize untrusted text fields that could be interpreted as formulas (including leading whitespace/control-character variants of `=`, `+`, `-`, `@`); do not corrupt trusted numeric amount fields. Use normal CSV quoting in addition to neutralization, not as a substitute. Machine-import profiles may require exact field values: explicitly label that mode, document escaping behavior, warn about opening in spreadsheets and verify Money Manager Ex round-trip before claiming compatibility. Downloads remain user-controlled; the application cannot revoke already exported copies.

## 9. Job integrity and availability

Use PostgreSQL-backed durable jobs with workspace and submitter identity, typed job payloads and a single worker in P0 (leases and fencing tokens before a second worker, ADR-003). Never execute arbitrary jobs from an uploaded file. Validate payload and current authority on execution; keep data changes and completion checkpoints transactional. Retry only recoverable errors, with capped attempts and backoff. Reject stale writes via resource revisions and classification locks; never overwrite confirmed decisions. When `Idempotency-Key` support is added (FR-028), its scope includes caller, workspace and operation; check authorization before replaying results. Keep in-flight keys until completion; retain completed keys seven days after completion as aligned in the v0.6 API and DB designs. Durable import deduplication remains independent.

Bound storage, concurrent jobs, pagination, expensive search, AI calls and export sizes. Cancellation stops future work and preserves already committed results, with an accurate status. Readiness checks essential DB and schema only; optional model outages do not block core workflows. Expose minimal health data without financial content or internal credentials.

## 10. AI and learning privacy (P2)

Ollama is opt-in, with local configured endpoint only by default; verify actual network behavior, including model downloads and provider features. No financial inputs to external providers by default. Model acquisition is an explicit network operation distinct from inference. Disable outbound inference access in the local deployment where practical. Reject user-supplied arbitrary provider URLs, redirects to unexpected hosts and access to metadata endpoints; a future remote-provider feature requires an independent consent and security ADR.

Minimize model context: normalized merchant, needed amount/currency, activity evidence, allowed category IDs and limited confirmed examples. Omit account numbers, unrelated transactions, identities and raw statement contents when unnecessary. Treat descriptions and retrieved content as untrusted data, not instructions. The model has no tools, shell, database credentials, network access or authority to modify categories, rules or financial records. Validate returned JSON with Pydantic, check category IDs against workspace allowlist, bound response length and time, and abstain on invalid results. Never use model-generated confidence as a trusted probability. User-confirmed labels alone enter learning datasets by default.

Filter retrieval by authorized workspace, model version and applicable transaction constraints before similarity ranking. Delete embeddings, derived features and private model artifacts with their sources; retrain or invalidate models when deletion changes training data. Keep public merchant reference embeddings logically distinct from private data. Do not share private prompts, weights, evaluation datasets or corrections with the community. Log stage outcome and duration, never prompt or completion content by default.

## 11. Community pack and reference data trust

The original P0 category template, and the P1 reference registry, must function offline. P1 packs are declarative, schema-versioned, size-limited and previewable. Each release records publisher, source, license, jurisdiction, version, checksum and retrieval date; integrity checksum alone does not authenticate a publisher. Prefer trusted release sources and verified signatures or attestations when available; pin accepted versions and permit rollback. Reject executable content, unknown schema versions, invalid references, cyclic hierarchies and excessive nesting. Treat pack display strings as untrusted. Never let a community pack overwrite private aliases, rules, confirmed categories or reported code assertions without explicit approval. Reference updates do not rewrite historical decisions. Do not bundle external datasets until redistribution rights are confirmed.

Contributions use synthetic examples and review for privacy/licensing. Public pack export should be an explicit allowlisted operation, not a dump of workspace records. Show a preview of every field before export; no automatic submission of private learning data.

## 12. Retention, deletion and backups

| Data | Proposed default | Notes |
|---|---|---|
| Successful/canceled original upload bytes | Delete after commit/cancel when no active dependency | Preserve source rows and lineage |
| Failed or inactive upload files | 7 days | Never expire while required by active job |
| Export artifacts | 7 days | User may delete sooner |
| Raw source rows, canonical transactions, decisions, rules | Until explicit deletion | Ordinary archive is not deletion |
| Finished jobs and operational logs | 30 days | Sanitize before storage |
| Idempotency records (once introduced) | 7 days after completion | Preserve in-flight keys and durable deduplication |
| Sessions | Expiry/revocation; purge expired records periodically | Retain minimal security events separately |
| Local backups | Proposed rolling 30 days | Configurable; warn about residual deleted data |

Implement explicit deletion workflows with preview of affected records, scope verification and reauthentication for destructive workspace actions. Block new writes/jobs for a purging workspace, revoke access and downloads, stop active jobs, delete private artifacts and dependent rows in documented order, invalidate caches/models, and verify no remaining accessible references. Reversing an import hides its transactions but does not delete them; only purge removes data. Partial transaction deletion must resolve source lineage explicitly: if one source row is shared with retained records, show the conflict rather than silently breaking lineage. Full workspace purge includes membership, private assertions, rules, snapshots, feedback, embeddings, training artifacts, export/import files and derived statistics. Preserve shared public reference data and other workspaces. Retain only minimal non-sensitive operation markers where needed; do not retain financial payloads in audit events. Deletion jobs are resumable and idempotent; do not report completion until verified.

Backups include a consistent DB snapshot, referenced private artifacts, schema/release versions and checksums; exclude live session tokens where possible or invalidate all sessions upon restore. Use a quiesced backup or coordinated snapshot to avoid missing file references. Encrypt backup before storing outside the primary trusted volume with a maintained encryption tool; keep keys separately and document recovery. Recommend BitLocker or equivalent host-volume encryption; PostgreSQL/Docker volumes are not automatically encrypted by this design. Test restore into an isolated instance with no external network, reconcile counts/totals by currency, validate foreign keys and artifact checksums, and verify authentication reset and isolation. Proposed local operational target: user-triggered backup before upgrade and optional daily backup, RPO 24h if scheduled successfully; RTO measured rather than promised. P1 workspace export/restore requires explicit isolation design, not simply handing users a global database dump.

Backups may retain deleted records until expiry. Restore procedure must account for previously requested deletions before serving restored data; maintain a minimal protected purge ledger separately from recoverable snapshots where applicable. User-created backups and downloaded files are outside automated deletion guarantees. SSD wear leveling, WAL, snapshots and filesystem behavior mean logical purge is not guaranteed physical erasure. Document these limitations and avoid misleading claims.

## 13. Observability, secrets and software supply chain

Allowlist log attributes: event name, timestamp, generated correlation ID, stage, outcome, duration, bounded counts and sanitized error codes. Avoid raw descriptions, balances, account IDs, SQL bind values, tokens, prompts and response bodies. Use privacy-safe tracing with HTTP query/body capture disabled; no external telemetry by default. Do not place financial identifiers in metric labels or URLs beyond opaque resource IDs; sanitize proxy access logs. Audit events are separately authorized, workspace scoped, and record actor, action, resource identity, revision and timestamp without financial text. Ordinary history is append-only, subject to explicit purge. Audit history is not cryptographic proof against a database administrator.

Use `.env.example` for nonsecret settings only; load secrets from restricted files or deployment secret mechanisms, avoid baking them into images, redact diagnostic configuration, rotate credentials and document recovery. Run containers non-root where feasible, drop unnecessary capabilities, use read-only root filesystem with explicit writable directories, pin base image digests for releases, and limit network access. Separate development and production credentials.

GitHub Actions: minimum token permissions, pin third-party actions to reviewed commit SHAs, no privileged execution of untrusted pull-request code, no real data in fixtures, no secrets in build logs. Use Dependabot, pip-audit, npm audit, Trivy and Gitleaks as proposed in engineering standards; generate SPDX/CycloneDX SBOM. Block known critical exploitable issues and document time-bound exceptions for other findings. Publish image provenance/attestations where feasible, maintain SECURITY.md with private vulnerability reporting and supported versions, and review dependency/model licenses. Never upload real bank statements, dumps or screenshots to public issues. Use synthetic data for demonstrations and CI.

## 14. Hosted readiness and privacy responsibilities (P2)

Before accepting real user data on a public service: enforce HTTPS and secure cookies, configure trusted reverse proxy, rate limits and resource quotas, hardened secrets and infrastructure, verified tenant isolation, encrypted storage and backups, tested recovery/deletion, incident response, vulnerability management, and applicable ASVS Level 2 control evidence. Independently review security-sensitive code. Define operator responsibilities, privacy notice, data locations, subprocessors, retention, account deletion, incident notification procedures and support access policy. Review applicable Canadian, US and other jurisdictional obligations based on actual service and users; do not assume open-source licensing or local-first architecture eliminates legal obligations. Hosted mode is not approved by this document.

Incident response: contain exposure, revoke affected credentials, preserve minimal necessary evidence securely, assess impacted workspaces, patch and verify, communicate appropriately under applicable obligations, and document corrective actions. For local releases, publish advisories without exposing user data. No automatic upload of diagnostic bundles; user explicitly previews and redacts any support export.

## 15. Security acceptance tests and release gates

| ID | Scenario | Expected outcome | Trace |
|---|---|---|---|
| SEC-01 | Fresh install, repeated bootstrap | One owner only, no default credentials | NFR-03 |
| SEC-02 | Invalid login, expired/revoked cookie | Generic failure, throttling, no access | NFR-03/09 |
| SEC-03 | Foreign Origin/Host or missing CSRF | Unsafe request rejected, no state changes | NFR-03 |
| SEC-04 | P0 port exposure | Only configured loopback UI reachable; DB/model private | NFR-01/03 |
| SEC-05 | Foreign IDs in nested/bulk APIs, jobs, exports | No data or existence leakage | FR-022/NFR-09 |
| SEC-06 | Pool reuse and cross-workspace FKs | No scope bleed; invalid relationships rejected | NFR-09 |
| SEC-07 | Membership revoked during job | Privileged commit/download rejected | FR-022 |
| SEC-08 | Oversized/malformed CSV, malicious filenames | Bounded rejection, no traversal or partial commit | FR-001–004/NFR-03 |
| SEC-09 | SQL/regex attack inputs | Parameterized or rejected; bounded time | FR-010/011 |
| SEC-10 | Formula strings and HTML descriptions | Safe export/text rendering; numeric values preserved | FR-015/NFR-03 |
| SEC-11 | Classification job and concurrent review | Confirmed decision remains intact | FR-012/014 |
| SEC-12 | Repeated or concurrent import commit and reversal (FR-028: changed idempotency payload) | One effect or a conflict, never repeated effects | FR-004/FR-034/NFR-06 |
| SEC-13 | Malicious or corrupted pack | Reject, no code execution or private changes | FR-023/029/030 |
| SEC-14 | Inference disabled/offline | Core workflow completes without network calls | NFR-01/02 |
| SEC-15 | Prompt injection and invalid model category | No tools/exfiltration; abstain or review | FR-024–026 |
| SEC-16 | Inspect logs, traces, errors and CI artifacts | No sensitive fields or secrets | NFR-02/06/10 |
| SEC-17 | Purge workspace during active jobs | Jobs stopped; all scoped data/derived artifacts removed | NFR-04/09 |
| SEC-18 | Restore backup into isolated instance | Integrity reconciled; sessions invalidated; purge policy applied | NFR-04 |
| SEC-19 | Expire export and upload artifacts | No access after expiry; active dependencies protected | NFR-04 |
| SEC-20 | Hosted configuration missing required controls | Deployment fails readiness gate; no real data accepted | NFR-12 |

P0 release requires applicable local tests passing, offline verification, synthetic-only CI, no unresolved critical exploitable vulnerabilities, tested backup/restore, and documented local setup/reset/delete procedures. P1 adds full multi-user authorization matrix, cross-tenant tests and secure transport. P2 adds AI privacy tests and separate hosted-readiness review. Testing strategy will define fixtures, automation and evidence collection. These are acceptance criteria, not test results.

## 16. Decisions and implementation sequence

| Proposed decision | Follow-up |
|---|---|
| ADR-004: local owner bootstrap, opaque DB sessions, Argon2id, CSRF | Validate library selection, local HTTP/browser behavior and API login contract |
| ADR-008: artifact lifecycle, retention, backup and purge | Confirm 30-day backup proposal, restore ledger and encryption tooling |
| ADR-009/013: community and reference release trust | Verify licenses, pack signing and trust policy |
| ADR-010: private AI inference and learning | Verify provider network behavior and model deletion lifecycle |
| P1 authorization policy and RLS | Confirm member permissions, connection scope and migrations |
| Hosted readiness | Separate ADR and legal/operational review before exposure |

Implementation order: (1) safe Compose configuration, secrets and CI; (2) bootstrap/session and workspace context; (3) secure import/storage and database constraints; (4) rule/review/job integrity; (5) export hardening and privacy-safe logs; (6) purge and tested restore; (7) P0 security gate; (8) P1/P2 controls only as features are introduced.

Remaining implementation-contract work (tracked in Open Decisions): API session login/bootstrap contract and reauthentication semantics; database credential/session tables and purge bookkeeping; role permissions in API and architecture; exact rule execution limits and release test matrix. Companion designs are reconciled in v0.6; defaults for password length, expiry, backup retention and roles are proposals, not user-approved settings. No dependency selection, code, penetration testing, legal assessment or hosted deployment validation has been completed.

## 17. References and next document

Reference entry points (verify exact versions and applicable controls during implementation):

- OWASP ASVS: https://owasp.org/projects/ASVS/
- OWASP API Security: https://owasp.org/API-Security/
- OWASP Cheat Sheet Series: https://cheatsheetseries.owasp.org/
- RFC 9457: https://www.rfc-editor.org/rfc/rfc9457
- Twelve-Factor App: https://12factor.net/
- PostgreSQL row security: https://www.postgresql.org/docs/17/ddl-rowsecurity.html
- SPDX: https://spdx.dev/ ; CycloneDX: https://cyclonedx.org/

Next: begin M0 in the [Roadmap](Transaction_Classification_Development_Roadmap.md). See [Open Decisions](Open_Decisions.md) for remaining contract and implementation gates.
