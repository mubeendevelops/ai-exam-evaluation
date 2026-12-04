# Tarn AI Evaluation — Security review (P21; admin portal: P30; SME portal: P38; Governor portal: P44 at the end)

7 Oct 2026 · scope: the code at the end of P20, the dev stack (`make up`), the Terraform in
`deploy/gcp/` (validated only, never applied). References: `docs/design.md` "Data model and tenancy",
`docs/requirements.md` R7 and decisions 3, 6, 8, `CLAUDE.md` architecture rules 3–6.

## How the review was done

1. Read every API route, the per-request unit of work, the auth services and adapters, the
   upload and page-splitting path, the page sources, the blob stores, the logging set-up, the
   nginx config and the Terraform IAM, storage, load balancer and secrets.
2. Wrote tests that attack each rule, made each new safeguard fail on purpose (a *mutation
   check*: weaken the rule, watch a test fail, revert), and ran the whole suite.
3. Probed the running dev stack by hand: cross-college HTTP calls, crafted SQL as `tarn_app`,
   the access log, and a restore drill from an encrypted identity backup.

Severity: **High** = data of one college reachable by another, or a way to take accounts or the
service down cheaply; **Medium** = a protection missing in depth, or a leak of personal data to
a place it should not go; **Low** = hardening.

## Findings and fixes

