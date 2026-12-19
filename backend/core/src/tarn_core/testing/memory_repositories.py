"""In-memory repositories for tests. They filter by college the way PostgreSQL RLS will,
and log every college id they are called with, so tests can prove isolation."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

from tarn_core.domain.blueprint import (
    BlueprintKind,
    BlueprintPage,
    BlueprintQuery,
    BlueprintSummary,
    ExamBlueprint,
    blueprint_summary,
)
from tarn_core.domain.booklet import (
    WAITING_STATUSES,
    Answer,
    AnswerStatus,
    Booklet,
    Page,
    Region,
    Segment,
)
from tarn_core.domain.common import EngineRef
from tarn_core.domain.content import (
    Glossary,
    KeyFile,
    Question,
    ReferenceAnswer,
    ReferenceDiagram,
    RubricCriterion,
)
from tarn_core.domain.diagram import StudentDiagram
from tarn_core.domain.review import Amendment, BookletLock, RegionEdit, ResultSheet, Review
from tarn_core.domain.scoring import AnswerScore, SentenceVector
from tarn_core.domain.search import StudentHit
from tarn_core.domain.student_list import (
    ROW_STATUS_OF,
    AnswerTally,
    UnitRowQuery,
    UnitRows,
)
from tarn_core.domain.tenancy import College, Role, Student, SubjectGrant, User
from tarn_core.domain.unit import (
    DelegationRequest,
    FrozenUnit,
    RequestState,
    Unit,
    UnitState,
    UnitSubmission,
    UnitTransfer,
)
from tarn_core.errors import (
    AlreadyExistsError,
    InvariantError,
    NotFoundError,
    StaleWriteError,
    TenantViolationError,
)
from tarn_core.ids import (
    AnswerId,
    BlueprintId,
    BookletId,
    CollegeId,
    DelegationRequestId,
    PageId,
    QuestionId,
    SegmentId,
    StudentId,
    SubjectId,
    UnitId,
    UnitSubmissionId,
    UnitTransferId,
    UserId,
)
from tarn_core.ports.repositories import ContentItem, QuestionPage, QuestionPart, QuestionQuery


class TenantLog:
    """Every college id passed to a college repository, in call order."""

    def __init__(self) -> None:
        self.calls: list[CollegeId] = []

    def touch(self, college_id: CollegeId) -> None:
        self.calls.append(college_id)

    @property
    def colleges(self) -> set[CollegeId]:
        return set(self.calls)


class _CollegeRow(Protocol):
    @property
    def college_id(self) -> CollegeId: ...


class _Table[K, V: _CollegeRow]:
    """Rows partitioned by college. A lookup in college A cannot reach college B's rows."""

    def __init__(self, log: TenantLog, name: str) -> None:
        self._rows: dict[CollegeId, dict[K, V]] = {}
        self._log = log
        self._name = name

    def rows(self, college_id: CollegeId) -> dict[K, V]:
        self._log.touch(college_id)
        return self._rows.setdefault(college_id, {})

    def get(self, college_id: CollegeId, key: K) -> V:
        try:
            return self.rows(college_id)[key]
        except KeyError:
            raise NotFoundError(f"{self._name} {key}") from None

    def put(self, college_id: CollegeId, key: K, row: V) -> None:
        if row.college_id != college_id:
            raise TenantViolationError(
                f"{self._name} of another college written through {college_id}"
            )
        self.rows(college_id)[key] = row

    def values(self, college_id: CollegeId) -> list[V]:
        return list(self.rows(college_id).values())

    def drop_where(self, college_id: CollegeId, doomed: Callable[[V], bool]) -> None:
        rows = self.rows(college_id)
        for key in [k for k, v in rows.items() if doomed(v)]:
            del rows[key]


