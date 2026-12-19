# Acceptance — Tarn AI Evaluation (P22; admin portal: P30; SME portal: P38; Governor portal: P44)

Date: 7 Oct 2026 (section 3: 29 Oct 2026; section 4: 11 Nov 2026). Parts: (1) the running app compared with the prototype `docs/project_idea.html`, screen by screen; (2) the requirement checklist R1–R7 and C8–C30 of requirements v0.7; (3) the admin portal compared with `newrequirements/admin_portal.html` and the status of the new requirements D159–D169 (P30); (4) the SME portal compared with `newrequirements/sme_portal.html` and the SME portal specification, and the status of the provisional decisions D215–D228 (P38). Measured error rates are in `docs/benchmarks/summary.md`.

How the comparison was made: the prototype served from `docs/` and the app (`make up`, `make seed`, signed in as a seeded DEMO_COM teacher) side by side in Chrome, same window width; every screen of the prototype was opened in both, then the DOM and layout of the app screens were checked at laptop and phone width.

## 1. Prototype comparison

The prototype is the look and the layout; where the build plan or a requirement forced a different shape, the difference is listed with its reason. **D51** (user, 2026-10-03) is the standing rule: the build plan's tab names and scope win, and prototype-only features are added when the user asks.

### Visual gaps found and fixed in P22

| # | Where | Gap | Fix |
| --- | --- | --- | --- |
| V1 | Step 2, AI Segmentation (`PagePanel.tsx`) | With a long booklet (many answers) the right column is thousands of pixels tall. The scanned-page panel stretched to the same height and centred the page vertically, so the page sat far below the fold in a black box (seen with a 12-page booklet: the page was 8,000 px down). The prototype's page panel is short and stays beside the segments. | The panel is `self-start` and sticky (`lg:sticky lg:top-20`): the page stays in view while the segment list scrolls. |
| V2 | Q&A DB banner | "New Question" was a dark outlined chip; the prototype's primary action is the solid purple→indigo gradient button with a shadow (`px-4 py-2 text-sm`, rounded-xl). | `QnaPage.tsx` uses the prototype's classes. |

Everything else compared (header, tab bar, status pill, avatar, banners, glass panels, colours, fonts, filters, detail view, both modals, the three steps, the schema designer, the footer) matches the prototype's look; the differences below are structural.

### Screen by screen