| # | Area | Finding | Sev. | Fix | Evidence |
| --- | --- | --- | --- | --- | --- |
| F1 | Tenancy | The blob store was not bound to a college. Keys only come from RLS-scoped rows, but nothing refused a `college/{B}/…` key inside college A's transaction | Medium | `CollegeScopedBlobStore` (core) wraps the store in every `PostgresSession` and in the API's in-memory scope. Another college's key raises `TenantViolationError` (404); `global/…` stays shared; a session with no college reaches `global/` only | `core/tests/test_security_p21.py` (blob tests); mutation checked |
| F2 | Data | The uvicorn access log printed full query strings: `/students?q=<name>` and `/evaluated-booklets?student=&usn=` put student names and USNs in the log. The Terraform load balancer logged 20 % of request URLs | Medium | `DropQueryString` filter on `uvicorn.access`. Terraform: LB request log off for the API, and a Cloud Logging exclusion for Cloud Run request lines with `?` (`logging.tf`) | `test_the_access_log_drops_query_strings`; live: a search for a marker string left no trace in `docker compose logs api` |
| F3 | Data | The data bucket had object versioning: a booklet the teacher deleted stayed as non-current versions for 30 days (+7 soft delete) | Medium | Versioning off. The 7-day soft delete is kept as the operators' undo window, the same as Cloud SQL PITR (D149) | `deploy/gcp/storage.tf`; `terraform validate` |
| F4 | Web | nginx sent **none** of its security headers: an `add_header` inside a `location` drops the server-level ones | Medium | `frontend/security-headers.conf` included in each location: nosniff, `X-Frame-Options DENY`, `Referrer-Policy no-referrer`, COOP, Permissions-Policy, a CSP (`default-src 'self'`, no inline scripts, `img-src 'self' blob: data:`, `frame-ancestors 'none'`) and HSTS | `curl -I` on the nginx image shows them; the built app loaded under the CSP with no violations (headless Chromium) |
| F5 | API | The API sent no security headers | Low | `SecurityHeaders` middleware: nosniff, `DENY`, no referrer, `Cache-Control: no-store` unless the route sets one, CORP, CSP `default-src 'none'` (not on `/docs`), HSTS in production | `test_every_api_response_carries_the_security_headers`, `test_production_adds_hsts`; live `curl -I` |
| F6 | Web | Sign-out kept the TanStack Query cache (booklets, students, marks) in the tab, so the next user of a shared computer, maybe from another college, could briefly see it | Low | `queryClient.clear()` on sign-out, on a lost session (another tab, a refused refresh) and on sign-in | vitest `signs out: forgets every cached answer…`; mutation checked |
| F7 | Auth | No rate limiting (O12/O17): unlimited guesses across accounts, Institution-ID enumeration through the availability check, reset-mail flooding, free registrations | High | `tarn_api.ratelimit`: fixed windows per client address (login 60/5 min, recovery and forgot 20/15 min, token links 30/15 min, availability 30/5 min, registration 5/h) and per (institution, email) (login 10, recovery 5, forgot 3 per 15 min), counted whether the account exists or not; 429 with `Retry-After` and one message. `TARN_TRUSTED_PROXY_HOPS` for `X-Forwarded-For` behind the LB. Cloud Armor rate-based ban in front (`armor.tf`) | `api/tests/test_api_security.py` (8 tests); mutation checked |
| F8 | Auth | Timing told accounts apart: a locked account answered without hashing; recovery for an unknown email answered at once while a real one ran up to 10 argon2 checks and stopped at the matching code | Medium | Same work on every path: a dummy hash for a locked sign-in; recovery always checks every unused code and pads to 10 hashes (unknown, locked and known accounts alike) | `test_a_locked_account_still_does_the_hashing_work`, `test_recovery_costs_the_same_…`; mutation checked |
| F9 | Keys | The pepper could not be rotated (O13): hashes carry no pepper id | Medium | `Argon2Hasher(current, previous=…)` tries the current pepper, then earlier ones; sign-in re-hashes a password still on an earlier pepper (`PasswordHasher.pepper_is_current`). Hash format unchanged (the boss's schema pins `$argon2id$`). `TARN_PASSWORD_PEPPER_PREVIOUS` / secret `tarn-password-pepper-previous`; runbook in `deploy/gcp/README.md` | `test_a_rotation_accepts_the_old_pepper…`, `test_sign_in_moves_a_hash_to_the_new_pepper`, `…recovery_codes_keep_working…`, `…removed_pepper_must_reset` |
| F10 | Config | Production accepted the pepper and signing key from environment variables, an `http://` public URL (emailed tokens), and database URLs without TLS; the signing key had no minimum length | Medium | Production now refuses `TARN_SECRETS_BACKEND≠gcp`, a non-https `TARN_PUBLIC_URL`, and app/identity URLs without `sslmode=require` (or `verify-*`, or a socket); every API refuses a signing key under 32 bytes | `test_production_refuses_development_secrets_and_keys` and the other production-settings tests |
| F11 | Auth | No way to suspend a college, and a suspension would not have ended live sessions (access tokens stay valid until refresh) | Medium | `tarn tenants suspend\|resume ID --operator NAME`: status SUSPENDED, every session of the college revoked (the next request gets 401 because `current_user` checks the session); audited `tenant.suspended` / `tenant.resumed` | `test_suspension_ends_every_session…` (core), `test_a_suspended_colleges_access_token_stops…` (HTTP) |
| F12 | Input | Image decompression bombs: every decoder (`cv2.imdecode` in the cleaner, PDF splitter, OCR, sheet thumbnails) decoded first and measured after, so a 33-byte PNG declaring 60 000 × 60 000 px could allocate gigabytes. PDF images were extracted (inflated) before any size check | High | `tarn_core.services.images` reads PNG `IHDR` / JPEG `SOFn` without decoding. Uploads (booklets, key files, reference diagrams) refuse more than 120 Mpx (413); every decoder refuses before decoding; the PDF splitter checks each image's declared size from `get_image_info` before `extract_image` (MuPDF itself refuses ≥ ~400 Mpx) | `test_a_decompression_bomb_is_refused…`, `test_a_pdf_image_declaring_billions…`, `test_the_cleaner_refuses_a_png_bomb…`; mutation checked |
| F13 | Input | No hard cap on request bodies: Starlette spools a multipart upload whole before the route's own check runs, and `request.body()` (key files, diagrams, roster CSV) reads any length, so a chunked request without Content-Length had no limit (O39, O98) | High | `BodyLimit` ASGI middleware counts bytes as they arrive: booklet upload `upload_max_bytes` + 1 MiB, key files 11 MiB, diagrams 6 MiB, everything else 2 MiB; a declared Content-Length over the cap is refused before reading. 413 | `test_a_declared_oversized_body…`, `test_a_chunked_body_is_cut_off_at_the_cap`, `test_booklet_uploads_get_their_own_cap`; live: 3 MB login body → 413; mutation checked |
| F14 | Input | Tar stream source (`tarn evaluate -`): a GNU sparse member declaring 8 GiB of "real size" expands in `extractfile().read()` far beyond the archive | Medium | Sparse members are skipped; the members' declared sizes together must stay under the stream cap | `test_a_sparse_tar_member_is_skipped…`, `test_tar_members_larger_than_the_cap…` |
| F15 | Input | `GcsEventPageSource` trusted the bucket named in the event and downloaded any number and size of files | Low | Optional expected bucket (an event for another bucket is refused); at most 40 files and 100 MB, judged from the listing before anything is downloaded, and again while downloading | `test_the_event_source_refuses_another_bucket_and_oversized_folders` |
| F16 | Tenancy | O7: `tarn_app` can call `set_config('app.college_id', …)` itself, so RLS holds only while no statement can be injected | Accepted (D147) | Kept by user decision. A static test fails if runtime code passes an f-string, `%`, `+` or `.format` string to `text()`/`execute()`/`exec_driver_sql()`; an integration test documents that the role *can* switch college, so nobody mistakes RLS for a guard against injection | `adapters/tests/test_sql_hygiene.py` (the scan catches 4 kinds of formatted SQL; mutation checked), `test_o7_the_application_role_can_still_name_another_college` |
| F17 | Repo | Nothing stopped a forced `git add` of `samples/`, `var/` or `.env` | Low | CI step: `test -z "$(git ls-files samples var .env)"`. `git log --all -- samples var .env` is empty today | `.github/workflows/ci.yml` |

Also observed, not changed: the development `.env` has `TARN_LLM_SCORER_ENABLED=true` with
the development allowance and keys, and the demo college `DEMO_ENG` has `llm_scoring` on (left
from the P19 live call). DEMO_ENG holds no booklets, so nothing is sent today. Switch it off with
`tarn tenants llm DEMO_ENG --off --operator <name>` unless a test needs it. Cloud OCR is off
(`TARN_CLOUD_OCR_ENABLED=false`).

## 1. Tenancy

**What holds.** Every request opens one transaction per college, with `app.college_id` set from
the signed-in user (who is reloaded on each request). Every college table forces RLS, and the
application role has no superuser or BYPASSRLS and owns nothing (P3/P4 tests). Every repository
call takes `college_id`. Another college's row raises `TenantViolationError` and answers 404,
exactly like a missing row.

**Sweep of every endpoint.** `tarn_api.tenancy_sweep` classifies all 78 operations of the
published OpenAPI document. A test fails when a new operation is not classified.

- College B calls each of the 29 college-data operations with college A's ids (booklet, page,
  region, segment, answer, sheet version, account).
- B tries every read and write of A's content (questions, keys, files, diagrams, papers).
  Since P23 (D165) content is the college's own, so these are college operations too.

Expected and found: 404 with `{"detail": "Not found."}` for college data and, since P23, for
another college's content (there is no "copy to my college" any more). After every call, A's
audit log and A's review of the booklet are unchanged. B cannot register a booklet for A's
student (404). B's lists (booklets, evaluated, student search by A's names, accounts) never
show A's ids. The sweep runs on the in-memory adapters (default suite) and on PostgreSQL +
MinIO as `tarn_app` (integration).

**Direct SQL as `tarn_app`** (live, dev database, ENG session):