class MemoryContentRepository:
    """A college's content, partitioned by college like the other college repositories."""

    def __init__(self, log: TenantLog | None = None) -> None:
        # per college, keyed by (type name, id); each list holds versions 1..n in order
        self._items: dict[CollegeId, dict[tuple[str, UUID], list[ContentItem]]] = {}
        self._log = log if log is not None else TenantLog()
        self.holds: list[tuple[CollegeId, BlueprintId, bool]] = []
        """Every ``hold_blueprint`` call (college, blueprint, exclusive), for tests."""

    def hold_blueprint(
        self, college_id: CollegeId, blueprint_id: BlueprintId, *, exclusive: bool
    ) -> None:
        """One process, one writer at a time: nothing to wait for; recorded for tests."""
        self._log.touch(college_id)
        self.holds.append((college_id, blueprint_id, exclusive))

    def _college(self, college_id: CollegeId) -> dict[tuple[str, UUID], list[ContentItem]]:
        self._log.touch(college_id)
        return self._items.setdefault(college_id, {})

    def get[T: ContentItem](
        self, college_id: CollegeId, kind: type[T], item_id: UUID, version: int | None = None
    ) -> T:
        history = self._college(college_id).get((kind.__name__, item_id), [])
        if not history or (version is not None and not 1 <= version <= len(history)):
            raise NotFoundError(f"{kind.__name__} {item_id} v{version}")
        item = history[-1] if version is None else history[version - 1]
        if not isinstance(item, kind):  # cannot happen: stored under its own type
            raise NotFoundError(f"{kind.__name__} {item_id}")
        return item

    def versions[T: ContentItem](
        self, college_id: CollegeId, kind: type[T], item_id: UUID
    ) -> Sequence[T]:
        history = self._college(college_id).get((kind.__name__, item_id), [])
        return [i for i in history if isinstance(i, kind)]

    def latest[T: ContentItem](self, college_id: CollegeId, kind: type[T]) -> Sequence[T]:
        newest = (
            history[-1]
            for (name, _), history in self._college(college_id).items()
            if name == kind.__name__
        )
        return [item for item in newest if isinstance(item, kind)]

    def for_question[T: QuestionPart](
        self, college_id: CollegeId, kind: type[T], question_id: QuestionId
    ) -> Sequence[T]:
        found: list[T] = []
        for (kind_name, _), history in self._college(college_id).items():
            latest = history[-1]
            if (
                kind_name == kind.__name__
                and isinstance(latest, kind)
                and latest.question_id == question_id
                and not getattr(latest, "retired", False)
            ):
                found.append(latest)
        return found

    def search_questions(
        self, college_id: CollegeId, query: QuestionQuery, *, limit: int, offset: int = 0
    ) -> QuestionPage:
        hits = [q for q in self.latest(college_id, Question) if self._matches(college_id, query, q)]
        hits.sort(key=lambda q: (q.code.casefold(), str(q.id)))
        return QuestionPage(items=tuple(hits[offset : offset + limit]), total=len(hits))

    def _matches(self, college_id: CollegeId, query: QuestionQuery, q: Question) -> bool:
        if query.subject_id is not None and q.subject_id != query.subject_id:
            return False
        if query.subject_ids is not None and q.subject_id not in query.subject_ids:
            return False
        if query.difficulty is not None and q.difficulty != query.difficulty:
            return False
        if query.topic and q.category.casefold() != query.topic.casefold():
            return False
        if query.code:
            wanted, code = query.code.casefold(), q.code.casefold()
            if (code != wanted) if query.exact_code else (wanted not in code):
                return False
        if query.keyword:
            word = query.keyword.casefold()
            texts = [q.text, q.code, q.category]
            texts += [a.text for a in self.for_question(college_id, ReferenceAnswer, q.id)]
            if not any(word in t.casefold() for t in texts):
                return False
        return True

    def topics(
        self,
        college_id: CollegeId,
        subject_id: SubjectId | None = None,
        *,
        subject_ids: frozenset[SubjectId] | None = None,
    ) -> Sequence[str]:
        found: dict[str, str] = {}
        for q in self.latest(college_id, Question):
            if (
                q.category.strip()
                and (subject_id is None or q.subject_id == subject_id)
                and (subject_ids is None or q.subject_id in subject_ids)
            ):
                found.setdefault(q.category.casefold(), q.category)
        return sorted(found.values(), key=str.casefold)

    def key_counts(
        self, college_id: CollegeId, question_ids: Sequence[QuestionId]
    ) -> Mapping[QuestionId, int]:
        return {
            qid: len(self.for_question(college_id, ReferenceAnswer, qid))
            + len(self.for_question(college_id, KeyFile, qid))
            for qid in question_ids
        }

    def save(self, college_id: CollegeId, item: ContentItem) -> None:
        if item.meta.college_id != college_id:
            raise TenantViolationError(
                f"{type(item).__name__} of another college written through {college_id}"
            )
        if any(
            (type(item).__name__, item.id) in items
            for other, items in self._items.items()
            if other != college_id
        ):
            # PostgreSQL refuses it too: ids are unique across colleges.
            raise InvariantError(f"{type(item).__name__} {item.id}: id already in use")
        history = self._college(college_id).setdefault((type(item).__name__, item.id), [])
        if item.meta.version != len(history) + 1:
            raise InvariantError(
                f"{type(item).__name__} {item.id}: expected version {len(history) + 1}, "
                f"got {item.meta.version}"
            )
        history.append(item)

    def question_parts(
        self, college_id: CollegeId, question_id: QuestionId
    ) -> Sequence[QuestionPart]:
        parts = (ReferenceAnswer, RubricCriterion, Glossary, ReferenceDiagram, KeyFile)
        return [
            item
            for history in self._college(college_id).values()
            for item in history
            if isinstance(item, parts) and item.question_id == question_id
        ]

    def delete_question(self, college_id: CollegeId, question_id: QuestionId) -> int:
        items = self._college(college_id)
        doomed = [
            key
            for key, history in items.items()
            if key == ("Question", question_id)
            or (key[0] != "Question" and getattr(history[-1], "question_id", None) == question_id)
        ]
        if ("Question", question_id) not in items:
            raise NotFoundError(f"question {question_id}")
        count = 0
        for key in doomed:
            count += len(items.pop(key))
        return count

    def blueprint_summaries(
        self, college_id: CollegeId, query: BlueprintQuery
    ) -> Sequence[BlueprintSummary]:
        newest = self.latest(college_id, ExamBlueprint)
        uses: dict[BlueprintId, int] = {}
        for b in newest:
            if b.kind is BlueprintKind.PAPER and b.from_schema is not None:
                uses[b.from_schema] = uses.get(b.from_schema, 0) + 1
        title = query.title.lower()
        batch = query.target_batch.lower()
        search = query.search.lower()
        descriptor = query.descriptor.lower()
        found = []
        for b in newest:
            first = self.versions(college_id, ExamBlueprint, b.id)[0].saved_at
            if (
                (query.kind is None or b.kind is query.kind)
                and (query.subject_ids is None or b.subject_id in query.subject_ids)
                and title in b.title.lower()
                and (not batch or b.target_batch.lower() == batch)
                and (
                    search in b.title.lower()
                    or search in b.descriptor.lower()
                    or search in b.exam_code.lower()
                )
                and (not descriptor or b.descriptor.lower() == descriptor)
                and (
                    query.created_on is None
                    or (first is not None and first.astimezone(UTC).date() == query.created_on)
                )
            ):
                found.append(blueprint_summary(b, uses.get(b.id, 0), first))
        return found

    def blueprint_page(
        self, college_id: CollegeId, query: BlueprintQuery, *, limit: int, offset: int = 0
    ) -> BlueprintPage:
        found = sorted(
            self.blueprint_summaries(college_id, query),
            key=lambda b: (b.title.casefold(), str(b.id)),
        )
        # Most recently saved first; a stable sort keeps title order among equal times.
        found.sort(key=lambda b: b.saved_at or datetime.min.replace(tzinfo=UTC), reverse=True)
        return BlueprintPage(items=tuple(found[offset : offset + limit]), total=len(found))

    def target_batches(
        self,
        college_id: CollegeId,
        kind: BlueprintKind,
        *,
        subject_ids: frozenset[SubjectId] | None = None,
    ) -> Sequence[str]:
        return self._header_values(college_id, kind, "target_batch", subject_ids)

    def descriptors(
        self,
        college_id: CollegeId,
        kind: BlueprintKind,
        *,
        subject_ids: frozenset[SubjectId] | None = None,
    ) -> Sequence[str]:
        return self._header_values(college_id, kind, "descriptor", subject_ids)

    def _header_values(
        self,
        college_id: CollegeId,
        kind: BlueprintKind,
        name: str,
        subject_ids: frozenset[SubjectId] | None,
    ) -> Sequence[str]:
        found: set[str] = set()
        for b in self.latest(college_id, ExamBlueprint):
            value = str(getattr(b, name))
            if b.kind is kind and value and (subject_ids is None or b.subject_id in subject_ids):
                found.add(value)
        return sorted(found, key=lambda t: (t.lower(), t))

    def delete_blueprint(self, college_id: CollegeId, blueprint_id: BlueprintId) -> int:
        history = self._college(college_id).pop(("ExamBlueprint", blueprint_id), None)
        if not history:
            raise NotFoundError(f"blueprint {blueprint_id}")
        return len(history)