| Screen | Matches the prototype | Intended deviations (reason) |
| --- | --- | --- |
| **Navigation** (top bar, mobile sub-bar) | Logo tile, "TARN KNOWLEDGE" wordmark, "AI STUDIO" tag, subtitle, active-tab chip, status pill, avatar; mobile sub-bar below the header. | Tab labels "Q&A DB", "AI Evaluation", "Schema Designer" (mobile "Q&A DB", "AI Eval", "Schema") instead of "Q&A Repository", "Paper & Blueprint Designer", "AI Bulk Scan & Eval": the build plan's names (D51). A fourth tab **Evaluated** (approved booklets and result-sheet PDFs, D128) — the brief's result sheets need a home (R/C19: dropped answers shown on the sheet). The status pill shows the live API and worker state instead of "AI Generator Ready" (there is no generator: D51). The avatar is the user's initials with a menu (profile, recovery codes, sign out, admin for admins): sign-in exists (R7 tenancy). |
| **Q&A Repository** (list) | Banner, filter bar, "Showing n of m", question code in mono, difficulty pill, marks pill, "Open ›". | **Cards instead of the prototype's table, and an extra Difficulty / Topic / Code filter** (build plan P7: "question cards (code, difficulty pill, marks, subject, reference key count)"; D51). "Showing 12 of 35" pages the list because the bank is real (the college's own seeded questions). **No "Bulk Import Questions"**, **no Category column** (it is Topic): prototype-only, D51. Each card shows its version and a "Synthetic key" badge (C8, C9). Since P23 the list holds only the college's own questions (D165): the "My college only" filter and the owner line are gone. |
| **Q&A detail** ("Double-click any row") | Back link, code / subject / topic chips, difficulty, the question, "Benchmark answer keys" list. | An explicit **Open** button and the address `?question=<id>` instead of double-click (keyboard and Back button). Extra: "Test in AI Evaluator", "Edit question" (the college's teachers; the admin account reads only, P23), per-key Edit / Remove (retire), rubric criteria, glossary, key files and reference diagrams with the graph editor (C8, C9, C12, C23, R5, R6). "Copy to my college" was removed in P23: content is private to the college (D165). The prototype's per-mark-tier "answer variants" are replaced by reference answers with rubric criteria (C25: marks come from weighted criteria). |
| **Modal: Add New Question** | Title, question text, subject, topic, marks. | A taller modal: difficulty, code (unique within the college), "+ New" subject, benchmark answer and the **rubric editor** (list, numeric, semantic, diagram criteria with weights that must sum to the marks) (C8, C13, C25, R5, R6). "Category" is "Topic"; "Marks Tier" is "Max marks" (any positive number: QP-CI has 2, 5, 10 mark questions and K-AI1 has per-step marks, C12). |
| **Modal: Upload Answer Key** | Title, answer-type and text fields. | PDF/PNG/JPEG file upload (10 MB) with optional keywords, plus the **"Keys hold no student data" confirmation** that must be ticked (C9). The prototype's text-only variant is the reference answer field. |
| **Scan Upload** (step 1) | Banner with the stepper, dashed drop zone with the cloud icon and title, "Uploaded student submissions (n)" grid, "Run Eval". | A **student picker and exam select above the drop zone** (the roster pick stays: C15; the exam blueprint is needed to split and score: C12). The drop zone stays off until both are chosen and when the teacher has 5 booklets in the machine (C30: queue of 5, one booklet at a time). One drop = one booklet. Cards add status, USN, exam, pages, result, delete, and a **retake panel** for blurred or glared pages with "use anyway" (C11: phone photos, retake prompt at upload). The text reads "a PDF, or JPEG and PNG page scans in page order" (C14: pages vary). |
| **AI Segmentation** (step 2) | Two panels: the scanned sheet with a green box "SEGMENTED Q#" and the right "AI Cropped OCR Extracted Segments" cards, cyan "Proceed" button. | Page navigation (booklets run 4–18 pages, C14), a box per answer and an amber tray of unassigned text (C10: out-of-order, continued, unlabelled answers), the answer text as one paragraph as in the prototype with unsure lines highlighted (no OCR figures, D157), editable and struck-out lines (struck-out text must not be scored, requirements "Facts: Handwriting"), split / move boundary / merge / reassign, Re-Segment, the diagram graph editor (C23, R6), and the lock note (P15: one teacher at a time). The scan beam shows while the machine works, as in the prototype's CSS. |
| **Evaluation** (step 3, three panels) | Panel A "Answer mapping" (reference key beside the student's text), Panel B "AI diagnostic reasoning" (suggested marks), Panel C "Teacher override & feedback" with the pink Save button; "Back to Segments"; "Evaluating Student". | Panel A adds the question match and items matched (C10, C13); Panel B adds relevance (no OCR figures, D157), flags, per-criterion credit and reason, the diagram check and the optional LLM second opinion (R5, R6, C13, C25, P19); Panel C is an **Override AI Score** switch in the paper's mark step, feedback tags, remarks, **Approve answer / Skip / Reopen** instead of "Save Marks": nothing is final until the teacher approves (CLAUDE.md rule 7). Added: answer strip with progress, **Booklet summary** with "not counted" markers for answers outside "best N" (C19), Approve booklet, amendments with sheet versions, and "Save & Export Grade Sheet" (the PDF, P18). |
| **Schema Designer** | Banner, "Exam header and marks config", section table, **realtime JSON spec** pane with "Sync active", live total marks and question count. | Replaces the prototype's three steps (design / saved schemas / live paper studio) with one **blueprint designer**: sections with a method, "any N of M" choice rules, OR pairs, sub-parts, per-step marks, "fill section", renumber (C12: the prototype's sections × count × marks cannot express QP-CI or QP-IPR); the JSON pane is the public blueprint document v1.0 with **server-side validation** and a validity badge in place of "Sync active" (R3: schema as a versioned contract, D58). Copy JSON, Download .json, Reset. **Not built (prototype-only, D51): "Save Schema" / "My Saved Schemas" and the paper auto-generation / live paper studio.** See O20: today blueprints are saved through the API only; the page does not call the save endpoint. |
| **Footer** | Same: logo, "TARN KNOWLEDGE SERVICES", © line, tarnknowledge.com link. | None. |
| **Public pages** (`docs/MainLogin.html` look) | Landing, sign-in, register, forgot / recover / reset, verify, invite. | Listed in `docs/notes/subsystems.md` ("Deviations from the references", 10 items). Marketing figures are placeholders (D52). Legal pages do not exist (O16). |

### Not compared

The prototype's demo data (Alex Mercer, Physics PHY-Q101) is illustrative; the app is checked with the seeded colleges and with one real sample booklet scanned on the development machine (student data stays under `var/` and in the local database: nothing of it is in this file).

## 2. Requirement checklist

Status: **Met** (built and tested), **Partly met** (built, with a stated limit), **Open** (not built, or waiting for something the user must supply). Evidence names a test (`path::test`) or a screen. All backend tests are `backend/<package>/tests/...`.

### R1–R7 (boss's emails)

| ID | Requirement | Status | Evidence |
| --- | --- | --- | --- |
| R1 | Core logic isolated from inputs | **Met** | `tarn_core` imports no web, DB, cloud or adapter module: import-linter contracts in `backend/pyproject.toml` ("tarn_core is pure…", "Layers…"), run by `make lint`. Core takes plain data through ports (`core/tests/test_ports.py`); every service runs on `tarn_core.testing.InMemory`. `adapters`: PageSources folder, stream, GCS event (`adapters/tests/test_platform_adapters.py`). |
| R2 | Runs on AWS, a CLI or any platform | **Partly met** | CLI: `tarn evaluate FOLDER\|-` (`cli/tests/test_cli_evaluate.py`; `api/tests/test_api_cli_parity.py::*` shows the CLI and the API give identical marks). Google Cloud adapters and Terraform in `deploy/gcp/` and AWS config-only adapters (S3, KMS) exist but **nothing ran on a cloud account** (O102); the CLI knows only the demo seed's exams (O101). |
| R3 | UI switchable; schema not wired to the UI | **Met** | One OpenAPI document `docs/api/openapi.json` (`api/tests/test_openapi.py::test_published_openapi_document_is_current` fails when stale); public blueprint schema `docs/api/blueprint.schema.json` (`adapters/tests/test_blueprint_schema.py`); the web app is a generated-client consumer; the CLI is a second client. |
| R4 | Fallback OCR framework: several engines, best chosen dynamically | **Met** | Best-of-N per line with selector `S = w·p̂ + α·agree + β·lex` (`core/tests/test_ocr_selector.py`, `test_ocr_reader.py`, `test_ocr_align.py`); engines PaddleOCR, Tesseract, TrOCR local, Textract / Azure / Document AI cloud (off by default). Measured: selector CER 22.8 % vs best single engine 27.4 % (`docs/benchmarks/summary.md`). |
| R5 | Semantic nearness, NLP without LLM first, LLM later | **Met** | List / numeric / semantic scorers (`core/tests/test_scorers.py`), local `gte-small` embeddings with calibrated bands, similarity never the mark (`test_scoring_service.py`); the LLM is one more `Scorer` and a second opinion, off by default (`adapters/tests/test_llm_adapters.py::test_the_llm_is_off_by_default_and_builds_nothing`). Calibrated on a public typed set, not on teacher marks (O60). |
| R6 | Handwritten vs digital diagram comparison, (a)–(g) | **Partly met** | (a) similarity, (b) labels snapped to a glossary, (c) missing, (d) anomalies, (e) node/label validation, (f) edge comparison, (g) JSON document: `core/tests/test_diagram_compare.py` (missing node, extra node, reversed edge, disconnected part, dangling arrows, glossary snap), `docs/api/diagram-comparison.schema.json`, `adapters/tests/test_diagram_schema.py`. Flowcharts, block diagrams, networks, trees only; circuits, plots, labelled drawings are unscored (O73); detector trained on public data, **no handwritten engineering diagram from a real booklet was available** (C24). |
| R7 | Colleges are tenants; question schema global | **Met, changed by D165** | Colleges are tenants: RLS on every college table, content tables included since P23 (`adapters/tests/postgres/test_pg_security.py::test_app_role_cannot_bypass_rls`, `::test_crafted_reads_see_only_own_college`, `::test_crafted_writes_cannot_reach_another_college`, `::test_content_is_the_colleges_own`, `::test_rls_cannot_be_switched_off`, `::test_audit_is_append_only`; `test_pg_isolation.py`, `test_pg_content.py`); cross-college sweep of every operation, content as "college" (`api/tests/test_api_tenancy_sweep.py`); `core/tests/test_isolation.py`, `core/tests/test_content_privacy.py`; blob store bound to the session's college, content files under `college/{id}/content/` (`core/tests/test_security_p21.py`). **The "question schema global" half is reversed by the boss (D165):** questions, keys, rubrics, glossaries, diagrams, key files and papers are private to each college; only the OCR and scoring calibrations stay global (D72). Review: `docs/security-review.md`. |

### C8–C30 (conflicts)

| # | Topic | Status | Evidence and what is left |
| --- | --- | --- | --- |
| C8 | Questions without a faculty key | **Open** (by design) | Dev keys are generated and badged "SYNTHETIC – dev only, needs teacher validation" (`core/tests/test_seed.py::test_every_unkeyed_question_has_a_synthetic_key`; badge in Q&A DB). QP-CI, QP-IPR and Assignments still need teacher keys (O29, O30). |
| C9 | Keys hold no student data | **Met** | `key_files` check constraint and the upload confirmation: `api/tests/test_api_questions.py::test_the_no_student_data_confirmation_is_required`, `core/tests/test_question_bank.py`; modal text on screen; seed holds no student data (`core/tests/test_seed.py::test_roster_is_fictitious`). |
| C10 | Out-of-order, continued, unlabelled, rewritten labels | **Partly met** | `core/tests/test_segmentation.py` (`test_b_ci2_order`, `test_b_ipr1_order`, `test_unlabelled_continuation_joins_the_previous_answer`, `test_unlabelled_block_found_by_similarity`, `test_rewritten_question_used_as_a_heading`); teacher edits on step 2. Measured page agreement 0.84 Jaccard on nine booklets labelled by Claude, not by a teacher (O54, O55); see summary. |
| C11 | Teacher phone photos, retake prompt | **Met** | `adapters/tests/test_page_cleaner.py` (dark table, shadow, perspective, neighbouring page, sideways page, blur, glare), `core/tests/test_page_pipeline.py::test_the_quality_gate_flags_pages_with_reasons`, `test_use_anyway_overrides_one_flagged_page_at_a_time`; retake panel in step 1. Gate thresholds were set from synthetic blur (O36). |
| C12 | Any N of M, OR, sub-parts, split marks | **Met** | `core/tests/test_blueprint_document.py::test_qp_ci_5_of_7_x_2_4_of_7_x_5_2_of_3_x_10_is_50`, `::test_qp_ipr_with_or_pair_and_split_sub_parts_is_60`, `core/tests/test_choice_rules.py`; Schema Designer screen. |
| C13 | Fluent off-target answers | **Partly met** | Off-target guard and flag, similarity only feeds credit: `core/tests/test_scoring_service.py::test_b_ci2_q12_pattern_is_flagged_off_target_despite_keyword_credit`; the teacher decides in Panel B/C. Flags catch under half of the disagreements (O61); no UI for the off-target terms (O64). |
| C14 | Booklets of 4–18 pages, not 25 | **Met** | Page count is data, not an assumption: `core/tests/test_page_pipeline.py` (page cap setting, `test_too_many_pages_ends_the_booklet_as_failed`); real 12-page booklet in step 2. University booklets may differ (C18). |
| C15 | Name/USN from the roster | **Met** | Roster search in step 1 (`api/tests/test_api_auth.py::test_roster_import_and_search`, `adapters/tests/postgres/test_pg_roster.py`); USN normalised (`core/tests/test_values.py::test_usn_is_normalised`). Ticket reading not built, as decided. |
| C16 | Diagrams, tables, formulas | **Partly met** | Tables: layout model finds cells (`adapters/tests/test_ocr_adapters.py::test_ruled_table_cells_from_its_lines`, `::test_unruled_table_cells_from_where_the_text_sits`), but ruled answer pages are often taken for tables (O44). Diagrams: R6. **Formulas and computations: handwriting is read as text only**; no handwritten sample exists. |
| C17 | Assignment 1 Q2 wording | **Met** (tentative) | Seed uses "India, Korea, Japan and China" (`core/tests/test_seed.py`); needs the teacher's confirmation. |
| C18 | University answer booklet layout | **Open** | No university booklet available (U3 Q9). Cover page, ruling, margins and question boxes are untested. |
| C19 | Best N, dropped answers visible | **Met** | `core/tests/test_choice_rules.py::test_best_n_keeps_the_top_marks`, `::test_or_pair_counts_the_higher_alternative`, `::test_ties_resolve_in_paper_order`; "not counted" markers in the booklet summary and `core/tests/test_result_sheets.py::test_answers_not_counted_stay_on_the_sheet`. |
| C20 | Dev data usable | **Met** | Tarn approved internal use of the samples; they stay under git-ignored `samples/`, `var/`; CI refuses tracked `samples/`, `var/`, `.env`. |
| C21 | "Boosting" = best-of-N | **Met** | As R4. |
| C22 | Run-time proxy for accuracy | **Met** | The selector uses engine confidence, agreement and lexicon hits; true per-engine accuracy is measured offline on hand-transcribed lines (`tarn bench ocr`, 267 lines) and can be fitted as calibrations (`core/tests/test_ocr_calibration.py`, `test_ocr_benchmark.py::test_calibrated_selector_is_scored_only_on_pages_it_was_not_fitted_on`). Measured calibration did not beat raw confidence yet (summary). |
| C23 | Reference diagram as nodes/edges, teacher can edit | **Partly met** | PNG upload → recognition → graph and glossary (`core/tests/test_diagram_service.py::test_recognising_the_reference_builds_its_graph_and_glossary`); teacher edits as a new version (`::test_teacher_edits_the_reference_as_a_new_version`, `api/tests/test_api_diagrams.py::test_reference_graph_read_edit_and_conflict`); graph editor in Q&A detail. Editing a reference does not re-score booklets already scored (O72). |
| C24 | No handwritten diagram in samples | **Open** | Public flowchart sets only (FC, Flowchart 3b, synthetic). Detector measured on their test splits; real handwritten booklet diagrams will need retraining (O68). |
| C25 | Similarity vs marks | **Met** | Marks = Σ weight × credit of rubric criteria, rounded half-up to the paper's step; similarity maps to credit bands: `core/tests/test_scorers.py::test_answer_mark_is_the_rounded_weighted_sum`, `::test_semantic_bands_and_borderline`; every score stores content and scorer versions (`core/tests/test_scoring_service.py`). |
| C26 | Keys and rubrics stay global | **Superseded (D165)** | Reversed by the boss in Stage F: keys and rubrics are the college's own content with college RLS (migration 0012; `core/tests/test_content_privacy.py`, `adapters/tests/postgres/test_pg_content.py`). Scores still name the exact content versions they used (D30). A paid, read-only Tarn question bank may come later (D165; `docs/notes/subsystems.md` "Question bank"). |
| C27 | Emails are specs, not a build request | **Met** | Resolved in v0.5; recorded here for completeness. |
| C28 | Cost of best-of-N | **Partly met** | Every engine reads every line (decision U5 Q12); cloud engines are off and need three switches (`adapters/tests/test_ocr_adapters.py::test_missing_credentials_or_engines_are_reported_not_hidden`); seconds per page measured (summary). **Cost at 108k–144k pages per term is not measured**, and production compute is undecided (O100). |
| C29 | "Missing" vs "anomaly" | **Met** | `core/tests/test_diagram_compare.py` (missing node with its edges; extra node, reversed edge, disconnected part, dangling arrows as anomalies). |
| C30 | Process one booklet at a time, no batch target | **Deferred** (as decided) | Queue cap 5 per teacher and one booklet at a time (`core/tests/test_page_pipeline.py::test_a_teacher_may_have_a_limited_number_of_booklets_waiting`, `core/tests/test_job_queue.py`; `max_running` 1, D61); batch scale of hundreds is not designed or tested. |

### Summary

- **Met:** R1, R3, R4, R5, R7 (its "global question schema" half reversed by D165), C9, C11, C12, C14, C15, C17, C19, C20, C21, C22, C25, C27, C29. C26 superseded by D165 (P23).
- **Partly met:** R2, R6, C10, C13, C16, C23, C28.
- **Open:** C8 (faculty keys), C18 (university booklet), C24 (handwritten diagram samples).
- **Deferred by decision:** C30.

### What remains before a real college can use it

1. Teacher validation of the keys and rubrics (C8) and teacher-marked booklets: every threshold, weight and calibration is a placeholder until then (O29, O54, O60–O63).
2. A university answer booklet to test layout (C18).
3. A Google Cloud account to run `deploy/gcp/` (O102) and a decision on production compute (O100).
4. A UI to save and list blueprints (O20): the Schema Designer cannot yet store what it designs.
5. Batch scale (C30): direct-to-bucket uploads (O39, O98) and more than one booklet at a time.

## 3. Admin portal (P30)

The boss's mock `newrequirements/admin_portal.html` (git-ignored) set the admin portal's **structure and navigation, not its look** (D159: functionality first, a front-end developer restyles later). The app's admin screens keep the prototype's app look (`.theme-app`), not the mock's slate sidebar and Lucide icons; that is the first standing deviation and is not repeated per row. How it was compared: the mock read section by section (its HTML and script), each against the built screen and its tests (Vitest with a fake API, Playwright `admin.spec.ts`, `units.spec.ts`, `redistribute.spec.ts`, `submit.spec.ts`) and against the API through the admin portal journey (`api/tests/test_e2e_admin_journey.py`, also on PostgreSQL + MinIO). The screens were not opened side by side in a browser against the running stack in Stage F (noted in each Progress log entry).

### Section by section

| Mock section | Built (screen, route) | Matches the mock | Intended deviations (decision) |
| --- | --- | --- | --- |
| **Sidebar and header** ("Admin Console", tenant name, admin's name and role, six items, "System Capacity" box) | `AdminLayout` under `/admin` | The six items in the mock's order and words: Dashboard Overview, SME Directory & Subjects, Upload & Assign Papers, SME Progress Reports, Redistribute Workload, Audit & External Reports; tenant and signed-in name in the header; no Q&A / AI Evaluation / Evaluated / Schema tabs for the admin. | **Look** (D159). On a phone the sidebar is a scrolling row (D182). **No "System Capacity" box** (98.4 %, 4.2 TB / 10 TB were invented figures; the real system status and storage are in the dashboard's health box, D182, D211). One shared admin account, so the header names the account, not a person (D161). |
| **Dashboard Overview** (KPIs: active SMEs, papers evaluated with completion rate, pending with overdue tasks, external audit logs; subject progress bars; admin action log; "Upload Exam Papers", "File Compliance Report") | `OverviewPage`, `/admin`; `GET /overview`, `/overview/system` | SME counts (Active / Idle / Suspended), units with overdue ones, booklets by stage with a progress bar, recent activity, a link to the progress report. | **No marks or accuracy figure** anywhere for the admin (D167). Progress is by stage of the booklets (processing, needs attention, ready to mark, in review, completed), not by subject bars (D208). **No "External Audit Logs / Compliance Ready" KPI and no "File Compliance Report"**: reports come later, built on request (D168, D212). The activity feed shows action, time, actor and unit code only, never details (D210). **Health box** = API, worker, the college's queue and storage used, with "No storage limit is set yet": **limits come with the Provisioner** (D167, D211). |
| **SME Directory & Subjects** (roster with subject and status filters, "Register New SME", assigned subjects, active jobs, status, actions) | `SmeDirectoryPage`, `/admin/smes`, with `SubjectsPanel` | Name, email, subject chips, status Active / Idle / Suspended, Add SME, Edit subjects, Suspend / Resume. | One search box (name, email or subject) in place of the subject and status selects; **no "Active Jobs" column** (open units per SME are in SME Progress Reports, D209). **Subjects are the admin's own list** (add, rename, retire) on the same page, not a fixed four (D160, D181). Idle is **computed** (no open unit), not chosen (D163, D207); "Invited" until the invitation is accepted (D183). Extra: force reset, unlock, **Remove** (refused while the SME owns an open unit, D193). |
| **Modal: Register New SME** (name, email, subject multi-select, initial status Active / Idle / Suspended) | Add SME dialog | Name, email, subjects (at least one). | **No "initial status"**: a new SME is invited by email and is Idle until a unit is assigned (D163, D207). |
| **Modal: Assign / Revoke SME Subjects** | Edit subjects checklist | One checklist per SME. | Removing a subject with open units **asks for their transfer first** (D163, D192); retired subjects are muted and cannot be granted (D181). |
| **Upload & Assign Papers** (subject, exam code / title, **paper count**, due date, "assign to SME" with an **auto-grant warning**, zip/PDF batch, "Dispatch Task Batch", active batches with progress) | `UnitsPage` `/admin/upload`, `UnitDetailPage` `/admin/upload/units/:id`, `StudentsPage` `/admin/upload/students` | A **unit of work** = the batch: paper (with its exam code), subject, student year, SME, due date; the units table with subject / SME / state filters, booklet counts and progress; per-unit upload. | **Auto-grant replaced by entitled SMEs only**: the SME list offers only active SMEs already entitled to the paper's subject; nothing is granted on the fly (D160, D186). The paper is picked from papers the SMEs created (exam code, every slot linked), not typed (D162, D185). **No "Paper Count" and no zip**: one PDF per student, named by the roll number, several files per upload, each refused with its reason (D162, D188); unknown roll numbers are fixed in **Students** (D184) and uploaded again. Retakes (flagged pages, replace a file) are the admin's (D189). States open → submitted → frozen with Return to SME (D197, D200); the mock's "Verified" state is dropped (D164). |
| **SME Progress Reports** (assigned, completed, pending, completion bar, **Avg Speed**, status indicator, "Export Report (CSV)") | `ProgressPage`, `/admin/progress`; `GET /overview/progress` | Per SME: units, booklets, approved, pending, completion bar, status; per unit: progress bar, due date, overdue, state. | **No speed metric** (papers/hour) and no accuracy score (D167). Pending counts open units only; credit follows the unit's current owner ("accounting at the wallet level", D163, D209). "Heavy load" over 100 pending replaces the mock's colour coding. **No CSV export** (reports later, D168). |
| **Redistribute Workload** (choose an overloaded batch, current SME, pending papers to transfer, target SME "with workload capacity", reason, "Execute Job Transfer") | `RedistributePage`, `/admin/redistribute`, `TransferDialog` | Units grouped by SME, a transfer dialog with the target SME and a reason; the SMEs' delegation requests first (inbox). | **The whole unit moves** with every booklet's state, not only the pending papers (D163, D191); only entitled SMEs are offered (no auto-grant, D160); no capacity figures in the target list (O126). The **delegation inbox** (an SME asks, the admin transfers or declines) is from the boss's answers, not the mock (D163, D194). |
| **Audit & External Reports** (compliance logs to authorities, report generator with target authority and scope, "Preview & Download Executive Summary") | `/admin/reports`: "Reports come later" | The sidebar item and its place. | **Reports later** (D168, D212): aggregated, signed PDFs built on request and handled offline; no authority list and nothing sent from Tarn. The audit log itself exists (every action, P15) but has no admin screen. |
| **Notification toast** | Inline success and error messages per dialog | Feedback after each action. | No `alert()`/`confirm()`; confirmations use `ConfirmDialog` (project rule). |

### New requirements D159–D169 (Stage F)

| ID | Requirement | Status | Evidence |
| --- | --- | --- | --- |
| D159 | Three personas; admin portal first; mock structure, not look | **Met** for the admin; SME and Governor portals are Stages G and H | `core/tests/test_personas.py`, `api/tests/test_api_persona_sweep.py` and its PostgreSQL run; the section table above |
| D160 | Subject entitlements, filtered views, entitled SMEs only | **Met** | `api/tests/test_api_tenancy_sweep.py::test_a_physics_sme_finds_nothing_of_the_other_subjects`, `test_api_units.py`, the journey (`/units/smes`) |
| D161 | One shared admin login, lockout per device/address | **Met** | `api/tests/test_api_auth.py::test_the_shared_admin_login_is_locked_per_address`, `::test_an_ipv6_client_cannot_dodge_the_admin_lockout_inside_its_64` (P30, F19) |
| D162 | Unit = exam + year + subject, one SME; upload by roll number; Students fixes | **Met** | `core/tests/test_units.py`, `api/tests/test_api_units.py`, the journey (misnamed file fixed and uploaded again) |
| D163 | Whole-unit transfer, credit to the owner, emails, Idle, removal rules, delegation inbox | **Met** | `core/tests/test_transfers.py`, `api/tests/test_api_transfers.py`, `core/tests/test_overview.py`, the journey (transfer, emails, credit) |
| D164 | Submit per unit, return, freeze; reasons for unmarked booklets | **Met** | `core/tests/test_unit_flow.py`, `api/tests/test_api_unit_flow.py` (+ PostgreSQL), the journey (submit, return, amend, resubmit, freeze) |
| D165 | Content private to the college | **Met** | P23 tests; sweeps (content as "college") |
| D166 | Permanent delete after the freeze, frozen copy kept | **Met** | `core/tests/test_content_deletion.py`, the journey (paper deleted; frozen record and sheets remain) |
| D167 | Admin sees progress, never marks; no speed or accuracy; health without limits | **Met** | `persona_sweep.MARKS_AND_TEXT`, `api/tests/test_api_overview.py`, the journey's scan of every admin response |
| D168 | Reports | **Later** (Stage I) | Empty state only |
| D169 | AI question and answer generation | **Later** (Stage J) | Not built |

### What the admin portal still lacks

The look (a front-end developer restyles, D159); reports (D168); an audit log screen; storage limits and capacity (Provisioner); CSV export; paging of the directory, students and progress lists (O117, O119, O136); the screens were not checked side by side with the mock in a browser against the running stack.

## 4. SME portal (P38)

The boss's mock `newrequirements/sme_portal.html` and `TKS_SME_Portal_Product_Specification.docx` (both git-ignored) set the SME portal's **structure and navigation, not its look** (D159): the screens keep the app's own theme, not the mock's dark glassmorphism; that standing deviation is not repeated per row. Stage G ran while the boss was away, so its open questions were answered provisionally (D215–D228, user 2026-11-09); they are listed below as **awaiting the boss**.

How it was compared: the mock read module by module (its HTML, its seven modals and its script) and the specification section by section, each against the built screen, its Vitest and Playwright tests (fake API: `sme-flow.spec.ts`, `papers.spec.ts`, `qna.spec.ts`, `mobile.spec.ts`, `journey.spec.ts`) and the API through the SME portal's journey (`api/tests/test_e2e_sme_journey.py`, also on PostgreSQL + MinIO). As in Stage F, the screens were not opened side by side with the mock in a browser against the running stack.

### Module by module

| Mock / spec | Built (screen, route) | Matches | Intended deviations (decision) |
| --- | --- | --- | --- |
| **Frame** (spec 2.2: sidebar with Workspace and Account & Insights, profile card at the foot; header with tab title, global search, bell, profile; mobile top bar and drawer below 768 px) | `SmeLayout` for every SME screen; `/sme/*` | The five items in the mock's groups, order and words; the SME's name and first subject at the foot; header with the tab title, a live search box and bell, the user menu; below 768 px a Menu button opens the sidebar as a drawer (focus moved in and kept, Escape and backdrop close). The SME has no top bar | **Look** (D159). The header keeps the app's status pill and footer; no brand imagery, sample names or "TKS" (D159, `later_stages.md`). The SME's top-bar pages went one by one as their replacements were built; the temporary "Older screens" group is gone (D215). |
| **My Assignments** (spec 3.1: Total Assigned with lifetime, current term, Completed, Active; Historical with completion rate, Verified / Evaluated / Pending bar, average turnaround, link to My Reports; the assignments table with sort and Evaluate / Delegate; guidelines banner) | `/sme`; `GET /me/assignments/summary`, `GET /units` | Both cards, the table (paper and code, subject badge, due date, progress bar, actions), the six sort orders, "Full analytics" to My Reports, the guidelines card with its two links | **Verified / Evaluated / Pending → Frozen / Submitted / Open units**; no accuracy figure (D164, D167, D216). "Current term" = the academic year from 1 July, by due date (D216, provisional). Clicking **Active filters the table** instead of opening the evaluation modal (D229). A **Submit** action and a **State** column were added (D164: submit is per unit). Overdue units marked. The banner is a plain card (no imagery). |
| **Modal 1, student directory** (filter by name or roll number, Active / Completed badges, paged cards; a card opens the questions) | `/sme/units/:unitId` (a page); `GET /units/{id}?q=&status=&offset=&limit=` | Filter by name or roll number, status badges, paging (25), a student opens the question list | **A page, not a modal** (Back and reload keep the place, D230). A table, not cards; six badges (Processing, Needs retake, Failed, Ready, In review, Completed) and a status select (D217, D230). Student names shown, as today (D217, provisional). "View Final" for a completed booklet replaces the old Evaluated tab (D217). Submit and Delegate are also here. |
| **Modal 2, question list** (candidate and roll number, back link, Evaluated with score / Active review with AI marks) | `/sme/units/:unitId/booklets/:bookletId`; `GET /booklets/{id}/review` | Name and roll number, Back to Student Directory (filter kept), each answer with its state and mark (approved or AI suggested, of max), a question opens the evaluation | Extra: question code, flags (low OCR, off target, blank, answered twice, scorers disagree), "Mark manually", Pages and segments (step 2), Delete booklet (open units). |
| **Modal 3, evaluation** (question and transcript left, AI criteria and score right, Prev / Next with "Q4 / Q10", remarks, override, "Confirm & Save") | `/evaluate?booklet=…&step=3&answer=…` inside the frame, with a breadcrumb | Today's step 3: Panels A–C, the answer strip as Prev / Next, override, tags, remarks; Approve is "Confirm & Save" (D217) | **Not rebuilt** (the build plan: the landing page drives to the existing screens). Nothing is final until the SME approves (rule 7); amendments and sheet versions as before. No "Verified" (D164). |
| **Modal 4, delegate** (assignment pre-filled, replacement SME dropdown, required rationale, routes to the admin) | `DelegateDialog` on My Assignments and the student list; `GET /units/{id}/delegates`, `POST /units/{id}/delegation-requests` | Unit pre-filled, a "Suggested replacement" dropdown, required reason, the request goes to the admin's inbox | **The suggestion is optional and the admin decides** (D218, provisional): the admin's transfer dialog is pre-filled with it when that SME can still take the unit. The dropdown lists active SMEs entitled to the unit's subject, by name only (D230). Withdraw added. |
| **Manage Question Papers** (spec 3.2: search by name/batch, filter by date, filter by descriptor tag, Create, Clone, Delete, Preview, PDF download) | `/sme/papers`, `/sme/papers/:id`; `GET/POST /papers`, `POST /blueprints/{id}/clone` | Cards with the three filters and paging, Create Question Paper, Clone, Delete, Preview, Download | Search by **name or descriptor** (the tag the cards show); the date filter is the creation date in UTC (D232). Descriptors are **free text with suggestions** (D219, provisional). **Edit** added (the paper designer with the slot → question picker and the exam code, D232–D234). Cards show the exam code and "In use by a unit". Delete only when no unfrozen unit uses the paper (D166). A paper's structure is **locked once booklets exist** (D222 provisional, D233). |
| **Modal 5, PDF preview** (Section A MCQs, Section B analytical; zoom +/− 10 %, reset, percentage) | `PaperPreview` (pdf.js); `GET /blueprints/{id}/versions/{v}/paper.pdf` | The paper rendered as a PDF, zoom −/+ 10 % (50–180 %), Reset, the percentage, Download | The PDF shows **the paper's own sections**: no MCQ section (D221, provisional). College, title, exam and course codes, subject, duration, total, rules, OR pairs, sub-parts, question text and marks; never keys (D224 provisional, D235; F21). Rendered on request (O154). |
| **Modal 6, create / clone paper** (title, subject, popular descriptor) | `PaperDialog` | Title, subject, descriptor with suggestions; Clone pre-filled "(Copy)" | An optional "Start from schema" on Create (D232). Create saves a starter paper and opens it (O155). |
| **Manage Schema** (spec 3.3: filter by name and class/batch, Add, Clone, Generate Question Paper) | `/sme/schemas`, `/sme/schemas/:id`; `GET /schemas`, `POST /blueprints/{id}/clone`, `POST /blueprints/{id}/paper` | Cards with the two filters, Add New Schema, Clone, Generate Question Paper (opens the new paper) | **No "Verified / Standard" badges** (D219). Batch is free text with suggestions (D219, provisional). Generate fills nothing by AI: the SME links each slot (D220, provisional; AI later, D169). Edit and Delete added; no paging (O150). A schema is a blueprint of kind `schema` (document 1.2, D231). |
| **Modal 7, add / clone schema** (name, target class/batch, rubric weightage description) | `SchemaDialog` | The three fields | A **Subject** (content belongs to a subject, D165); the weightage is a description, not checked (D219, provisional). Add saves a starter schema at once (O146). |
| **Question editor** (not in the mock; spec 3.2's papers need questions; D165: the bank is a search, not a tab) | `/sme/questions`, `/sme/questions/new`, `/sme/questions/:id` | — | The editor as one page with a similar-questions search beside it (keyword search, D238); the used-in warning before saving a question papers link (D223 provisional, D237); reached from the paper slot picker, the papers page and the search. The old Q&A DB tab is gone (D215, D236). |
| **My Profile** (spec 3.4: employee ID, email, specialisation, department) | `/sme/profile` | Name, email, employee ID, department, specialisation = the SME's subjects; password change and recovery codes | **Read-only for the SME; the admin sets** employee ID and department (D225 provisional, D239). No sample IDs or titles. |
| **My Reports** (spec 3.4: average evaluation speed vs target, accuracy audit score, quarterly finalised papers) | `/sme/reports`; `GET /me/reports` | Average turnaround (lifetime and academic year), on-time rate, units submitted and booklets approved per calendar quarter (last four), current load | **No accuracy score** (D167); **no speed target**: turnaround in days instead (D226 provisional, D240). Credit follows the unit's current owner (D163; the journey checks it after a transfer). |
| **Header search and bell** (spec 2.2: "global search with real-time route matching", "notification indicator badge") | `GlobalSearch`, `NotificationBell`; `GET /search`, `/notifications` | A search box with grouped results opening their screens; a bell with an unread badge | The mock has no result or panel design: the app's own (D159). Search covers the SME's units and their students, their subjects' papers, schemas and questions (D228 provisional, D243). Notices: assigned, transferred away, returned, request done or declined, due in 3 days, overdue (D227 provisional, D241, D242); one new email "due in 3 days". |
| **Spec 5, non-functional** (tab switching under 100 ms, drawer below 768 px, focus rings and WCAG AA, filters without reloads) | — | Drawer below 768 px (tested); visible focus rings (the app's components); filters and sorting change the address without a page reload (`?sort=`, `?q=`, `?page=`) | **Not measured:** render times and contrast ratios were not measured in a browser (the look is restyled later, D159). |

### Provisional decisions awaiting the boss (D215–D228)

Each was Claude's suggestion, accepted by the user for now (2026-11-09); the built form is in the decision named. When the boss answers, a change becomes a new decision (from D247) and the affected screens are adjusted. The questions to send are in `docs/notes/later_stages.md`.

| Decision | Provisional answer | Built as | Question for the boss |
| --- | --- | --- | --- |
| D215 | SME portal under `/sme`; old top-bar pages removed as replaced | D229; all replaced by P35 | — (user decision; not a boss question) |
| D216 | Landing figures; academic year from 1 July; turnaround from receiving the unit | D229 | 1, 2 |
| D217 | Student list and question list into today's step 3; names shown; no student feedback | D230 | 3 |
| D218 | The SME may suggest a replacement; the admin decides | D230 | 4 |
| D219 | Schemas and papers as blueprint kinds; free-text descriptor, batch and weightage note | D231, D232 | 5, 9, 10 |
| D220 | Generate a paper from a schema by hand | D231 | — |
| D221 | No MCQs until AI generation | (nothing built) | 7 |
| D222 | A paper's structure locked once booklets exist | D233, F20 | 8 |
| D223 | A question edit reaches every paper, with a warning | D237 | (question 6 of the original list) |
| D224 | Question paper PDF content | D235, F21 | 6 |
| D225 | Employee ID and department, set by the admin | D239 | 11 |
| D226 | My Reports figures, calendar quarters | D240 | 12 |
| D227 | In-app notices, one email 3 days before, no admin bell | D241, D242, D244 | 13 |
| D228 | Global search scope | D243 | 14 |

### New requirements D159–D169 (after Stage G)

| ID | Status now | Evidence |
| --- | --- | --- |
| D159 | **Met** for the admin and the SME; the Governor since Stage H (section 5) | Sections 3 and 4; the persona sweep (123 operations classified) |
| D160 | **Met**: the SME's papers, schemas, questions, search and delegates are filtered on their subjects | `test_api_tenancy_sweep.py::test_a_physics_sme_*`, the SME journey (third SME of another subject sees nothing) |
| D162 | **Met**: the SME builds the paper with its exam code; the admin picks it for a unit | the SME journey |
| D163 | **Met**: credit follows the owner in My Assignments and My Reports | the SME journey (reports after the transfer), `core/tests/test_reports.py` |
| D164 | **Met**: submit from My Assignments and the student list | the SME journey, `sme-flow.spec.ts` |
| D165 | **Met**: the question bank is the editor's search, not a tab | `pages/sme/questions.test.tsx`, `qna.spec.ts` |
| D166 | **Met**: the paper deleted after the freeze, the frozen record kept | the SME journey |
| D167 | **Met**: no accuracy or speed figure on the SME's screens either | `reports.test.tsx`, `myAssignments.test.tsx` |
| D161, D168, D169 | Unchanged (admin login; reports later; AI generation later) | Section 3 |

### What the SME portal still lacks

The boss's answers to D215–D228; the look (a front-end developer restyles, D159); MCQs and AI filling of papers (D169, D221); a notifications page beyond the latest 20 (O162) and grouping of overdue notices (O161); paging of schema cards (O150); a used-in warning for keys, glossaries and files (O156); a college time zone for quarters and due dates (O160); the screens checked side by side with the mock in a browser against the running stack.

## 5. Governor portal (P44)

There is **no mock** for the Governor: the portal follows the business architecture
(`newrequirements/The Business Architecture.docx`, git-ignored: "views the overall programme and
details in analytics; takes audits and reports; delegates report filing to the admin;
statistics and trend analysis"), the boss's answers (D159–D169) and the user's answers to the ten
Stage H questions (D259, D260). It is laid out like the admin and SME portals (D247); the look is
the app's own (D159), restyled later.

How it was compared: each line of the business architecture and each decision D247–D271 against
the built screen, its Vitest tests (`frontend/src/pages/governor/*.test.tsx`,
`components/governor/frame.test.tsx`, `components/app/portalBells.test.tsx`,
`pages/admin/reports.test.tsx`), Playwright (`submit.spec.ts`: the SME submits, the Governor
reviews and sends back, the SME resubmits, the Governor freezes) and the API through the Governor
portal's journey (`api/tests/test_e2e_governor_journey.py`, also on PostgreSQL + MinIO:
`test_governor_portal_journey_on_postgres`). As in Stages F and G, the screens were not opened in
a browser against the running stack.

### Business architecture, line by line

| Business architecture / boss | Built (screen, route) | Matches | Intended deviations (decision) |
| --- | --- | --- | --- |
| **Frame** (no mock; like the other portals) | `GovernorLayout` on the shared `PortalLayout`; `/governor/*` | Sidebar Oversight (Dashboard, Sign-off, Analytics, SME Workload, Audit Log, Report Requests) and Account (My Profile); header with the tab title, the bell and the user menu; drawer below 768 px; unknown `/governor/…` goes to `/governor` | No search box (the Governor reads no content). My Profile is name, email, password change, recovery codes: the account is Tarn's (D180, D262) |
| **"Views the overall programme"** | Dashboard `/governor`; `GET /governor/summary` | Units waiting for sign-off, frozen this academic year, booklets marked and unmarked, college mean and pass rate, overdue units, open report requests; "Needs your attention" (submitted oldest first, overdue) | Mark figures come **only from frozen records** (D249, D261): a submitted unit appears in its own review, never in a college figure. Overdue rows have no link (the Governor reads no open unit) |
| **"Details in analytics", "statistics and trend analysis"** | Analytics `/governor/analytics`; `/analytics/options`, `groups`, `trend`, `papers/{id}/questions`, `agreement` | Per subject, paper and year: booklets, marked, unmarked, mean, median, lowest, highest, passed, pass rate, 10-point distribution; trend of one subject or exam code across years; question analysis per frozen paper version; AI–SME agreement per subject; filters year, subject, exam code | Agreement is **never per SME** (no performance score; accuracy dropped, D167). Groups under 5 marked booklets are shown and marked "small group" (D265; O171 before Stage I). Years are the unit's free text (O168). The median is exact, not `percentile_cont` (D266) |
| **Pass mark** (user answer 6) | Analytics; `GET`/`PUT /college/pass-percent` | One college pass percentage, 40 by default, a whole number 1–100, set by the Governor, audited; applied when figures are read | No grade bands, no pass mark per paper (later). The journey sets 50 after the freeze: only the pass rates move (D250, D267) |
| **Publish / freeze and sign-off** (D164; user answers 2–4, 10) | Sign-off `/governor/units`, review `/governor/units/:id`; `GET /units/{id}/marks`, `GET /units/{id}/booklets/{bid}/sheets/{v}/pdf`, `POST /units/{id}/freeze`, `POST /units/{id}/return` | The review before the freeze (summary, rows by roll number, per-question AI / SME / max, sheet PDFs, filters, 25 a page); "Freeze and sign off" a whole unit with the summary in the dialog; "Send back to SME" with a note | **Publishing is the freeze** (D253): no separate step, nothing sent out. The review shows names and marks but never page images, OCR or answer text, remarks, tags or amendment notes (D251, D263; O165). The preview is the freeze's own builder and writes nothing (D263; the journey checks it) |
| **"Takes audits"** | Audit Log `/governor/audit`; `GET /audit-events`, `/audit-events/options` | Time, action in plain words, actor (name and role, the system or a Tarn operator), unit code, content code; filters group, actor, unit code, dates; Load more | **Never before/after**, booklets, students, roll numbers, marks or notes (D254, D269). No export, no retention limit. Reading the log is not audited |
| **"Delegates report filing to the admin"** (D168) | Report Requests `/governor/reports`; the admin's `/admin/reports`; `/report-requests…` | The Governor asks (title, purpose NAAC/NIRF/university/other, scope, period, needed by, note) and may withdraw; the admin marks it initiated (passed to a name and role) or declines; the Governor reads "Initiated, passed to X (role) on date" | The person is a name, not a system user (D255; Stage I question 5). No report is produced: generation and filing are **Stage I** (D168). Not paged, no reminder (O170) |
| **SME oversight** (user answer 9) | SME Workload `/governor/workload`; `GET /governor/workload` | Per SME: status, units by state, overdue, booklets pending, on-time rate, average turnaround, heavy load; pooled totals | Counts and days only: no marks per SME (D258, D268) |
| **Notices** (user answer 8) | The bell in `GovernorLayout` and the admin's top bar; emails | `unit_submitted` (Governor, admin), `unit_frozen` (admin, the SME), `report_requested` (admin), `report_initiated` / `report_declined` (Governor), each also emailed after the commit to active recipients (D260, D271); closes O130 | Codes and titles only, never students, marks, notes or the passed-to name. No overdue notice for the Governor or the admin (their dashboards list them) |

### Decisions D247–D271

| Decision | Status | Evidence |
| --- | --- | --- |
| D247 frame | **Met** | `frame.test.tsx`; the journey reads every section's API |
| D248 capabilities | **Met** | `test_the_admin_never_sees_marks`, `test_the_stage_h_operations_are_swept`, the persona sweep on both stacks; mutation: the admin given `view_marks` |
| D249, D261, D265, D266 analytics | **Met** | `core/tests/test_analytics.py`, `test_pg_analytics.py`; the journey's hand-counted figures for two subjects and two years, unmarked kept apart |
| D250, D267 pass percentage | **Met** | the journey (40 → 50, only pass rates move), `test_pg_stage_h.py` |
| D251, D263 review | **Met** | `test_unit_marks.py`, the journey (preview writes nothing; frozen rows equal the preview's) |
| D252, D264 send back | **Met** | the journey (`returned_by: governor`, the email names the Governor, freeze 409 until resubmitted), `submit.spec.ts` |
| D253 publishing is the freeze | **Met** | Screens say "Frozen and signed off" |
| D254, D269 audit browser | **Met** | `test_api_audit.py::test_no_detail_ever_leaves`, the journey (the unit's steps in order, no detail) |
| D255, D270 report requests | **Met** (filing is Stage I) | `test_report_requests.py`, `test_pg_report_requests.py`, the journey |
| D256, D260, D271 notices and emails | **Met** | `test_api_report_requests.py`, the journey (notices and emails for submit, return, freeze and the request, scanned for student data and marks) |
| D257 one Governor, freeze per unit, no revaluation | **Met** | `test_one_admin_and_one_governor_per_college`; nothing changes a frozen unit |
| D258, D268 workload | **Met** | `test_api_analytics.py`, the journey (no mark or percent key) |
| D259 the user's answers | Recorded | `docs/notes/decisions.md` |

### New requirements D159–D169 (after Stage H)

| ID | Status now | Evidence |
| --- | --- | --- |
| D159 | **Met** for all three personas | sections 3–5; the persona sweep (142 operations classified, 127 called as each persona) |
| D164 | **Met**: submit (SME), return (admin or Governor), freeze and sign-off (Governor), nothing changes after | the three journeys |
| D166 | **Met**: a paper deleted after the freeze; the analytics and the question analysis of that paper answer exactly as before | the Governor journey |
| D167 | **Met**: marks are the Governor's alone; the admin reads counts only, SMEs only their own work | the journeys' scans, the sweeps |
| D168 | **Partly**: the request and "initiated, passed to X" are built; the report itself (aggregates, signed PDF) is Stage I | this section |
| D160–D163, D165 | Unchanged since sections 3–4 | — |
| D169 | Later (AI generation) | — |

### Left for later

- **Revaluation** after the freeze (D257, D259): a correction record and a new sheet version on a
  frozen unit, once the boss describes the process.
- **Grade bands** and a **pass mark per paper** (D250): only the college pass percentage now.
- **Stage I reports** (D168): the `filed` state, the signed PDF from the analytics aggregates
  (never individual marks; small groups suppressed, O171), the open Stage I questions in
  `docs/notes/later_stages.md`.
- **Several Governor logins** and **per-exam freeze** (D257): one Governor per college, freeze
  per unit.
- Paging and reminders for report requests (O170), free-text years (O168), the preview's cost
  (O166, O167), the look (D159) and the screens checked in a browser against the running stack.