| Attempt | Result |
| --- | --- |
| Read DEMO_COM's booklets, students, audit rows | 0 rows |
| `UPDATE` / `DELETE` DEMO_COM rows | `UPDATE 0`, `DELETE 0` |
| No setting at all | 0 rows |
| `SET LOCAL row_security = off` | refused by the RLS policy |
| `SET ROLE tarn` | permission denied |
| `UPDATE` / `DELETE` `audit_events` | permission denied |

The P3/P4 integration tests keep covering every table this way, and the new journey test adds
UPDATE, DELETE and TRUNCATE attempts on `audit_events` and `deletion_records`.

**College content (P23, D165; was "global content" until then).** Questions, keys, rubrics,
glossaries, reference diagrams, key files and papers carry `college_id` with the college RLS
policy, composite foreign keys (a key cannot point at another college's question, a booklet
at another college's paper) and a version trigger that refuses another college's row. The
content repository takes the college first; content files live under `college/{id}/content/`
and the college-bound blob store refuses another college's, while `global/` is read-only inside
a college. The sweep checks every content operation for 404, and a mutation that added a
`USING (true)` read policy on `questions` failed three RLS tests. Only the OCR and scoring
calibrations stay global (Tarn-operator content, D72).

## 2. Authentication

| Topic | State after P21 |
| --- | --- |
| Tokens | HS256 access token, 15 min, signing key ≥ 32 bytes from Secret Manager. The role is never trusted from the token, and every request reloads the user and checks the session (so logout, disable, force reset and suspension take effect at the next request). Refresh token: opaque, HttpOnly, `SameSite=Strict`, path `/api/v1/auth`, `Secure` in production, rotated on every use; a replayed old token revokes the session. The access token lives only in memory in the browser |
| Password policy | NIST style: at least 12 characters (per tenant 8–128), at most 256, not the email, its local part or the Institution ID, no composition rules |
| Breached passwords | Exact match against the NCSC top-100k list, offline (D43). No online lookup, so nothing leaves the machine (kept; see open items) |
| Lockout | 5 wrong passwords or recovery codes → 15 min lockout (persisted): per account for SMEs and the Governor, per (account, client address) for the shared admin login (P24, D179; only a SHA-256 prefix of the address is stored). The admin can unlock an SME, and a reset link clears every lockout of the account. The per-account rate limits (F7) also cover unknown and locked accounts |
| Rate limits | F7. Each API instance counts on its own; Cloud Armor counts across instances |
| Reset links / invitations / email verification | 256-bit random, only the SHA-256 is stored, single use (an atomic `use_action_token`; 8 racing uses → 1 wins, P4 test), 30 min / 72 h / 24 h; a newer reset link cancels the older; a link of college A is useless in B |
| Recovery codes | 10 × 80 bits, argon2id with the pepper, each usable once (atomic), a wrong code counts towards the lockout, constant work (F8) |
| Registration | Pending until the email is verified and a Tarn operator approves (`tarn tenants approve`, no HTTP route); 5 per hour per address |
| Admin-only routes | `/accounts*` need `Role.ADMIN` (403 for teachers, checked live). Admins manage teachers only, never other admins |
| Key management | Each tenant has a data key wrapped by Cloud KMS (`gcp-kms:`; `local:` refused in production). Pepper, signing key and SMTP password come from Secret Manager, and production now refuses environment-variable secrets (F10). Pepper rotation: F9 |

**Restore drill** (live, 7 Oct 2026):

1. Issued 10 recovery codes for a synthetic DEMO_COM teacher on the dev API.
2. Ran `tarn identity export`: 4 bundles in 2.0 s, mode 600. In the DEMO_COM bundle (7.4 kB)
   no email, name or hash can be read.
3. Created a fresh identity database `tarn_identity_drill`, ran `tarn identity upgrade` and
   `app-login`, then `tarn identity import <DEMO_COM bundle>`: "restored DEMO_COM: 3
   identities". Steps 3 took 5.9 s.
4. Started an API against the restored identity database, with the same application database:
   - the teacher signed in (200) and saw the college's booklet;
   - a restored recovery code set a new password (204); the same code again was refused (401);
   - the new password signed in (200) and the old one was refused (401);
   - DEMO_ENG, which was not imported, could not sign in (401).
5. The drill API's log held no name, email or password. The drill database was dropped
   afterwards.

Sessions and emailed links are not restored by design: everyone signs in again.

## 3. Data

- **In transit.**
  - Production: TLS at the load balancer (managed certificate, HTTP → HTTPS redirect), HSTS
    from nginx and the API. Cloud SQL accepts TLS only (`ENCRYPTED_ONLY`), and the settings
    now refuse database URLs without `sslmode=require`. SMTP uses STARTTLS or TLS. Cloud Run
    egress is private ranges only.
  - Development: plain HTTP, every port bound to 127.0.0.1.
- **At rest.**
  - Cloud SQL and Cloud Storage use Google-managed encryption.
  - Identity records hold argon2id hashes and data encrypted with the tenant's KMS-wrapped
    data key; identity backups are encrypted the same way.
  - CMEK for Cloud SQL and the buckets is not configured (O105, kept open).
- **Blob keys per college.**
  - `BlobKey` refuses `..`, empty parts and any prefix other than `college/<uuid>/` or
    `global/`.
  - File names are cleaned to `[A-Za-z0-9._-]`, at most 100 characters.
  - Each college session can reach only its own prefix (F1).
  - One bucket and one service account per workload: per-college IAM is not possible at that
    scale, so the application enforces it.
- **Signed URLs.**
  - None are issued. Every page image, key file, diagram and sheet PDF streams through the API
    after authentication, with `Cache-Control: private, no-store` (page images) or `no-store`
    (default).
  - Direct-to-bucket uploads (O39/O98) will need V4 signed URLs of at most 15 minutes, limited
    to one object under the caller's college prefix: recorded as a requirement on that work.
- **No student data in logs.**
  - The access log loses query strings (F2).
  - Structured logs carry ids and counts only (reviewed: worker, stages, LLM, mailer).
  - Error messages never echo row values.
  - The end-to-end journey's audit log was scanned for every seeded student name and USN, the
    answer text the OCR read, the password, `token=` and `$argon2`: none found (in memory and
    on PostgreSQL).
- **Cloud engines off by default.**
  - Textract, Azure, Document AI and the LLM need explicit settings, plus a development
    allowance outside production (D78, D131); the LLM also needs a per-college flag.
  - Unchanged and covered by existing tests; see the observation about the dev `.env` above.
- **`samples/` never committed.** Git-ignored, absent from all history, and now guarded in CI
  (F17).

## 4. Audit

- **Every state change and edit produces an event.** The journey checks the expected event
  after each write: upload, open/lock, approve answer (with override, tags and remarks), approve
  booklet with the sheet issued, amendment opened, amendment approved with sheet v2, close, and
  delete. The pipeline's events are checked too: processed, text read, segmented, scored. Edits
  outside the journey (region text, segments, graphs, content, accounts, auth) are covered by
  the P4/P15 tests (`core/tests/test_workflow_audit.py`, `test_auth.py`).
- **Mutation check.** Dropping the `answer.approved` event failed the journey.
- **Immutable.**
  - `tarn_app` has INSERT and SELECT on `audit_events` and `deletion_records`.
  - UPDATE, DELETE and TRUNCATE are refused, for the owner too, by trigger (P3 tests, the new
    PostgreSQL journey test, and the live probe).
  - New in P21: `tenant.suspended` and `tenant.resumed`.
- **Deletion.**
  - A deleted booklet leaves no row in any table and no object under its prefix.
  - It leaves one `deletion_records` row and one `booklet.deleted` event.
  - Its earlier events stay as content-free markers: action, actor, time and ids remain, and
    every `before`/`after` is NULL. This is the in-place redaction decided in D32, checked on
    PostgreSQL by the journey.
  - Read against the prompt's "deletion leaves only the deletion record": no content of the
    booklet remains, but the event *markers* do, as D32 decided.

## 5. Input handling

| Input | Limits now |
| --- | --- |
| Request bodies | Hard caps while streaming (F13): uploads 30 MiB (Terraform) / 100 MiB (default) + 1 MiB, key files 10 + 1 MiB, diagrams 5 + 1 MiB, others 2 MiB |
| Booklet files | Judged by first bytes (PDF/JPEG/PNG), at most 40 images or one PDF of at most 40 pages (60 in the splitter), images at most 120 Mpx by header (F12) |
| PDFs | Encrypted, password-protected or repaired PDFs refused. Embedded images checked by declared size before inflation, rendered pages capped at 2200 px |
| Roster CSV | 1 MB, 5000 rows, UTF-8, all-or-nothing (P4) |
| Tar streams | No sparse or non-regular members, at most 200 files, declared sizes within the cap, nothing written to disk (F14) |
| Storage events | Expected bucket, at most 40 files / 100 MB, `incoming/<uuid>/<uuid>/_complete` only (F15). Only the API and worker service accounts can write to the bucket |
| Blob keys | Built only from ids and cleaned names; `BlobKey` refuses traversal (`core/tests/test_security_p21.py`, 7 malformed shapes) |
| Searches | `LIKE` patterns escaped (`autoescape`, `_like_escape`), query lengths capped |

Remaining: a PDF whose *vector* content is costly to render. It is bounded by the page cap and
the job lease, and the API never renders. Recorded as open.

## 6. End-to-end tests (5 queued booklets)

`tarn_api.journey` runs the whole teacher journey over HTTP:

1. One teacher queues five booklets; the sixth gets 429 and a duplicate of the same file gets
   409.
2. The worker drains the queue one booklet at a time to `scored`.
3. Each booklet: open (lock) → approve every answer (one override with a tag and a remark) →
   approve the booklet → download sheet v1.
4. A second teacher meets the lock (423).
5. One booklet is amended → sheet v2, v1 kept.
6. The evaluated list shows all five, the amended one `approved_amended`.
7. One booklet is deleted.

Every write is checked for its audit event, and the audit log for secrets and student text.

- `api/tests/test_e2e_journey.py` runs it on the in-memory adapters (default suite).
- `api/tests/test_e2e_postgres.py` runs it on PostgreSQL + MinIO with the worker's
  `BookletJobRunner` on the real queue (scripted OCR), then checks redaction and that no blob is
  left.
- The browser side: `frontend/e2e/evaluate.spec.ts` "five booklets fill the queue" (Playwright,
  API stubbed): five drops fill the queue (`Queue (5 of 5)`), then the drop zone closes with
  "You already have 5 booklets waiting".

## Tests and checks run

- Backend unit 1321 (+105), integration 146 (+52), vitest 250 (+1), Playwright 12 (+1);
  `make lint`, `mypy --strict`, import-linter, the OpenAPI check and `terraform validate` pass.
  `make test-models` (real engines) was run after the decoder changes.
- Mutation checks, each failed a test before it was reverted:
  - blob scope;
  - rate limit;
  - body cap;
  - cleaner pixel check;
  - owner check (11 sweep failures);
  - memory repository ignoring the college (22 sweep failures);
  - locked-path dummy hash;
  - access-log filter;
  - formatted SQL in a repository;
  - the `answer.approved` audit event;
  - the cache clear on sign-out.

## Accepted risks and open items

- **O7 (accepted, D147).** The application role can choose its college in SQL. Mitigated by
  parameterised SQL everywhere (now tested statically). A signed scope (HMAC checked by a
  SECURITY DEFINER function) is possible later, at a per-row cost.
- **Rate limits per instance (D148).** Each Cloud Run instance counts on its own; Cloud Armor is
  the cross-instance limit. The `X-Forwarded-For` layout (`TRUSTED_PROXY_HOPS=2`) has not been
  seen on a deployment (O102).
- **Lockout as denial of service.** Anyone who knows an email and Institution ID can lock an SME
  account for 15 minutes. A reset link or the admin unlocks it. The shared admin login is locked
  per client address (P24), but its per-account rate limit (10 per 15 minutes) can still hold it
  briefly, and its per-address counter rows are never pruned (O107).
- **Breached-password list.** The list holds 100k passwords and is checked offline. An online
  k-anonymity lookup would send hash prefixes to a third party, so it was not added.
- **Uploads held in memory** up to the cap (O39) and Cloud Run's 32 MiB request limit (O98).
  Direct-to-bucket signed uploads remain the fix.
- **Not done in Terraform (O105).** CMEK, uptime checks and alerts.
- **Not built.** An HTTP route for operator actions (approve, suspend, LLM flag) against
  production (O103); only the CLI exists.
- **PDF vector-render cost.** See section 5.

---

# Admin portal review (P30)

29 Oct 2026 · scope: what Stage F added (P23–P29): personas and the capability table, the shared
admin login, subject entitlements, units, upload by roll number, transfers and the delegation
inbox, submit / return / freeze, content deletion, the dashboard. References: D159–D169 (the
boss's answers) and D170–D212.

## How it was reviewed

1. Read the routes and services of the new surface: `security.current_user` / `booklet_user`,
   `services/access.py` (`Reach`), `units.py`, `unit_upload.py`, `transfers.py`,
   `delegation.py`, `unit_flow.py`, `unit_guard.py`, `content_deletion.py`, `overview.py`, the
   lockout path in `services/auth.py` and `api/ratelimit.py`, and the email texts.
2. Extended the sweeps to every operation and both stacks, wrote the admin portal's journey,
   and attacked the file-name parser and the lockout with tests; each fix got a mutation check.

## Findings and fixes

| # | Area | Finding | Sev. | Fix | Evidence |
| --- | --- | --- | --- | --- | --- |
| F18 | Input | Roll numbers (file names and the roster) were normalised with `str.upper` after NFKC, so non-ASCII letters turned into ASCII ones: `1xx21cs00ı.pdf` (dotless i) became `1XX21CS00I`, a sharp s became `SS`. A name that reads as one roll number could attach a booklet to another student; D188 says non-ASCII letters are refused | Low | `normalise_usn` upper-cases ASCII letters only; anything else stays and fails the `[A-Z0-9]{4,20}` check (`bad_name` for a file, a row error in the roster). Full-width forms still fold through NFKC (D188). D213 | `core/tests/test_units.py` (three new names), `test_roster.py::test_a_usn_with_a_letter_that_upper_cases_into_ascii_is_refused`, `test_security_p30.py`; mutation checked (3 failures) |
| F19 | Auth | The shared admin login is locked per client address (D179), and the per-address rate limits key on the address: an IPv6 client holding a /64 (the usual allocation) could take a fresh counter for every guess | Low | `address_bucket`: an IPv6 address counts as its /64 (an IPv4-mapped one as the IPv4 address), for the lockout source and every per-address rate limit (`ip_of`). The identity store still keeps only a digest. D214 | `test_api_auth.py::test_an_ipv6_client_cannot_dodge_the_admin_lockout_inside_its_64`, `test_security_p30.py`; mutation checked |

No finding of severity Medium or High: every check below held.

## What holds

- **Capabilities on the server.** Every route calls `current_user(unit, who, capability)` and
  the services check again (`require`). `tarn_api.persona_sweep` classifies all 108 published
  operations; the 93 that need a capability are called by the admin, an SME and the Governor
  of one college with that college's own ids, now **on PostgreSQL too**
  (`test_each_persona_is_allowed_or_refused_on_postgres`, P30). A persona without the
  capability gets 403 "Your role cannot do this.", whatever the ids.
- **Entitlements and units on the server.** Content is filtered by the SME's subjects, booklets
  by subject **and** unit (`Reach`, D178, D187); another subject's or SME's content, unit or
  booklet is 404, like another college's (the "physics SME" sweep, the journey: the second SME
  meets 404 before the transfer, the first after it). Units are offered and transferred only to
  active SMEs entitled to the subject (D186, D191); a closed unit refuses every write (409,
  service guard and database triggers, D199, D204).
- **Another college.** `tarn_api.tenancy_sweep`: 71 operations called by college B with
  college A's ids answer 404 and change nothing, in memory and **on PostgreSQL including the
  Governor's freeze and frozen-record routes** (they were skipped there before P30).
- **RLS on the new tables.** `sme_subjects`, `units`, `delegation_requests`, `unit_transfers`,
  `unit_submissions`, `unmarked_booklets` and the three `frozen_*` tables are college tables with
  RLS forced; `test_pg_security` sweeps them with crafted reads and writes as `tarn_app`, and
  `test_pg_admin_portal.py` (P30) checks them by name, that every reference to college data is a
  composite `(college_id, …)` key, and tries all 20 such keys with another college's parent row
  (12 as `tarn_app`, 8 whose copy would collide with the row's own key by the owner): each is
  refused by the foreign key.
- **File names.** Only the last part counts, they are never storage keys, never logged and
  never audited (`unit.uploaded` holds counts per outcome; the journey checks every audit event
  for the five roll numbers and the mistyped one). Length capped (255), PDF checked by its first
  bytes, at most 20 files per request, body cap per route.
- **Emails.** Assignment, transfer (both SMEs), return: unit code, paper title and exam code,
  subject, student year, due date. No student name, roll number or answer text (the journey
  checks every email it sends); the transfer reason is not emailed. The return note is the
  admin's own text and is sent as written (D200): the admin should not type student data there.
- **The admin never reaches marks.** `persona_sweep.MARKS_AND_TEXT` (review, sheets, page text,
  evaluated list, segments, drawings, the keys) is refused to the admin; the journey reads every
  admin screen's data (accounts, papers, SMEs, units, unit detail, booklets, booklet detail,
  transfers, students, dashboard, progress) and finds no mark, credit, suggestion, answer text,
  review or sheet field, and no page image, original or text link; `test_api_overview` checks the
  dashboard schemas for mark, score, speed and accuracy fields.
- **The shared admin login.** Failures count per client address bucket (F19), so a device
  guessing wrong does not lock the other staff out; every refusal hashes once (D153); the
  per-(institution, email) and per-address rate limits stay in front.

## Accepted risks and open items (P30)

- **Lockout and rate limits per instance (O106, O107).** The admin's real brute-force guard is
  the per-account rate limit (10 per 15 minutes) and Cloud Armor; each Cloud Run instance counts
  on its own, and per-address counter rows are never pruned.
- **Free-text fields reach other people.** The return note goes to the SME by email; transfer
  and decline reasons and the SME's request reason stay in the app and the audit log. Nothing
  stops an admin or SME typing a student's name there; the screens could say so (O139).
- **Who unlocks the admin.** Nobody but the admin: a password reset (or recovery code) clears
  every counter. The operator has no unlock command (O109).

## Tests and checks run (P30)

New: `api/tests/test_e2e_admin_journey.py` and `test_admin_portal_journey_on_postgres` (the
journey, P30 item 2), the persona sweep on PostgreSQL, the Governor routes in the PostgreSQL
tenancy sweep, `adapters/tests/postgres/test_pg_admin_portal.py`,
`core/tests/test_security_p30.py`, the F18/F19 tests above. Mutation checks: the ASCII-only
upper-casing (3 tests failed) and the /64 bucket (1 failed), each reverted. Totals are in the
Progress log P30.

---

# SME portal review (P38)

11 Nov 2026 · scope: what Stage G added (P31–P37): the SME frame and figures, the student and
question lists, delegation with a suggested SME, schemas and papers (blueprint document 1.2),
the structure lock, the question paper PDF, the question editor and its usage check, profile
fields, My Reports, notifications and the due-date sweep, the global search. References:
D215–D228 (provisional, awaiting the boss) and D229–D244.

## How it was reviewed

1. Read the routes and services of the new surface: `services/search.py` and
   `domain/search.py`, `domain/notifications.py` and `services/notifications.py`,
   `services/reminders.py`, `services/paper_sheet.py` and `domain/paper_sheet.py`,
   `services/delegation.py` (`candidates`, `available`), `services/blueprint_lock.py` and
   `BlueprintService.update`, `BookletService.register`, `AccountService.update_profile`, every
   schema that carries a user (`UserOut`, `DelegateOut`, `SuggestedSmeOut`, `UnitOwnerOut`).
2. Checked that the persona and cross-college sweeps reach every new operation, added
   Stage G checks on both stacks, wrote the SME portal's journey (in memory and on PostgreSQL +
   MinIO) with the scans below, and attacked each finding with a test and a mutation check.