class MemoryCollegeRepository:
    def __init__(self, log: TenantLog) -> None:
        self._colleges: dict[CollegeId, College] = {}
        self._log = log

    def get(self, college_id: CollegeId) -> College:
        self._log.touch(college_id)
        try:
            return self._colleges[college_id]
        except KeyError:
            raise NotFoundError(f"college {college_id}") from None

    def names(self, college_ids: Sequence[CollegeId]) -> Mapping[CollegeId, str]:
        # Not logged: the college directory (names only) is public.
        return {i: self._colleges[i].name for i in college_ids if i in self._colleges}

    def save(self, college: College) -> None:
        self._log.touch(college.id)
        self._colleges[college.id] = college


class MemoryUserRepository:
    def __init__(self, log: TenantLog) -> None:
        self._t: _Table[UserId, User] = _Table(log, "user")

    def get(self, college_id: CollegeId, user_id: UserId) -> User:
        return self._t.get(college_id, user_id)

    def list(self, college_id: CollegeId) -> Sequence[User]:
        return self._t.values(college_id)

    def save(self, college_id: CollegeId, user: User) -> None:
        # Like the partial unique indexes of migration 0013: one admin and one governor.
        if user.role in (Role.ADMIN, Role.GOVERNOR) and any(
            u.role is user.role and u.id != user.id for u in self._t.values(college_id)
        ):
            raise InvariantError(f"the college already has a {user.role.value}")
        self._t.put(college_id, user.id, user)


