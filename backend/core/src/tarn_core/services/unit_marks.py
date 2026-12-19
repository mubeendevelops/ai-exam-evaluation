"""The Governor's review of a unit's marks (P40, D251): for a submitted unit the preview of the
frozen record (``UnitFlowService.preview``, the freeze's own builder, nothing saved), for a
frozen unit the frozen record. Capability ``view_marks`` (the Governor; never the admin,
D167). Rows carry the student's name and roll number, the outcome, the totals, the unmarked
reason and note, the sheet versions and per-answer AI, SME and maximum marks; never page
images, OCR or answer text, SME remarks or tags. An open unit is not found, like another
college's."""

from dataclasses import dataclass

from tarn_core.domain.common import BlobKey
from tarn_core.domain.personas import Capability
from tarn_core.domain.tenancy import Student
from tarn_core.domain.unit import FrozenBooklet, FrozenSheet, FrozenUnit, Unit, UnitState
from tarn_core.domain.unit_marks import MarksQuery, MarksSummary, summarize
from tarn_core.errors import NotFoundError
from tarn_core.ids import BookletId, CollegeId, StudentId, UnitId, UserId
from tarn_core.ports.repositories import (
    BookletRepository,
    CollegeRepository,
    ResultSheetRepository,
    StudentRepository,
    UnitRepository,
    UserRepository,
)
from tarn_core.ports.storage import BlobStore
from tarn_core.services.access import require
from tarn_core.services.unit_flow import UnitFlowService


@dataclass(frozen=True, slots=True, kw_only=True)
class MarksRow:
    booklet: FrozenBooklet
    name: str
    usn: str


@dataclass(frozen=True, slots=True, kw_only=True)
class UnitMarks:
    unit: Unit
    record: FrozenUnit
    preview: bool
    """True for a submitted unit: the record it would get if frozen now."""
    summary: MarksSummary
    """Over every booklet of the unit, whatever the filter."""
    rows: tuple[MarksRow, ...]
    """The page asked for, by roll number."""
    matching: int


class UnitMarksService:
    def __init__(
        self,
        *,
        units: UnitRepository,
        users: UserRepository,
        students: StudentRepository,
        colleges: CollegeRepository,
        booklets: BookletRepository,
        sheets: ResultSheetRepository,
        blobs: BlobStore,
        flow: UnitFlowService,
    ) -> None:
        self._units = units
        self._users = users
        self._students = students
        self._colleges = colleges
        self._booklets = booklets
        self._sheets = sheets
        self._blobs = blobs
        self._flow = flow

    def _record(
        self, college_id: CollegeId, actor_id: UserId, unit_id: UnitId
    ) -> tuple[Unit, FrozenUnit, bool]:
        require(self._users.get(college_id, actor_id), Capability.VIEW_MARKS)
        unit = self._units.get(college_id, unit_id)
        if unit.state is UnitState.FROZEN:
            record = self._units.frozen(college_id, unit.id)
            if record is None:  # pragma: no cover - the freeze writes both in one transaction
                raise NotFoundError(f"unit {unit_id}")
            return unit, record, False
        if unit.state is UnitState.SUBMITTED:
            return unit, self._flow.preview(college_id, actor_id, unit.id), True
        raise NotFoundError(f"unit {unit_id}")

    def marks(
        self, college_id: CollegeId, actor_id: UserId, unit_id: UnitId, query: MarksQuery
    ) -> UnitMarks:
        unit, record, preview = self._record(college_id, actor_id, unit_id)
        students: dict[StudentId, Student] = {}
        for b in record.booklets:
            if b.student_id not in students:
                students[b.student_id] = self._students.get(college_id, b.student_id)
        rows = sorted(
            (
                MarksRow(
                    booklet=b,
                    name=students[b.student_id].name,
                    usn=students[b.student_id].usn,
                )
                for b in record.booklets
            ),
            key=lambda r: (r.usn, str(r.booklet.booklet_id)),
        )
        kept = [r for r in rows if query.keeps(name=r.name, usn=r.usn, outcome=r.booklet.outcome)]
        return UnitMarks(
            unit=unit,
            record=record,
            preview=preview,
            summary=summarize(record.booklets, self._colleges.get(college_id).pass_percent),
            rows=tuple(kept[query.offset : query.offset + query.limit]),
            matching=len(kept),
        )

    def sheet_pdf(
        self,
        college_id: CollegeId,
        actor_id: UserId,
        unit_id: UnitId,
        booklet_id: BookletId,
        version: int,
    ) -> tuple[FrozenSheet, Student, bytes]:
        """One result sheet PDF of a booklet of a submitted or frozen unit. For a frozen unit
        the sheet named by the frozen record; for a submitted one the issued sheet (nothing
        in the unit can change while it is submitted, D199)."""
        require(self._users.get(college_id, actor_id), Capability.VIEW_MARKS)
        unit = self._units.get(college_id, unit_id)
        if unit.state is UnitState.FROZEN:
            record = self._units.frozen(college_id, unit.id)
            found = None if record is None else record.booklet(booklet_id)
            sheets = () if found is None else found.sheets
            student_id = None if found is None else found.student_id
        elif unit.state is UnitState.SUBMITTED:
            booklet = self._booklets.get(college_id, booklet_id)
            if booklet.unit_id != unit.id:
                raise NotFoundError(f"booklet {booklet_id}")
            sheets = tuple(
                FrozenSheet(
                    version=s.version,
                    total=s.total,
                    max_marks=s.max_marks,
                    issued_by=s.issued_by,
                    issued_at=s.issued_at,
                    note=s.note,
                    pdf_key=None if s.pdf is None else s.pdf.value,
                )
                for s in self._sheets.versions(college_id, booklet.id)
            )
            student_id = booklet.student_id
        else:
            raise NotFoundError(f"unit {unit_id}")
        sheet = next((s for s in sheets if s.version == version), None)
        if sheet is None or sheet.pdf_key is None or student_id is None:
            raise NotFoundError(f"result sheet v{version}")
        student = self._students.get(college_id, student_id)
        return sheet, student, self._blobs.get(BlobKey(sheet.pdf_key))


__all__ = ["MarksRow", "UnitMarks", "UnitMarksService"]