## Findings and fixes

| # | Area | Finding | Sev. | Fix | Evidence |
| --- | --- | --- | --- | --- | --- |
| F20 | Integrity | **Structure lock race.** `BlueprintService.update` asked whether a booklet pins the paper, then saved a new version; `BookletService.register` read the newest version and pinned it. Two transactions at once (PostgreSQL READ COMMITTED) could both pass: a booklet pinned v1 while v2 changed the structure, the mixed unit D222 forbids | Low | Port `ContentRepository.hold_blueprint(college, blueprint, exclusive=)`: a transaction-level advisory lock (`pg_advisory_xact_lock` / `_shared` on a hash of the id, parameterised). A save holds it exclusively **before** reading the newest version; an upload holds it shared before reading the paper; uploads do not wait for each other. In memory a recorded no-op. D245 | `core/tests/test_papers.py::test_a_save_and_an_upload_hold_the_paper_before_reading_it`; `adapters/tests/postgres/test_pg_sme_portal.py::test_a_new_paper_version_waits_for_an_upload_in_flight` (shared + shared passes, shared blocks exclusive and the reverse, released at commit); mutation checked (hold removed from `update`: 1 failure) |
| F21 | Entitlement | **The paper PDF printed another subject's question.** `PaperSheets` read every linked question without a subject check. Since P34 a link must name a question of the paper's subject (D234), but any version can be asked for, and a version saved before P34 may link another subject's question: its text reached an SME entitled only to the paper's subject | Low | Only questions of the paper's subject are printed; any other link reads as not linked. D246 | `core/tests/test_paper_sheet.py::test_a_question_of_another_subject_is_never_printed`; mutation checked (check removed: 1 failure) |

