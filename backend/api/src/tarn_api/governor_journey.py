"""Tests only. The Governor portal's whole story over HTTP (P44 item 2), written once and run
twice: on the in-memory adapters (default suite) and on PostgreSQL + MinIO with the worker's
runner (integration), like ``tarn_api.admin_journey`` and ``tarn_api.sme_journey``, whose
plumbing it reuses.

A brand-new college with two subjects and an SME for each. Each SME writes a paper; the admin
creates a unit per subject, for two student years (Compiler Theory 2025, Databases 2026), and
uploads the booklets. The SMEs mark them with set marks (so every figure can be counted by hand;
one Databases student is absent) and submit; the Governor and the admin are told in the app and
by email. The Governor reviews the Compiler Theory unit (a preview that writes nothing), sends
it back, the SME resubmits, and the Governor freezes both. The dashboard, the analytics and the
trends show them; a new pass percentage changes the pass rates and nothing else. The audit log
lists the steps without student data. The Governor asks for a report, the admin marks it
initiated, the Governor sees "passed to X". The Databases paper is deleted and the analytics
stay. A second college's Governor sees none of it.

Along the way (P44 item 3): marks never reach the admin or an SME (routes, sheet PDFs, notices,
emails, audit rows); the audit browser carries no before/after; report-request text is neither
audited nor emailed; the preview writes nothing."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from functools import partial
from typing import Any

from tarn_api.admin_journey import BASE, JOURNEY_PAGE
from tarn_api.sme_journey import SmeJourney, _strings
from tarn_core.seed import DEV_PASSWORD
from tarn_core.testing import fake_pdf

INSTITUTION = "P44_JOURNEY"
DOMAIN = "p44-journey.example.test"
ADMIN = f"admin@{DOMAIN}"
GOVERNOR = f"governor@{DOMAIN}"
SME_CT = f"ct.sme@{DOMAIN}"
SME_DB = f"db.sme@{DOMAIN}"
OTHER_INSTITUTION = "P44_OTHER"
OTHER_DOMAIN = "p44-other.example.test"

STUDENTS = (
    ("Synthetic Pupil One", "1JY25GV001"),
    ("Synthetic Pupil Two", "1JY25GV002"),
    ("Synthetic Pupil Three", "1JY25GV003"),
    ("Synthetic Pupil Four", "1JY25GV004"),
    ("Synthetic Pupil Five", "1JY25GV005"),
    ("Synthetic Pupil Six", "1JY25GV006"),
)
# The SME's marks per booklet, question 1 and question 2 (5 each, so 10 a booklet), in the
# order of the roll numbers; None: absent, left unmarked with a reason.
CT_MARKS: tuple[tuple[int, int], ...] = ((5, 4), (3, 3), (2, 2), (1, 1))  # 90, 60, 40, 20 %
DB_MARKS: tuple[tuple[int, int] | None, ...] = ((4, 4), (2, 1), None)  # 80, 30 %, absent
CT_STUDENTS, DB_STUDENTS = STUDENTS[:4], STUDENTS[3:]

RETURN_NOTE = "Governor check: recount question 2"
REPORT = {
    "title": "NAAC criterion two figures",
    "purpose": "naac",
    "scope": "Scope marker: Compiler Theory and Databases, every exam",
    "period_from": "2025-07-01",
    "period_to": "2026-06-30",
    "needed_by": "2030-01-31",
    "note": "Note marker: the visiting team asks in March",
}
PASSED_TO = ("Passed-to Marker Person", "NAAC coordinator")


def _bands(*percents: int) -> list[int]:
    bands = [0] * 10
    for p in percents:
        bands[min(p // 10, 9)] += 1
    return bands


def _keys(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for key, inner in value.items():
            yield str(key)
            yield from _keys(inner)
    elif isinstance(value, list):
        for item in value:
            yield from _keys(item)


@dataclass
class GovernorJourney(SmeJourney):
    institution: str = INSTITUTION
    ai_marks: dict[str, list[tuple[float | None, int]]] = field(default_factory=dict)
    """Per unit code: each approved answer's AI mark and the SME's mark."""
    governor_bodies: list[str] = field(default_factory=list)

    # --- plumbing ---------------------------------------------------------------------------

    def gov(self, path: str, status: int = 200, method: str = "GET", **kw: Any) -> Any:
        """A call by the Governor."""
        response = self.client.request(
            method, f"{BASE}{path}", headers=self.headers[GOVERNOR], **kw
        )
        assert response.status_code == status, (method, path, response.text)
        self.governor_bodies.append(response.text)
        if response.headers.get("content-type", "").startswith("application/json"):
            return response.json() if response.content else None
        return response.content

    def refused(self, who: dict[str, str], method: str, path: str, **kw: Any) -> None:
        response = self.client.request(method, f"{BASE}{path}", headers=who, **kw)
        assert response.status_code == 403, (method, path, response.text)

    def mark(self, email: str, booklet: str, marks: tuple[int, int], code: str) -> None:
        """Open the booklet, approve both answers with the SME's own marks, approve the
        booklet (sheet v1)."""
        c, headers = self.client, self.headers[email]
        review = self.ok(c.post(f"{BASE}/booklets/{booklet}/lock", headers=headers))
        by_slot = {a["slot_label"]: a for a in review["answers"]}
        for slot, given in zip(("1", "2"), marks, strict=True):
            answer = by_slot[slot]
            assert answer["attempted"] and answer["suggestion"] is not None, answer
            ai = answer["suggestion"]["mark"]
            self.ai_marks.setdefault(code, []).append((ai, given))
            self.ok(
                c.post(
                    f"{BASE}/booklets/{booklet}/answers/{answer['id']}/approve",
                    json={"expected_version": answer["version"], "teacher_mark": given},
                    headers=headers,
                )
            )
        review = self.ok(c.get(f"{BASE}/booklets/{booklet}/review", headers=headers))
        assert review["can_approve"], review["waiting"]
        self.ok(
            c.post(
                f"{BASE}/booklets/{booklet}/approve",
                json={"expected_version": review["version"]},
                headers=headers,
            )
        )
        self.ok(c.delete(f"{BASE}/booklets/{booklet}/lock", headers=headers), 204)

    def compared(self, *codes: str) -> tuple[int, int]:
        """Answers with an AI mark, and those the SME changed."""
        pairs = [p for code in codes for p in self.ai_marks[code] if p[0] is not None]
        return len(pairs), sum(1 for ai, sme in pairs if Decimal(str(ai)) != sme)

    def walk_audit(self, **params: Any) -> list[dict[str, Any]]:
        """Every page of the audit log for these filters, newest first."""
        events: list[dict[str, Any]] = []
        before: str | None = None
        while True:
            page = self.gov("/audit-events", params=params | ({"before": before} if before else {}))
            events += page["events"]
            before = page["next"]
            if before is None:
                return events

    # --- the journey ------------------------------------------------------------------------

    def run(self) -> dict[str, Any]:
        c = self.client

        # 1. A new college, its Governor, two subjects, an SME for each, six students.
        college, admin, governor = self.open_college(
            INSTITUTION, "P44 Journey College", ADMIN, GOVERNOR
        )
        self.headers[GOVERNOR] = governor
        subjects = {
            code: self.ok(
                c.post(f"{BASE}/subjects", json={"code": code, "name": name}, headers=admin), 201
            )
            for code, name in (("CT", "Compiler Theory"), ("DB", "Databases"))
        }
        ids: dict[str, str] = {}
        for name, email, code in (("CT SME", SME_CT, "CT"), ("DB SME", SME_DB, "DB")):
            created = self.ok(
                c.post(
                    f"{BASE}/accounts",
                    json={
                        "display_name": name,
                        "email": email,
                        "subject_ids": [subjects[code]["id"]],
                    },
                    headers=admin,
                ),
                201,
            )
            ids[email] = created["user"]["id"]
            self.accept(email)
            self.headers[email] = self.login(email)
        for name, usn in STUDENTS:
            self.ok(
                c.post(
                    f"{BASE}/students",
                    json={"name": name, "usn": usn, "class_section": "GV-A"},
                    headers=admin,
                ),
                201,
            )

        # 2. Each SME writes two questions and a paper; the admin creates a unit per subject,
        #    for two student years, and uploads the booklets.
        papers: dict[str, dict[str, Any]] = {}
        for code, email, exam_code, texts in (
            (
                "CT",
                SME_CT,
                "CT-2025-END",
                ("Explain the phases of a compiler.", "What does a symbol table hold?"),
            ),
            (
                "DB",
                SME_DB,
                "DB-2026-END",
                ("Explain database normal forms.", "What does a transaction log hold?"),
            ),
        ):
            questions = [
                self.sme(
                    email,
                    "POST",
                    "/questions",
                    201,
                    json={
                        "subject_id": subjects[code]["id"],
                        "code": f"{code}-Q{n}",
                        "text": text,
                        "max_marks": 5,
                        "difficulty": "medium",
                        "reference_answer": f"Reference for {text}",
                        "criteria": [
                            {
                                "type": "semantic",
                                "label": "Explains",
                                "weight": 5,
                                "params": {"reference_statement": text},
                            }
                        ],
                    },
                )
                for n, text in enumerate(texts, start=1)
            ]
            papers[code] = self.sme(
                email,
                "POST",
                "/blueprints",
                201,
                json={
                    "schema_version": "1.1",
                    "title": f"{subjects[code]['name']} end-term",
                    "course_code": code,
                    "exam_code": exam_code,
                    "subject_id": subjects[code]["id"],
                    "duration_minutes": 90,
                    "total_marks": 10,
                    "negative_marking": 0,
                    "mark_step": 0.5,
                    "sections": [
                        {
                            "label": "A",
                            "title": "Answer both",
                            "method": "keyword_formula",
                            "choice": {"rule": "all"},
                            "items": [
                                {
                                    "type": "question",
                                    "label": str(n),
                                    "marks": 5,
                                    "question_id": q["id"],
                                }
                                for n, q in enumerate(questions, start=1)
                            ],
                        }
                    ],
                },
            )
        units: dict[str, dict[str, Any]] = {}
        booklets: dict[str, list[str]] = {}
        for code, email, year, students in (
            ("CT", SME_CT, "2025", CT_STUDENTS),
            ("DB", SME_DB, "2026", DB_STUDENTS),
        ):
            units[code] = self.audited(
                college,
                "unit.created",
                lambda code=code, email=email, year=year: self.ok(  # type: ignore[misc]
                    c.post(
                        f"{BASE}/units",
                        json={
                            "paper_id": papers[code]["id"],
                            "year": year,
                            "owner_id": ids[email],
                            "due_date": "2030-06-30",
                        },
                        headers=admin,
                    ),
                    201,
                ),
            )
            uploaded = self.ok(
                c.post(
                    f"{BASE}/units/{units[code]['id']}/booklets",
                    headers=admin,
                    files=[
                        (
                            "files",
                            (f"{usn}.pdf", fake_pdf(1, f"p44-{code}-{usn}"), "application/pdf"),
                        )
                        for _, usn in students
                    ],
                )
            )
            booklets[code] = [f["booklet_id"] for f in uploaded["files"]]
            assert all(booklets[code]), uploaded
            self.process()  # at most 5 queued per uploader
        ct, db = units["CT"]["id"], units["DB"]["id"]
        ct_code, db_code = units["CT"]["code"], units["DB"]["code"]

        # 3. The SMEs mark with set marks and submit (one Databases student absent). The
        #    Governor and the admin are told in the app and by email.
        for booklet, marks in zip(booklets["CT"], CT_MARKS, strict=True):
            self.mark(SME_CT, booklet, marks, ct_code)
        for booklet, db_marks in zip(booklets["DB"], DB_MARKS, strict=True):
            if db_marks is not None:
                self.mark(SME_DB, booklet, db_marks, db_code)
        absent = booklets["DB"][-1]
        sent = len(self.mail.sent)
        for email, uid, body in (
            (SME_CT, ct, {}),
            (SME_DB, db, {"unmarked": [{"booklet_id": absent, "reason": "absent"}]}),
        ):
            self.audited(
                college,
                "unit.submitted",
                partial(self.sme, email, "POST", f"/units/{uid}/submit", json=body),
            )
        told = [(m.to, m.subject) for m in self.mail.sent[sent:]]
        for code in (ct_code, db_code):
            assert {to for to, subject in told if code in subject} == {ADMIN, GOVERNOR}, told
        for inbox in (self.inbox(GOVERNOR), self.admin_get(admin, "/notifications")["items"]):
            self.notices += inbox
            assert sorted((n["kind"], n["unit_code"]) for n in inbox) == sorted(
                [("unit_submitted", ct_code), ("unit_submitted", db_code)]
            ), inbox

        # 4. The dashboard: two units wait, no mark figure yet (only frozen records count).
        summary = self.gov("/governor/summary")
        assert (summary["units_waiting"], summary["frozen_this_year"]) == (2, 0)
        assert (summary["booklets_marked"], summary["mean_percent"], summary["pass_rate"]) == (
            0,
            None,
            None,
        )
        assert [a["unit_id"] for a in summary["attention"] if a["kind"] == "submitted"] == [ct, db]

        #    The review of the Compiler Theory unit: a preview that writes nothing.
        events = list(self.events(college))
        review = self.gov(f"/units/{ct}/marks")
        assert review["preview"] is True and review["unit"]["state"] == "submitted"
        changed = self.compared(ct_code)
        assert review["summary"] == {
            "booklets": 4,
            "marked": 4,
            "unmarked": {"absent": 0, "unreadable": 0, "other": 0},
            "mean_percent": 52.5,
            "pass_rate": 75.0,
            "pass_percent": 40,
            "distribution": _bands(90, 60, 40, 20),
            "answers_compared": changed[0],
            "answers_changed": changed[1],
            "changed_share": (
                None if not changed[0] else round(100 * changed[1] / changed[0] + 1e-9, 1)
            ),
        }, review["summary"]
        rows = review["rows"]
        assert [(r["roll_number"], r["name"], r["percent"]) for r in rows] == [
            (usn, name, float(sum(m) * 10))
            for (name, usn), m in zip(CT_STUDENTS, CT_MARKS, strict=True)
        ]
        assert [[a["sme_mark"] for a in r["answers"]] for r in rows] == [
            [float(x) for x in m] for m in CT_MARKS
        ]
        found = self.gov(f"/units/{ct}/marks", params={"q": CT_STUDENTS[1][1][:8]})
        assert found["matching"] == 4 and found["summary"] == review["summary"]
        named = self.gov(f"/units/{ct}/marks", params={"q": "pupil two"})
        assert [r["roll_number"] for r in named["rows"]] == [CT_STUDENTS[1][1]]
        assert self.gov(f"/units/{ct}/marks")["unit"]["version"] == review["unit"]["version"]
        self.gov(f"/units/{ct}/frozen-record", 404)
        assert list(self.events(college)) == events, "the preview wrote to the audit log"
        sheet_url = rows[0]["sheets"][0]["pdf_url"]
        assert sheet_url, rows[0]
        pdf = c.get(sheet_url, headers=governor)
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
        assert pdf.headers["cache-control"] == "private, no-store"
        # Marks are the Governor's alone (D167): the admin and the SMEs are refused.
        for who in (admin, self.headers[SME_CT], self.headers[SME_DB]):
            self.refused(who, "GET", f"/units/{ct}/marks")
            assert c.get(sheet_url, headers=who).status_code == 403
            self.refused(who, "GET", "/governor/summary")
            self.refused(who, "GET", "/analytics/groups", params={"by": "subject"})
            self.refused(who, "GET", "/audit-events")
            self.refused(who, "PUT", "/college/pass-percent", json={"pass_percent": 50})

        # 5. The Governor sends it back; the SME is told who did; the freeze waits for the
        #    resubmission; then the Governor freezes both.
        sent = len(self.mail.sent)
        self.audited(
            college,
            "unit.returned",
            partial(
                self.gov,
                f"/units/{ct}/return",
                method="POST",
                json={"note": RETURN_NOTE, "expected_version": review["unit"]["version"]},
            ),
        )
        mail = [m for m in self.mail.sent[sent:] if m.to == SME_CT]
        assert len(mail) == 1 and "The Governor" in mail[0].text, mail
        returned = self.inbox(SME_CT)[0]
        assert (returned["kind"], returned["returned_by"]) == ("returned", "governor"), returned
        self.gov(f"/units/{ct}/freeze", 409, method="POST", json={})
        self.gov(f"/units/{ct}/marks", 404)  # open again: the Governor reads nothing of it
        self.audited(
            college,
            "unit.submitted",
            partial(self.sme, SME_CT, "POST", f"/units/{ct}/submit", json={}),
        )
        sent = len(self.mail.sent)
        for uid in (ct, db):
            version = self.gov(f"/units/{uid}/marks")["unit"]["version"]
            frozen = self.audited(
                college,
                "unit.frozen",
                partial(
                    self.gov,
                    f"/units/{uid}/freeze",
                    method="POST",
                    json={"expected_version": version},
                ),
            )
            assert frozen["state"] == "frozen"
        told = sorted((m.to, m.subject.split()[2]) for m in self.mail.sent[sent:])
        assert told == sorted(
            [(ADMIN, ct_code), (SME_CT, ct_code), (ADMIN, db_code), (SME_DB, db_code)]
        ), told
        assert self.inbox(SME_CT)[0]["kind"] == "unit_frozen"
        assert self.inbox(SME_DB)[0]["kind"] == "unit_frozen"
        admin_kinds = [n["kind"] for n in self.admin_get(admin, "/notifications")["items"]]
        assert admin_kinds.count("unit_frozen") == 2, admin_kinds
        frozen_ct = self.gov(f"/units/{ct}/marks")
        assert frozen_ct["preview"] is False
        assert frozen_ct["summary"] == review["summary"]

        def no_sheets(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
            return [{k: v for k, v in r.items() if k != "sheets"} for r in rows]

        # What was reviewed is what was frozen (the sheet links name the frozen record's).
        assert no_sheets(frozen_ct["rows"]) == no_sheets(rows)
        db_review = self.gov(f"/units/{db}/marks")
        assert db_review["summary"]["unmarked"] == {"absent": 1, "unreadable": 0, "other": 0}
        assert (db_review["summary"]["mean_percent"], db_review["summary"]["pass_rate"]) == (
            55.0,
            50.0,
        )
        record = self.gov(f"/units/{ct}/frozen-record")

        # 6. The dashboard, the analytics and the trends show both units.
        summary = self.gov("/governor/summary")
        assert (summary["units_waiting"], summary["frozen_this_year"]) == (0, 2)
        assert (summary["booklets_marked"], summary["booklets_unmarked"]) == (6, 1)
        assert (summary["mean_percent"], summary["pass_rate"]) == (53.3, 66.7)
        options = self.gov("/analytics/options")
        assert options["years"] == ["2025", "2026"]
        assert [s["code"] for s in options["subjects"]] == ["CT", "DB"]
        assert options["exam_codes"] == ["CT-2025-END", "DB-2026-END"]
        expected = {
            "CT": (4, 4, 0, 52.5, 50.0, 20.0, 90.0, 3, 75.0, _bands(90, 60, 40, 20)),
            "DB": (3, 2, 1, 55.0, 55.0, 30.0, 80.0, 1, 50.0, _bands(80, 30)),
        }

        def figures(group: dict[str, Any]) -> tuple[Any, ...]:
            return tuple(
                group[k]
                for k in (
                    "booklets",
                    "marked",
                    "unmarked",
                    "mean_percent",
                    "median_percent",
                    "lowest_percent",
                    "highest_percent",
                    "passed",
                    "pass_rate",
                    "distribution",
                )
            )

        by: dict[str, list[dict[str, Any]]] = {}
        for grouping in ("subject", "paper", "year"):
            found = self.gov("/analytics/groups", params={"by": grouping})
            by[grouping] = found["groups"]
            assert [figures(g) for g in found["groups"]] == [expected["CT"], expected["DB"]], (
                grouping,
                found,
            )
            assert all(g["small_group"] for g in found["groups"])
        assert [g["label"] for g in by["year"]] == ["2025", "2026"]
        assert [g["code"] for g in by["paper"]] == ["CT-2025-END", "DB-2026-END"]
        assert [g["key"] for g in by["paper"]] == [papers["CT"]["id"], papers["DB"]["id"]]
        trend = self.gov("/analytics/trend", params={"subject_id": subjects["CT"]["id"]})
        assert [(g["label"], figures(g)) for g in trend["groups"]] == [("2025", expected["CT"])]
        trend = self.gov("/analytics/trend", params={"exam_code": "db-2026-end"})
        assert [(g["label"], figures(g)) for g in trend["groups"]] == [("2026", expected["DB"])]
        only = self.gov("/analytics/groups", params={"by": "subject", "year": "2026"})
        assert [g["code"] for g in only["groups"]] == ["DB"]
        analysed = {
            code: self.gov(f"/analytics/papers/{papers[code]['id']}/questions")
            for code in ("CT", "DB")
        }
        ct_slots = analysed["CT"]["slots"]
        assert [(s["label"], s["answers"], s["mean_percent"]) for s in ct_slots] == [
            ("1", 4, 55.0),  # 5, 3, 2, 1 of 5
            ("2", 4, 50.0),  # 4, 3, 2, 1 of 5
        ]
        agreement = self.gov("/analytics/agreement")["subjects"]
        assert [(a["subject_code"], a["compared"]) for a in agreement] == [
            ("CT", self.compared(ct_code)[0]),
            ("DB", self.compared(db_code)[0]),
        ]
        workload = {r["user_id"]: r for r in self.gov("/governor/workload")["smes"]}
        for email in (SME_CT, SME_DB):
            row = workload[ids[email]]
            assert (row["frozen_units"], row["open_units"], row["handed_in"]) == (1, 0, 1), row
        assert not [k for k in _keys(workload) if "mark" in k or "percent" in k], workload

        #    The pass percentage changes the pass rates only: no mean, distribution, mark,
        #    sheet or frozen record moves.
        assert self.gov("/college/pass-percent") == {"pass_percent": 40, "default": 40}
        self.audited(
            college,
            "college.pass_percent_set",
            partial(self.gov, "/college/pass-percent", method="PUT", json={"pass_percent": 50}),
        )
        for grouping in ("subject", "paper", "year"):
            found = self.gov("/analytics/groups", params={"by": grouping})
            assert found["pass_percent"] == 50
            for old, new in zip(by[grouping], found["groups"], strict=True):
                moved = {k for k in old if old[k] != new[k]}
                assert moved <= {"passed", "pass_rate"}, (grouping, moved)
            assert [(g["passed"], g["pass_rate"]) for g in found["groups"]] == [
                (2, 50.0),  # 90 and 60; 40 fails now
                (1, 50.0),
            ]
        again = self.gov("/governor/summary")
        assert (again["mean_percent"], again["pass_rate"]) == (53.3, 50.0)
        after = self.gov(f"/units/{ct}/marks")
        assert after["rows"] == frozen_ct["rows"]
        assert {k for k in after["summary"] if after["summary"][k] != frozen_ct["summary"][k]} == {
            "pass_rate",
            "pass_percent",
        }
        assert self.gov(f"/units/{ct}/frozen-record") == record

        # 7. The audit log lists the steps, without student data.
        steps = [
            e["action"]
            for e in reversed(self.walk_audit(unit_code=ct_code.lower()))
            if e["action"].startswith("unit.")
        ]
        assert steps == [
            "unit.created",
            "unit.uploaded",
            "unit.submitted",
            "unit.returned",
            "unit.submitted",
            "unit.frozen",
        ], steps
        everything = self.walk_audit()
        assert {"college.pass_percent_set", "unit.frozen", "tenant.approved"} <= {
            e["action"] for e in everything
        }
        returned_row = next(e for e in everything if e["action"] == "unit.returned")
        assert (returned_row["actor_kind"], returned_row["actor_role"]) == ("user", "governor")
        for event in everything:
            assert not {"before", "after", "booklet_id", "student", "note"} & set(event), event

        # 8. A report request: the admin marks it initiated; the Governor sees to whom.
        sent = len(self.mail.sent)
        made = self.audited(
            college,
            "report.requested",
            partial(self.gov, "/report-requests", 201, method="POST", json=REPORT),
        )
        assert self.gov("/governor/summary")["open_report_requests"] == 1
        to_admin = [m for m in self.mail.sent[sent:] if m.to == ADMIN]
        assert len(to_admin) == 1
        assert REPORT["title"] in to_admin[0].subject + to_admin[0].text
        inbox = self.admin_get(admin, "/report-requests")
        waiting = next(r for r in inbox if r["id"] == made["id"])
        assert waiting["state"] == "requested" and waiting["scope"] == REPORT["scope"]
        assert self.admin_get(admin, "/notifications")["items"][0]["kind"] == "report_requested"
        sent = len(self.mail.sent)
        self.audited(
            college,
            "report.initiated",
            lambda: self.ok(
                c.post(
                    f"{BASE}/report-requests/{made['id']}/initiate",
                    json={
                        "expected_version": waiting["version"],
                        "passed_to_name": PASSED_TO[0],
                        "passed_to_role": PASSED_TO[1],
                    },
                    headers=admin,
                )
            ),
        )
        assert [m.to for m in self.mail.sent[sent:]] == [GOVERNOR]
        seen = self.gov(f"/report-requests/{made['id']}")
        assert (seen["state"], seen["passed_to_name"], seen["passed_to_role"]) == (
            "initiated",
            *PASSED_TO,
        )
        assert seen["closed_by"]["name"] == "Shared Admin"
        assert self.inbox(GOVERNOR)[0]["kind"] == "report_initiated"
        assert self.gov("/governor/summary")["open_report_requests"] == 0
        reports = [e["action"] for e in self.walk_audit(group="reports")]
        assert reports == ["report.initiated", "report.requested"], reports

        # 9. The Databases paper is deleted (its unit is frozen, D166); the analytics stay.
        kept = {
            "groups": {g: self.gov("/analytics/groups", params={"by": g}) for g in by},
            "questions": self.gov(f"/analytics/papers/{papers['DB']['id']}/questions"),
            "summary": self.gov("/governor/summary"),
            "options": self.gov("/analytics/options"),
        }
        self.audited(
            college,
            "content.deleted",
            partial(self.sme, SME_DB, "DELETE", f"/blueprints/{papers['DB']['id']}", 204),
        )
        self.sme(SME_DB, "GET", f"/blueprints/{papers['DB']['id']}", 404)
        assert {
            "groups": {g: self.gov("/analytics/groups", params={"by": g}) for g in by},
            "questions": self.gov(f"/analytics/papers/{papers['DB']['id']}/questions"),
            "summary": self.gov("/governor/summary"),
            "options": self.gov("/analytics/options"),
        } == kept
        assert analysed["DB"] == kept["questions"]

        # 10. Another college's Governor sees none of it.
        self.institution = OTHER_INSTITUTION
        _, _, other = self.open_college(
            OTHER_INSTITUTION,
            "P44 Other College",
            f"admin@{OTHER_DOMAIN}",
            f"governor@{OTHER_DOMAIN}",
        )
        self.institution = INSTITUTION
        mine = [
            ct,
            db,
            ct_code,
            db_code,
            made["id"],
            REPORT["title"],
            *(s["id"] for s in subjects.values()),
            *(p["id"] for p in papers.values()),
            *ids.values(),
            "CT-2025-END",
            "DB-2026-END",
        ]
        for path, params in (
            ("/governor/summary", {}),
            ("/governor/workload", {}),
            ("/analytics/options", {}),
            ("/analytics/groups", {"by": "subject"}),
            ("/analytics/agreement", {}),
            ("/audit-events", {}),
            ("/audit-events/options", {}),
            ("/report-requests", {}),
            ("/notifications", {}),
        ):
            body = self.ok(c.get(f"{BASE}{path}", params=params, headers=other))
            text = str(body)
            assert not [x for x in mine if x in text], (path, text[:300])
        for path in (
            f"/units/{ct}/marks",
            f"/units/{ct}/frozen-record",
            f"/report-requests/{made['id']}",
            f"/analytics/papers/{papers['CT']['id']}/questions",
        ):
            assert c.get(f"{BASE}{path}", headers=other).status_code == 404, path
        assert c.get(sheet_url, headers=other).status_code == 404

        # 11. What the admin can still read holds no mark; the scans.
        for uid in (ct, db):
            self.admin_get(admin, f"/units/{uid}")
        self.admin_get(admin, "/units")
        self.admin_get(admin, "/overview")
        self.admin_get(admin, "/overview/progress")
        self.scan_all(college, [usn for _, usn in STUDENTS])
        return {
            "college": college,
            "units": {"CT": ct, "DB": db},
            "booklets": booklets,
            "papers": {k: p["id"] for k, p in papers.items()},
            "report": made["id"],
        }

    def scan_all(self, college: Any, usns: list[str]) -> None:
        texts = [line.lstrip("^> ") for line in JOURNEY_PAGE]
        names = [n for n, _ in STUDENTS]
        report = [REPORT["scope"], REPORT["note"], PASSED_TO[0]]
        student = [v.lower() for v in (*texts, *names, *usns)]
        # Notices: codes and ids only (D241, D271), nothing of a student or a report's text.
        allowed = {"id", "kind", "unit_id", "unit_code", "due_date", "request_id", "note"}
        allowed |= {"returned_by", "report_request_id", "purpose", "created_at", "read_at"}
        assert self.notices
        for notice in self.notices:
            assert set(notice) <= allowed, notice
            body = " ".join(_strings(notice)).lower()
            assert not [v for v in (*student, *(r.lower() for r in report)) if v in body]
        # Emails: no student, no mark or percentage, no report scope, note or passed-to name.
        for message in self.mail.sent:
            body = (message.subject + "\n" + message.text).lower()
            assert not [v for v in student if v in body], message.subject
            assert not [v for v in report if v.lower() in body], message.subject
            assert "%" not in body and "percent" not in body, message.subject
        # The audit log: no student, report text, return note or secret (D210, D270, O139).
        banned = [*student, *(v.lower() for v in (*report, REPORT["title"], RETURN_NOTE))]
        for event in self.events(college):
            lowered = event.payload.lower()
            assert DEV_PASSWORD.lower() not in lowered and "$argon2" not in lowered
            assert "token=" not in lowered
            assert not [v for v in banned if v in lowered], event.action
        # Nothing the Governor's audit browser returned names a student or holds a detail.
        for body in self.governor_bodies:
            if '"events"' in body:
                lowered = body.lower()
                assert not [v for v in banned if v in lowered]
                assert '"before"' not in lowered and '"after"' not in lowered
        # The SMEs read their own work only: no college figure reached them.
        for email in (SME_CT, SME_DB):
            for body in self.sme_bodies.get(email, []):
                assert "pass_rate" not in body and "mean_percent" not in body, email


__all__ = ["GovernorJourney"]