class MemoryEntitlementRepository:
    def __init__(self, log: TenantLog) -> None:
        self._t: _Table[tuple[UserId, SubjectId], SubjectGrant] = _Table(log, "subject grant")

    def subjects_of(self, college_id: CollegeId, user_id: UserId) -> frozenset[SubjectId]:
        return frozenset(g.subject_id for g in self._t.values(college_id) if g.user_id == user_id)

    def grants(self, college_id: CollegeId) -> Sequence[SubjectGrant]:
        return self._t.values(college_id)

    def grant(self, college_id: CollegeId, grant: SubjectGrant) -> None:
        if (grant.user_id, grant.subject_id) not in self._t.rows(college_id):
            self._t.put(college_id, (grant.user_id, grant.subject_id), grant)

    def revoke(self, college_id: CollegeId, user_id: UserId, subject_id: SubjectId) -> None:
        self._t.rows(college_id).pop((user_id, subject_id), None)


class MemoryUnitRepository:
    """Like ``units`` (0014): unique code and (paper, lower(year)) per college."""

    def __init__(self, log: TenantLog) -> None:
        self._t: _Table[UnitId, Unit] = _Table(log, "unit")
        self._transfers: _Table[UnitTransferId, UnitTransfer] = _Table(log, "unit transfer")
        self._requests: _Table[DelegationRequestId, DelegationRequest] = _Table(
            log, "delegation request"
        )
        self._submissions: _Table[UnitSubmissionId, UnitSubmission] = _Table(log, "unit submission")
        self._frozen: _Table[UnitId, FrozenUnit] = _Table(log, "frozen unit")

    def get(self, college_id: CollegeId, unit_id: UnitId) -> Unit:
        return self._t.get(college_id, unit_id)

    def list(
        self,
        college_id: CollegeId,
        *,
        subject_id: SubjectId | None = None,
        owner_id: UserId | None = None,
        state: UnitState | None = None,
    ) -> Sequence[Unit]:
        return [
            u
            for u in self._t.values(college_id)
            if (subject_id is None or u.subject_id == subject_id)
            and (owner_id is None or u.owner_id == owner_id)
            and (state is None or u.state is state)
        ]

    def find(self, college_id: CollegeId, paper_id: BlueprintId, year: str) -> Unit | None:
        wanted = year.casefold()
        return next(
            (
                u
                for u in self._t.values(college_id)
                if u.paper_id == paper_id and u.year.casefold() == wanted
            ),
            None,
        )

    def count(self, college_id: CollegeId) -> int:
        return len(self._t.values(college_id))

    def save(self, college_id: CollegeId, unit: Unit) -> None:
        stored = self._t.rows(college_id).get(unit.id)
        if stored is not None and unit.version != stored.version + 1:
            raise StaleWriteError(f"unit {unit.code} was changed by someone else")
        for other in self._t.values(college_id):
            if other.id == unit.id:
                continue
            if other.code == unit.code:
                raise AlreadyExistsError(f"unit code {unit.code} is taken")
            if other.paper_id == unit.paper_id and other.year.casefold() == unit.year.casefold():
                raise AlreadyExistsError("a unit for this paper and year exists already")
        self._t.put(college_id, unit.id, unit)

    def save_transfer(self, college_id: CollegeId, transfer: UnitTransfer) -> None:
        self.get(college_id, transfer.unit_id)  # like the composite foreign key
        if transfer.id in self._transfers.rows(college_id):
            raise AlreadyExistsError(f"unit transfer {transfer.id}")
        self._transfers.put(college_id, transfer.id, transfer)

    def transfers(self, college_id: CollegeId, unit_id: UnitId) -> Sequence[UnitTransfer]:
        return [t for t in self._transfers.values(college_id) if t.unit_id == unit_id]

    def get_request(
        self, college_id: CollegeId, request_id: DelegationRequestId
    ) -> DelegationRequest:
        return self._requests.get(college_id, request_id)

    def requests(
        self,
        college_id: CollegeId,
        *,
        requested_by: UserId | None = None,
        state: RequestState | None = None,
    ) -> Sequence[DelegationRequest]:
        return [
            r
            for r in self._requests.values(college_id)
            if (requested_by is None or r.requested_by == requested_by)
            and (state is None or r.state is state)
        ]

    def pending_request(self, college_id: CollegeId, unit_id: UnitId) -> DelegationRequest | None:
        return next(
            (r for r in self._requests.values(college_id) if r.unit_id == unit_id and r.pending),
            None,
        )

    def save_request(self, college_id: CollegeId, request: DelegationRequest) -> None:
        # Like 0015: one pending request per unit; a closed request is not reopened.
        self.get(college_id, request.unit_id)
        stored = self._requests.rows(college_id).get(request.id)
        if stored is not None and not stored.pending:
            raise StaleWriteError("the request is closed already")
        if request.pending:
            other = self.pending_request(college_id, request.unit_id)
            if other is not None and other.id != request.id:
                raise AlreadyExistsError("a request for this unit is waiting already")
        self._requests.put(college_id, request.id, request)

    def save_submission(self, college_id: CollegeId, submission: UnitSubmission) -> None:
        self.get(college_id, submission.unit_id)
        stored = self._submissions.rows(college_id).get(submission.id)
        unreturned = replace(submission, returned_by=None, returned_at=None, return_note="")
        if stored is not None and (stored.returned or unreturned != stored):
            raise StaleWriteError("the submission was returned already")
        self._submissions.put(college_id, submission.id, submission)

    def submissions(self, college_id: CollegeId, unit_id: UnitId) -> Sequence[UnitSubmission]:
        return [x for x in self._submissions.values(college_id) if x.unit_id == unit_id]

    def save_frozen(self, college_id: CollegeId, record: FrozenUnit) -> None:
        self.get(college_id, record.unit_id)
        if record.unit_id in self._frozen.rows(college_id):
            raise AlreadyExistsError("the unit was frozen already")
        self._frozen.put(college_id, record.unit_id, record)

    def frozen(self, college_id: CollegeId, unit_id: UnitId) -> FrozenUnit | None:
        return self._frozen.rows(college_id).get(unit_id)

    def frozen_records(self, college_id: CollegeId) -> Sequence[FrozenUnit]:
        """Every frozen record of the college (the in-memory analytics read them)."""
        return list(self._frozen.rows(college_id).values())