No finding of severity Medium or High.

## What holds

- **Search scope** (D243). Units: those the SME owns now (`Reach.units`); students: only in
  those units (`find_students` filters by unit id, `LIKE` escaped); papers, schemas and
  questions: only the SME's subjects (`Reach.subjects`). The journey checks it from three sides:
  the owner finds the unit, its student and the paper; a colleague of the same subject finds
  the paper but not the unit or the student; an SME of another subject finds nothing; after the
  transfer the first SME finds nothing of the unit. The tenancy sweep searches college B for
  college A's student names, roll numbers, unit code, paper titles and question code: nothing.
  Mutation: searching every unit's students failed the journey (and, since P37, the PostgreSQL
  contract). The query is 2–80 characters after NFKC, refused without echoing it, rate-limited
  (60 a minute per user), never logged (the access log drops query strings) or audited.
- **Notification payloads** (D241). The domain refuses any key but `unit_code`, `due_date`,
  `request_id` and `note`, and a note on anything but `returned`. The table's CHECKs, forced RLS
  and the column grant (the app role may set `read_at` only, never delete) hold as `tarn_app`
  (`test_pg_notifications`, `test_pg_sme_portal`). The journey reads every notice of three SMEs
  and finds only those keys and no student name, roll number or answer text. A notice keeps the
  unit's code after the unit moves away; opening it answers 404 (accepted: the SME knew it).
