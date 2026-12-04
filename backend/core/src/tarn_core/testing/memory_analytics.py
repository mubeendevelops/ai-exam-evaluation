"""The Governor's figures (P39, P41) computed in plain Python over the in-memory frozen records.
The PostgreSQL adapter computes the same with SQL aggregates; ``governor_contract`` and
``analytics_contract`` run one scenario against both."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from tarn_core.domain.analytics import (
    BANDS,
    AgreementCounts,
    AnalyticsFilter,
    AnalyticsOptions,
    FrozenPaper,
    GroupBy,
    GroupCounts,
    SlotCounts,
    SubjectOption,
    YearMarks,
    band,
    median,
    passes,
    percent,
)
from tarn_core.domain.assignments import AcademicYear
from tarn_core.domain.common import JsonValue
from tarn_core.domain.unit import FrozenAnswer, FrozenBooklet, FrozenOutcome, FrozenUnit
from tarn_core.domain.unit_marks import changed, is_marked
from tarn_core.ids import BlueprintId, CollegeId, SubjectId
from tarn_core.testing.memory_repositories import MemoryUnitRepository


def _snapshot(record: FrozenUnit, booklet: FrozenBooklet) -> Mapping[str, JsonValue]:
    for p in record.papers:
        if p.get("paper_id") == str(booklet.paper_id) and p.get("version") == booklet.paper_version:
            return p
    return {}


def _text(value: JsonValue | None) -> str:
    return value if isinstance(value, str) else ""


@dataclass(frozen=True, slots=True)
class _Row:
    record: FrozenUnit
    booklet: FrozenBooklet
    exam_code: str
    title: str


class MemoryAnalyticsRepository:
    def __init__(self, *, units: MemoryUnitRepository) -> None:
        self._units = units

    def year_marks(self, college_id: CollegeId, year: AcademicYear, pass_percent: int) -> YearMarks:
        records = [
            r
            for r in self._units.frozen_records(college_id)
            if r.frozen_at.astimezone(UTC).date() in year
        ]
        marked = [
            b
            for r in records
            for b in r.booklets
            if b.outcome is FrozenOutcome.APPROVED and b.total is not None and b.max_marks > 0
        ]
        return YearMarks(
            frozen_units=len(records),
            marked=len(marked),
            unmarked=sum(
                1 for r in records for b in r.booklets if b.outcome is FrozenOutcome.UNMARKED
            ),
            percent_sum=sum(
                (percent(b.total, b.max_marks) for b in marked if b.total is not None),
                Decimal(0),
            ),
            passed=sum(
                1
                for b in marked
                if b.total is not None and passes(b.total, b.max_marks, pass_percent)
            ),
        )

    # --- P41 ----------------------------------------------------------------------------------

    def _rows(self, college_id: CollegeId, where: AnalyticsFilter | None = None) -> list[_Row]:
        rows = []
        for record in self._units.frozen_records(college_id):
            for booklet in record.booklets:
                snap = _snapshot(record, booklet)
                row = _Row(
                    record=record,
                    booklet=booklet,
                    exam_code=_text(snap.get("exam_code")),
                    title=_text(snap.get("title")),
                )
                if where is None or where.keeps(
                    year=record.year, subject_id=record.subject_id, exam_code=row.exam_code
                ):
                    rows.append(row)
        return rows

    def options(self, college_id: CollegeId) -> AnalyticsOptions:
        rows = self._rows(college_id)
        latest: dict[SubjectId, FrozenUnit] = {}
        for r in sorted(rows, key=lambda r: r.record.frozen_at):
            latest[r.record.subject_id] = r.record
        return AnalyticsOptions(
            years=tuple({r.record.year for r in rows}),
            subjects=tuple(
                SubjectOption(subject_id=sid, name=rec.subject_name, code=rec.subject_code)
                for sid, rec in latest.items()
            ),
            exam_codes=tuple({r.exam_code for r in rows if r.exam_code}),
        )

    def groups(
        self, college_id: CollegeId, by: GroupBy, where: AnalyticsFilter, pass_percent: int
    ) -> Sequence[GroupCounts]:
        grouped: dict[str, list[_Row]] = defaultdict(list)
        for row in self._rows(college_id, where):
            key = {
                GroupBy.SUBJECT: str(row.record.subject_id),
                GroupBy.PAPER: str(row.booklet.paper_id),
                GroupBy.YEAR: row.record.year,
            }[by]
            grouped[key].append(row)
        found = []
        for key, rows in grouped.items():
            newest = max(rows, key=lambda r: (r.record.frozen_at, str(r.record.unit_id)))
            label, code = {
                GroupBy.SUBJECT: (newest.record.subject_name, newest.record.subject_code),
                GroupBy.PAPER: (newest.title, newest.exam_code),
                GroupBy.YEAR: (key, ""),
            }[by]
            marked = [r.booklet for r in rows if is_marked(r.booklet)]
            percents = [percent(b.total, b.max_marks) for b in marked if b.total is not None]
            bands = [0] * BANDS
            for b in marked:
                if b.total is not None:
                    bands[band(b.total, b.max_marks)] += 1
            found.append(
                GroupCounts(
                    key=key,
                    label=label,
                    code=code,
                    booklets=len(rows),
                    marked=len(marked),
                    unmarked=sum(1 for r in rows if r.booklet.outcome is FrozenOutcome.UNMARKED),
                    percent_sum=sum(percents, Decimal(0)),
                    median=median(percents),
                    lowest=min(percents, default=None),
                    highest=max(percents, default=None),
                    passed=sum(
                        1
                        for b in marked
                        if b.total is not None and passes(b.total, b.max_marks, pass_percent)
                    ),
                    bands=tuple(bands),
                )
            )
        return found

    def paper_versions(self, college_id: CollegeId, paper_id: BlueprintId) -> Sequence[FrozenPaper]:
        newest: dict[int, tuple[FrozenUnit, Mapping[str, JsonValue]]] = {}
        for row in sorted(self._rows(college_id), key=lambda r: r.record.frozen_at):
            if row.booklet.paper_id != paper_id:
                continue
            snap = _snapshot(row.record, row.booklet)
            newest[row.booklet.paper_version] = (row.record, snap)
        found = []
        for version, (_, snap) in sorted(newest.items(), reverse=True):
            document = snap.get("document")
            found.append(
                FrozenPaper(
                    paper_id=paper_id,
                    version=version,
                    title=_text(snap.get("title")),
                    exam_code=_text(snap.get("exam_code")),
                    document=document if isinstance(document, dict) else {},
                )
            )
        return found

    def question_counts(
        self, college_id: CollegeId, paper_id: BlueprintId, version: int
    ) -> Sequence[SlotCounts]:
        answers: dict[str, list[FrozenAnswer]] = defaultdict(list)
        newest_code: dict[str, tuple[tuple[datetime, str], str]] = {}
        for row in self._rows(college_id):
            b = row.booklet
            if b.paper_id != paper_id or b.paper_version != version or not is_marked(b):
                continue
            for a in b.answers:
                if a.sme_mark is None or a.max_marks <= 0:
                    continue
                answers[a.slot_label].append(a)
                key = (row.record.frozen_at, str(row.record.unit_id))
                if a.slot_label not in newest_code or key >= newest_code[a.slot_label][0]:
                    newest_code[a.slot_label] = (key, a.question_code)
        found = []
        for label, rows in answers.items():
            compared = [a for a in rows if a.ai_mark is not None]
            found.append(
                SlotCounts(
                    label=label,
                    question_code=newest_code[label][1],
                    max_marks=max(a.max_marks for a in rows),
                    answers=len(rows),
                    percent_sum=sum(
                        (percent(a.sme_mark, a.max_marks) for a in rows if a.sme_mark is not None),
                        Decimal(0),
                    ),
                    zeros=sum(1 for a in rows if a.sme_mark == 0),
                    compared=len(compared),
                    changed=sum(1 for a in compared if changed(a)),
                )
            )
        return found

    def agreement(self, college_id: CollegeId, where: AnalyticsFilter) -> Sequence[AgreementCounts]:
        by_subject: dict[SubjectId, list[tuple[_Row, Decimal, bool]]] = defaultdict(list)
        for row in self._rows(college_id, where):
            if not is_marked(row.booklet):
                continue
            for a in row.booklet.answers:
                if a.sme_mark is None or a.ai_mark is None or a.max_marks <= 0:
                    continue
                gap = abs(a.ai_mark - a.sme_mark) * 100 / a.max_marks
                by_subject[row.record.subject_id].append((row, gap, changed(a)))
        found = []
        for rows in by_subject.values():
            newest = max(rows, key=lambda r: (r[0].record.frozen_at, str(r[0].record.unit_id)))
            record = newest[0].record
            found.append(
                AgreementCounts(
                    subject_id=record.subject_id,
                    subject_name=record.subject_name,
                    subject_code=record.subject_code,
                    compared=len(rows),
                    gap_sum=sum((g for _, g, _ in rows), Decimal(0)),
                    changed=sum(1 for _, _, c in rows if c),
                )
            )
        return found