class MemoryStudentRepository:
    def __init__(self, log: TenantLog) -> None:
        self._t: _Table[StudentId, Student] = _Table(log, "student")

    def get(self, college_id: CollegeId, student_id: StudentId) -> Student:
        return self._t.get(college_id, student_id)

    def list(self, college_id: CollegeId) -> Sequence[Student]:
        return self._t.values(college_id)

    def find_by_usn(self, college_id: CollegeId, usn: str) -> Student | None:
        return next((s for s in self._t.values(college_id) if s.usn == usn), None)

    def search(self, college_id: CollegeId, query: str, limit: int) -> Sequence[Student]:
        q = query.strip().lower()
        usn = "".join(q.split()).upper()
        hits = [
            s
            for s in self._t.values(college_id)
            if not q or s.usn.startswith(usn) or q in s.name.lower()
        ]
        return sorted(hits, key=lambda s: (s.name.lower(), s.usn))[:limit]

    def save(self, college_id: CollegeId, student: Student) -> None:
        self._t.put(college_id, student.id, student)


class MemoryBookletRepository:
    def __init__(self, log: TenantLog, *, students: MemoryStudentRepository) -> None:
        self._students = students
        self._booklets: _Table[BookletId, Booklet] = _Table(log, "booklet")
        self._pages: _Table[PageId, Page] = _Table(log, "page")
        self._regions: _Table[UUID, Region] = _Table(log, "region")
        self._segments: _Table[UUID, Segment] = _Table(log, "segment")
        self._answers: _Table[AnswerId, Answer] = _Table(log, "answer")
        self._diagrams: _Table[UUID, StudentDiagram] = _Table(log, "diagram")
        self._locks: _Table[BookletId, BookletLock] = _Table(log, "booklet lock")
        self._amendments: _Table[UUID, Amendment] = _Table(log, "amendment")
        self._region_edits: _Table[UUID, RegionEdit] = _Table(log, "region edit")

    def get(self, college_id: CollegeId, booklet_id: BookletId) -> Booklet:
        return self._booklets.get(college_id, booklet_id)

    def list(self, college_id: CollegeId) -> Sequence[Booklet]:
        return self._booklets.values(college_id)

    def find_by_hash(self, college_id: CollegeId, file_sha256: str) -> Sequence[Booklet]:
        return [b for b in self._booklets.values(college_id) if b.file_sha256 == file_sha256]

    def in_unit(self, college_id: CollegeId, unit_id: UnitId) -> Sequence[Booklet]:
        return [b for b in self._booklets.values(college_id) if b.unit_id == unit_id]

    def unit_rows(self, college_id: CollegeId, unit_id: UnitId, query: UnitRowQuery) -> UnitRows:
        needle = query.needle
        usn = "".join(needle.split()).upper()
        found: list[tuple[str, str, Booklet]] = []
        for b in self.in_unit(college_id, unit_id):
            student = self._students.get(college_id, b.student_id)
            if query.rows and ROW_STATUS_OF[b.status] not in query.rows:
                continue
            if needle and not (student.usn.startswith(usn) or needle in student.name.lower()):
                continue
            found.append((student.usn, str(b.id), b))
        found.sort(key=lambda t: (t[0], t[1]))
        end = None if query.limit is None else query.offset + query.limit
        page = [b for _, _, b in found[query.offset : end]]
        tallies: dict[BookletId, AnswerTally] = {}
        for b in page:
            attempted = [a for a in self.answers(college_id, b.id) if a.segment_ids]
            tallies[b.id] = AnswerTally(
                attempted=len(attempted),
                approved=sum(1 for a in attempted if a.status is AnswerStatus.APPROVED),
            )
        return UnitRows(booklets=page, tallies=tallies, matching=len(found))

    def find_students(
        self, college_id: CollegeId, unit_ids: frozenset[UnitId], text: str, *, limit: int
    ) -> Sequence[StudentHit]:
        needle = text.strip().lower()
        usn = "".join(needle.split()).upper()
        found: list[StudentHit] = []
        for b in self._booklets.values(college_id):
            if b.unit_id not in unit_ids:
                continue
            student = self._students.get(college_id, b.student_id)
            if needle and (student.usn.startswith(usn) or needle in student.name.lower()):
                found.append(
                    StudentHit(
                        booklet_id=b.id, unit_id=b.unit_id, name=student.name, usn=student.usn
                    )
                )
        found.sort(key=lambda h: (h.usn, str(h.booklet_id)))
        return found[:limit]

    def count_waiting(self, college_id: CollegeId, user_id: UserId) -> int:
        return sum(
            1
            for b in self._booklets.values(college_id)
            if b.uploaded_by == user_id and b.status in WAITING_STATUSES
        )

    def pins_blueprint(self, college_id: CollegeId, blueprint_id: BlueprintId) -> bool:
        return any(b.blueprint.id == blueprint_id for b in self._booklets.values(college_id))

    def save(self, college_id: CollegeId, booklet: Booklet) -> None:
        self._booklets.put(college_id, booklet.id, booklet)

    def delete(self, college_id: CollegeId, booklet_id: BookletId) -> None:
        self._booklets.get(college_id, booklet_id)
        page_ids = {p.id for p in self.pages(college_id, booklet_id)}
        del self._booklets.rows(college_id)[booklet_id]
        self._regions.drop_where(college_id, lambda r: r.page_id in page_ids)
        self._pages.drop_where(college_id, lambda p: p.booklet_id == booklet_id)
        self._segments.drop_where(college_id, lambda s: s.booklet_id == booklet_id)
        self._answers.drop_where(college_id, lambda a: a.booklet_id == booklet_id)
        self._diagrams.drop_where(college_id, lambda d: d.booklet_id == booklet_id)
        self._locks.drop_where(college_id, lambda lk: lk.booklet_id == booklet_id)
        self._amendments.drop_where(college_id, lambda a: a.booklet_id == booklet_id)
        self._region_edits.drop_where(college_id, lambda e: e.booklet_id == booklet_id)

    def pages(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[Page]:
        found = [p for p in self._pages.values(college_id) if p.booklet_id == booklet_id]
        return sorted(found, key=lambda p: p.index)

    def save_page(self, college_id: CollegeId, page: Page) -> None:
        self._pages.put(college_id, page.id, page)

    def regions(self, college_id: CollegeId, page_id: PageId) -> Sequence[Region]:
        return [r for r in self._regions.values(college_id) if r.page_id == page_id]

    def save_region(self, college_id: CollegeId, region: Region) -> None:
        self._regions.put(college_id, region.id, region)

    def replace_regions(
        self, college_id: CollegeId, page_id: PageId, regions: Sequence[Region]
    ) -> None:
        self._pages.get(college_id, page_id)
        for region in regions:
            if region.page_id != page_id:
                raise InvariantError("every region must belong to the page being replaced")
            if region.college_id != college_id:
                raise TenantViolationError(
                    f"region of another college written through {college_id}"
                )
        self._regions.drop_where(college_id, lambda r: r.page_id == page_id)
        for region in regions:
            self._regions.put(college_id, region.id, region)

    def segments(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[Segment]:
        found = [s for s in self._segments.values(college_id) if s.booklet_id == booklet_id]
        return sorted(found, key=lambda s: s.position)

    def save_segment(self, college_id: CollegeId, segment: Segment) -> None:
        self._booklets.get(college_id, segment.booklet_id)
        self._segments.put(college_id, segment.id, segment)

    def delete_segment(self, college_id: CollegeId, segment_id: SegmentId) -> None:
        self._segments.drop_where(college_id, lambda s: s.id == segment_id)
        self._diagrams.drop_where(college_id, lambda d: d.segment_id == segment_id)

    def answers(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[Answer]:
        return [a for a in self._answers.values(college_id) if a.booklet_id == booklet_id]

    def get_answer(self, college_id: CollegeId, answer_id: AnswerId) -> Answer:
        return self._answers.get(college_id, answer_id)

    def save_answer(self, college_id: CollegeId, answer: Answer) -> None:
        self._answers.put(college_id, answer.id, answer)

    def delete_answer(self, college_id: CollegeId, answer_id: AnswerId) -> None:
        self._answers.drop_where(college_id, lambda a: a.id == answer_id)

    def diagrams(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[StudentDiagram]:
        return [d for d in self._diagrams.values(college_id) if d.booklet_id == booklet_id]

    def save_diagram(self, college_id: CollegeId, diagram: StudentDiagram) -> None:
        self._diagrams.put(college_id, diagram.id, diagram)

    def lock(self, college_id: CollegeId, booklet_id: BookletId) -> BookletLock | None:
        self._booklets.get(college_id, booklet_id)
        return self._locks.rows(college_id).get(booklet_id)

    def save_lock(self, college_id: CollegeId, lock: BookletLock) -> None:
        self._booklets.get(college_id, lock.booklet_id)
        self._locks.put(college_id, lock.booklet_id, lock)

    def delete_lock(self, college_id: CollegeId, booklet_id: BookletId) -> None:
        self._locks.drop_where(college_id, lambda lk: lk.booklet_id == booklet_id)

    def amendments(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[Amendment]:
        found = [a for a in self._amendments.values(college_id) if a.booklet_id == booklet_id]
        return sorted(found, key=lambda a: a.opened_at)

    def save_amendment(self, college_id: CollegeId, amendment: Amendment) -> None:
        self._booklets.get(college_id, amendment.booklet_id)
        self._amendments.put(college_id, amendment.id, amendment)

    def save_region_edit(self, college_id: CollegeId, edit: RegionEdit) -> None:
        self._booklets.get(college_id, edit.booklet_id)
        if edit.id in self._region_edits.rows(college_id):
            raise InvariantError("region edits are insert-only")
        self._region_edits.put(college_id, edit.id, edit)

    def region_edits(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[RegionEdit]:
        return [e for e in self._region_edits.values(college_id) if e.booklet_id == booklet_id]


class MemoryScoreRepository:
    def __init__(self, log: TenantLog) -> None:
        self._scores: _Table[UUID, AnswerScore] = _Table(log, "answer score")
        self._reviews: _Table[UUID, Review] = _Table(log, "review")
        self._log = log
        self._vectors: dict[tuple[CollegeId, AnswerId, EngineRef], tuple[SentenceVector, ...]] = {}

    def save_score(self, college_id: CollegeId, score: AnswerScore) -> None:
        self._scores.put(college_id, score.id, score)

    def scores(self, college_id: CollegeId, answer_id: AnswerId) -> Sequence[AnswerScore]:
        return [s for s in self._scores.values(college_id) if s.answer_id == answer_id]

    def save_review(self, college_id: CollegeId, review: Review) -> None:
        self._reviews.put(college_id, review.id, review)

    def reviews(self, college_id: CollegeId, answer_id: AnswerId) -> Sequence[Review]:
        return [r for r in self._reviews.values(college_id) if r.answer_id == answer_id]

    def delete_for_answers(self, college_id: CollegeId, answer_ids: Sequence[AnswerId]) -> None:
        doomed = set(answer_ids)
        self._scores.drop_where(college_id, lambda s: s.answer_id in doomed)
        self._reviews.drop_where(college_id, lambda r: r.answer_id in doomed)
        for key in [k for k in self._vectors if k[0] == college_id and k[1] in doomed]:
            del self._vectors[key]

    def vectors(
        self, college_id: CollegeId, answer_id: AnswerId, embedder: EngineRef
    ) -> Sequence[SentenceVector]:
        self._log.touch(college_id)
        return list(self._vectors.get((college_id, answer_id, embedder), ()))

    def replace_vectors(
        self,
        college_id: CollegeId,
        answer_id: AnswerId,
        embedder: EngineRef,
        vectors: Sequence[SentenceVector],
    ) -> None:
        self._log.touch(college_id)
        self._vectors[(college_id, answer_id, embedder)] = tuple(
            sorted(vectors, key=lambda v: v.index)
        )


class MemoryResultSheetRepository:
    def __init__(self, log: TenantLog) -> None:
        self._t: _Table[tuple[BookletId, int], ResultSheet] = _Table(log, "result sheet")

    def save(self, college_id: CollegeId, sheet: ResultSheet) -> None:
        expected = len(self.versions(college_id, sheet.booklet_id)) + 1
        if sheet.version != expected:
            raise InvariantError(f"next result sheet version is {expected}, got {sheet.version}")
        self._t.put(college_id, (sheet.booklet_id, sheet.version), sheet)

    def versions(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[ResultSheet]:
        found = [s for s in self._t.values(college_id) if s.booklet_id == booklet_id]
        return sorted(found, key=lambda s: s.version)

    def delete_for_booklet(self, college_id: CollegeId, booklet_id: BookletId) -> None:
        self._t.drop_where(college_id, lambda s: s.booklet_id == booklet_id)