- **The paper PDF** (D235). `PaperDocument` has no field for keys, rubrics, reference answers
  or glossaries; the journey extracts the PDF's text with PyMuPDF and finds the exam code and
  both questions but none of the four key and rubric texts; another subject's SME gets 404.
  With F21 only the paper's subject's questions are printed.
- **Suggested-SME listing** (D230). `GET /units/{id}/delegates` returns `{id, name}` only, for
  the owner of an open unit, of SMEs who are active and entitled (`may_own`) and not the owner.
  The journey: exactly the colleague, not the SME of another subject, not the owner; the
  request's audit event holds the suggested id and the reason's length, not the reason; the
  admin's inbox shows `{id, name, available}`. The SME's own request list also shows
  `available` (whether the colleague can still take the unit): accepted, a yes/no about a
  colleague the SME chose.
- **Profile fields** (D239). `employee_id` and `department` appear only in `UserOut`, which is
  returned for the caller's own account (`/auth/me`, sign-in) and to the admin (`/accounts`);
  every other schema naming a person carries an id and a name. The journey stores an employee ID
  and department for each of three SMEs and finds no SME response carrying another SME's email
  or employee ID. Only the admin edits them (`manage_smes`; an SME or the Governor 403, checked
  by the persona sweep), audited with field names and before/after values (staff data, user
  decision). As `tarn_app`, college B neither reads nor changes A's values
  (`test_pg_sme_portal`).
- **Structure lock** (D233). The rule is a whitelist (`METADATA_FIELDS`): anything not named is
  compared and refused, so a new header field is locked by default; schemas are never locked.
  The journey: after the upload, changing the exam code is 409 "…clone it to change the
  structure", the title is allowed. F20 closes the race between a save and an upload.
- **Sweeps.** The persona sweep classifies all 123 published operations and calls the 108 that
  need a capability as admin, SME and Governor, in memory and on PostgreSQL;
  `test_the_stage_g_operations_are_swept` names the 16 Stage G operations and checks each is
  swept by both sweeps and open to the right persona only (the SME's own views: SMEs only; the
  profile edit: the admin only). The tenancy sweep calls the 78 college operations with
  another college's ids (404) and, new, reads B's schemas, papers, notifications, search,
  figures and reports for A's ids (`test_stage_g_lists_show_only_the_callers_college`).
- **RLS on the new table and columns.** `notifications` and the tables holding the new
  columns (`users.employee_id`, `department`; `exam_blueprints.kind`, `target_batch`,
  `weightage_note`, `description`, `descriptor`, `from_schema`;
  `delegation_requests.suggested_to`) are college tables with RLS forced; a notice's
  references are composite `(college_id, …)` keys (B's notice naming A's SME or unit is refused
  by the foreign key); B's crafted reads of A's rows find 0 and crafted updates change 0; the
  app role cannot update blueprint versions at all (`test_pg_sme_portal.py`).

## Accepted risks and open items (P38)

- **Free text** (O139, unchanged): the return note travels in a notice and an email, the
  delegation reason stays in the app; nothing stops someone typing a student's name there.
- **Advisory key collisions** (F20): two blueprints whose id hashes collide wait for each other;
  correct, only slower.
- **Overdue notices pile up** (O161) and the bell lists 20 (O162): usability, not exposure.
- **The reminder run on Google Cloud** is validated, never applied (O164).

## Tests and checks run (P38)

New: `api/tests/test_e2e_sme_journey.py` and `test_sme_portal_journey_on_postgres`
(`tarn_api/sme_journey.py`), `test_the_stage_g_operations_are_swept`,
`test_stage_g_lists_show_only_the_callers_college`,
`adapters/tests/postgres/test_pg_sme_portal.py` (4), the F20 and F21 tests. Mutation checks,
each failed a test before it was reverted: the hold removed from `update` (F20), the subject
check removed from the PDF (F21), the search's unit filter widened to every unit (journey).
Totals are in the Progress log P38.

# Governor portal review (P44)

4 Dec 2026 · scope: what Stage H added (P39–P43): the Governor frame and dashboard, the review
before the freeze (preview), the send-back, the unit's sheet PDFs, analytics and the pass
percentage, SME workload, the audit log browser, report requests, and the Stage H notices and
emails to the Governor and the admin. References: D247–D260 (confirmed by the user, D259) and
D261–D271.

## How it was reviewed

1. Read the new surface: `services/unit_marks.py` and `domain/unit_marks.py`,
   `UnitFlowService.preview`, `_record`, `submit`, `return_`, `freeze` and `_unit_email`, the
   marks and sheet PDF routes in `routes/units.py`, `services/analytics.py` and
   `postgres/analytics.py`, `services/governor.py`, `services/audit_log.py`,
   `domain/audit_view.py` and `postgres/audit_log.py`, `services/report_requests.py` (and its
   emails), `services/notifications.py` (`Notices`, `active_with_role`), every Stage H schema,
   migrations 0023–0026, and the Governor's pages (`frontend/src/pages/governor/`: filters in
   the address, the query cache).
2. Checked that the persona and cross-college sweeps reach every new operation (new
   `test_the_stage_h_operations_are_swept`, `test_stage_h_reads_show_only_the_callers_college`),
   checked the new table and columns as `tarn_app` (`adapters/tests/postgres/test_pg_stage_h.py`),
   wrote the Governor portal's journey (`tarn_api/governor_journey.py`, in memory and on
   PostgreSQL + MinIO) with the scans below, and made four mutation checks.

## Findings and fixes

No finding of severity Medium or High, and none of Low that needed a code change. What the
review found to watch is under "Accepted risks and open items (P44)": O171 (small groups in
the analytics, before Stage I publishes figures) and the costs already open as O166/O167.

## What holds

- **Marks never reach the admin or an SME** (D167, D248). Every marks route needs
  `view_marks`, `view_workload`, `view_audit` or `set_pass_percent`, which only the Governor
  holds: the core test on the table (`test_the_admin_never_sees_marks`), the persona sweep on
  both stacks and `test_the_stage_h_operations_are_swept` (each Stage H operation open to
  exactly the personas named; no `view_marks` operation open to anyone but the Governor; no
  operation needing a Stage H capability left off the list). The journey calls the marks, a
  sheet PDF, the dashboard, the analytics, the audit log and the pass percentage as the admin
  and as both SMEs: 403 each time. **Sheet PDFs**: the Governor's unit route is `view_marks`
  only, `private, no-store`, named by the sanitised roll number; the SME's own routes stay
  `evaluate` (the admin 403, P30). **Notices**: the journey reads every notice the Governor, the
  admin and both SMEs got and finds only id, kind, unit or request id and code, purpose, due
  date, the return note and `returned_by`. **Emails**: no student name, roll number, answer
  text, `%` or "percent" in any of them. **Audit rows**: the units' and freeze's events hold
  counts, ids and states; the admin's reads (`admin_get`: units, unit detail after the freeze,
  overview, progress, notifications, report requests) carry no key naming a mark, score,
  sheet or answer. The SMEs' responses never carry `mean_percent` or `pass_rate`.
- **The audit browser leaks no before/after** (D254, D269). `AuditRow` and `AuditEventOut` have
  no such field; the journey walks every page of the journey college's log and finds no
  `before`, `after`, `booklet_id`, `student` or `note` key and none of the students' names,
  roll numbers, answer text, the return note or the report's text in any page. P42's mutation
  (mapping `after` into the row) failed `test_no_detail_ever_leaves`; not repeated here.
- **Report-request text is neither audited nor emailed** (D255, D270, D271). The audit events
  `report.requested|initiated` hold ids, purpose, state, version and `note_given`/`role_given`;
  the journey scans every audit event of the college for the title, scope, note and passed-to
  name: none. The admin's email carries the title, purpose, period and needed-by (D260), never
  the scope or note; the Governor's carries neither the passed-to name nor a note. Mutation:
  the scope added to the email failed the journey.
- **The preview writes nothing** (D251, D263). The journey reads the review of a submitted unit
  three times (with and without filters) and checks that the college's audit events are
  unchanged, the unit's version is unchanged and `GET /units/{id}/frozen-record` still answers
  404; after the freeze the frozen rows equal the preview's (sheet links aside). Mutation: the
  preview made to save the frozen record failed the journey (and P40's
  `test_the_preview_writes_nothing_and_audits_nothing`).
- **The pass percentage changes figures, not records** (D250, D267). The journey sets 50 after
  the freeze: every group's mean, median, lowest, highest and distribution, the unit's rows and
  the frozen record stay identical; only `passed`, `pass_rate` and `pass_percent` move. As
  `tarn_app`, college B neither reads nor changes A's `colleges.pass_percent` (0 rows) and the
  CHECK holds for its own row.
- **Cross-college.** The tenancy sweep calls the 85 college operations with another college's
  ids (404), including the marks, the sheet PDF, the question analysis and the four report
  request routes as college B's Governor; new, B's Governor reads every Stage H view that takes
  no id (dashboard, workload, analytics options, groups, agreement and trend, pass percentage,
  audit log with A's unit code, options, report requests, the bell) and finds none of A's
  units, codes, subjects, accounts, notices, audit events or report request. The journey does
  the same from a second new college against frozen units, and its Governor gets 404 for the
  journey's marks, frozen record, report request, question analysis and sheet PDF.
- **RLS on the new table and columns.** `report_requests`, `colleges.pass_percent` and
  `notifications.report_request_id` are on forced-RLS college tables (enumerated from
  `information_schema`); `report_requests` is in the generic crafted-query tests (rows in both
  colleges); the app role cannot UPDATE a notice's subject or payload, a request's title,
  scope, note, purpose, requester or college, and cannot DELETE either table; B finds 0 of A's
  requests or report notices and its updates change 0 rows (`test_pg_stage_h.py`, with P43's
  composite-FK and CHECK tests).
- **Logs and the browser.** The marks review takes a name or roll number in `?q=`; the API's
  access log and the Terraform load balancer drop query strings (F2), and the query cache is
  cleared on sign-out (F6). The filter stays in the Governor's own browser history (accepted,
  as for the SME's student search).

## Accepted risks and open items (P44)

- **Small groups** (new O171): analytics show a group of fewer than 5 marked booklets, marked
  "small group", including its lowest and highest percent: one student's mark when the group
  is one booklet. Accepted for the Governor, who reads individual marks anyway (D167); a Stage I
  report built from these aggregates must suppress them (later_stages Stage I question 4).
- **Free text** (O139, unchanged): the Governor's return note travels in a notice and an email
  to the SME; a report request's title is emailed to the admin. Nothing stops a student's name
  being typed there.
- **Cost of the Governor's reads** (O166, O167, unchanged): the preview is rebuilt per request
  and students are read one by one; analytics are SQL aggregates without a per-route rate
  limit. One Governor per college (D257) bounds it.
- **The shared admin login** (D161): one person reading a notice reads it for every admin.

## Tests and checks run (P44)

New: `api/tests/test_e2e_governor_journey.py` and `test_governor_portal_journey_on_postgres`
(`tarn_api/governor_journey.py`), `test_the_stage_h_operations_are_swept`,
`test_stage_h_reads_show_only_the_callers_college`,
`adapters/tests/postgres/test_pg_stage_h.py` (4). Mutation checks, each failed a test before it
was reverted: the admin given `view_marks` (the journey and `test_the_stage_h_operations_are_swept`);
the preview saving the frozen record (journey); the report's scope added to the email
(journey); the return note written into the `unit.returned` audit event (journey). Totals are
in the Progress log P44.
