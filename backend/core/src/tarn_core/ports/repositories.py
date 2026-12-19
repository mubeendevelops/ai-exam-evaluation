"""Repository ports, one per aggregate.

College repositories take ``college_id`` as the first argument of every method and never
return another college's rows; writes of an item from another college raise
``TenantViolationError`` (PostgreSQL RLS enforces the same in P3). Missing rows raise
``NotFoundError``.

The content repository is a college repository too (D165): every method takes the college
first, another college's item is ``NotFoundError`` and saving one is ``TenantViolationError``.
Who may edit is checked by the services, not here."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol
from uuid import UUID

from tarn_core.domain.analytics import (
    AgreementCounts,
    AnalyticsFilter,
    AnalyticsOptions,
    FrozenPaper,
    GroupBy,
    GroupCounts,
    SlotCounts,
    YearMarks,
)
from tarn_core.domain.assignments import AcademicYear, AssignmentCounts
from tarn_core.domain.audit_view import AuditCursor, AuditFilter, AuditRow
from tarn_core.domain.blueprint import (
    BlueprintKind,
    BlueprintPage,
    BlueprintQuery,
    BlueprintSummary,
    ExamBlueprint,
)
from tarn_core.domain.booklet import Answer, Booklet, Page, Region, Segment
from tarn_core.domain.common import EngineRef
from tarn_core.domain.content import (
    Difficulty,
    Glossary,
    KeyFile,
    Question,
    ReferenceAnswer,
    ReferenceDiagram,
    RubricCriterion,
    Subject,
)
from tarn_core.domain.diagram import StudentDiagram
from tarn_core.domain.notifications import Notification, NotificationPage
from tarn_core.domain.overview import (
    ActivityItem,
    AttentionUnit,
    HandedIn,
    QueueDepth,
    SmeCounts,
    SmeProgress,
    StageCounts,
    UnitCounts,
    UnitProgress,
)
from tarn_core.domain.report_request import ReportRequest, ReportRequestState
from tarn_core.domain.reports import Quarter, ReportCounts
from tarn_core.domain.review import Amendment, BookletLock, RegionEdit, ResultSheet, Review
from tarn_core.domain.scoring import AnswerScore, SentenceVector
from tarn_core.domain.search import StudentHit
from tarn_core.domain.student_list import UnitRowQuery, UnitRows
from tarn_core.domain.tenancy import College, Student, SubjectGrant, User
from tarn_core.domain.unit import (
    DelegationRequest,
    FrozenUnit,
    RequestState,
    Unit,
    UnitState,
    UnitSubmission,
    UnitTransfer,
)
from tarn_core.ids import (
    AnswerId,
    BlueprintId,
    BookletId,
    CollegeId,
    DelegationRequestId,
    NotificationId,
    PageId,
    QuestionId,
    ReportRequestId,
    SegmentId,
    StudentId,
    SubjectId,
    UnitId,
    UserId,
)

type ContentItem = (
    Subject
    | Question
    | ReferenceAnswer
    | RubricCriterion
    | Glossary
    | ReferenceDiagram
    | ExamBlueprint
    | KeyFile
)
type QuestionPart = ReferenceAnswer | RubricCriterion | Glossary | ReferenceDiagram | KeyFile


@dataclass(frozen=True, slots=True, kw_only=True)
class QuestionQuery:
    """Filters of the question bank; every filter given must match (case-insensitive).
    ``keyword`` looks in the question text, code, topic and the live reference answers;
    ``code`` is a part of the code (the whole code with ``exact_code``); ``topic`` is the
    topic exactly."""

    keyword: str = ""
    code: str = ""
    exact_code: bool = False
    topic: str = ""
    subject_id: SubjectId | None = None
    difficulty: Difficulty | None = None
    subject_ids: frozenset[SubjectId] | None = None
    """Only these subjects (an SME's entitlements, P24); None = every subject."""


@dataclass(frozen=True, slots=True, kw_only=True)
class QuestionPage:
    items: tuple[Question, ...]
    total: int
    """All matches, not just this page."""


class ContentRepository(Protocol):
    """A college's versioned content. Saving never overwrites: (id, version) is written once."""

    def get[T: ContentItem](
        self, college_id: CollegeId, kind: type[T], item_id: UUID, version: int | None = None
    ) -> T:
        """The given version, or the latest when ``version`` is None."""
        ...

    def versions[T: ContentItem](
        self, college_id: CollegeId, kind: type[T], item_id: UUID
    ) -> Sequence[T]:
        """Every version, oldest first (empty for another college's item)."""
        ...

    def latest[T: ContentItem](self, college_id: CollegeId, kind: type[T]) -> Sequence[T]:
        """The newest version of every item of ``kind`` in the college, in no particular order."""
        ...

    def for_question[T: QuestionPart](
        self, college_id: CollegeId, kind: type[T], question_id: QuestionId
    ) -> Sequence[T]:
        """Latest version of each item of ``kind`` that belongs to the question, leaving out
        items whose latest version is retired."""
        ...

    def search_questions(
        self, college_id: CollegeId, query: QuestionQuery, *, limit: int, offset: int = 0
    ) -> QuestionPage:
        """Latest version of each matching question of the college, ordered by code (then
        id)."""
        ...

    def topics(
        self,
        college_id: CollegeId,
        subject_id: SubjectId | None = None,
        *,
        subject_ids: frozenset[SubjectId] | None = None,
    ) -> Sequence[str]:
        """Distinct non-empty topics of the college's latest question versions, sorted;
        ``subject_ids`` limits them to those subjects (an SME's, P24)."""
        ...

    def key_counts(
        self, college_id: CollegeId, question_ids: Sequence[QuestionId]
    ) -> Mapping[QuestionId, int]:
        """Live reference answers plus key files, per question (0 when none)."""
        ...

    def blueprint_summaries(
        self, college_id: CollegeId, query: BlueprintQuery
    ) -> Sequence[BlueprintSummary]:
        """The newest version of each matching blueprint, without reading its sections, with
        ``used_in`` counted over the newest versions of the college's papers (P33); in no
        particular order."""
        ...

    def target_batches(
        self,
        college_id: CollegeId,
        kind: BlueprintKind,
        *,
        subject_ids: frozenset[SubjectId] | None = None,
    ) -> Sequence[str]:
        """Distinct non-empty target batches of the newest versions of ``kind``, sorted
        ignoring case; ``subject_ids`` None = every subject."""
        ...

    def blueprint_page(
        self, college_id: CollegeId, query: BlueprintQuery, *, limit: int, offset: int = 0
    ) -> BlueprintPage:
        """One page of ``blueprint_summaries`` (P34), most recently saved first (then title
        ignoring case, then id), each with ``created_at`` (version 1's save time), and the
        number of all matches."""
        ...

    def descriptors(
        self,
        college_id: CollegeId,
        kind: BlueprintKind,
        *,
        subject_ids: frozenset[SubjectId] | None = None,
    ) -> Sequence[str]:
        """Distinct non-empty descriptors of the newest versions of ``kind``, sorted ignoring
        case (P34); ``subject_ids`` None = every subject."""
        ...

    def hold_blueprint(
        self, college_id: CollegeId, blueprint_id: BlueprintId, *, exclusive: bool
    ) -> None:
        """Hold the blueprint until the transaction ends (F20, D245): a new version holds it
        exclusively, a booklet pinning a version holds it shared, so a structure change and
        an upload never pass the lock check at the same time. In memory a no-op."""
        ...

    def save(self, college_id: CollegeId, item: ContentItem) -> None:
        """Raises TenantViolationError if the item belongs to another college, InvariantError
        if this (id, version) exists or skips a version."""
        ...

    # --- deletion (P28, D166) -------------------------------------------------------------
    # The rule (no unfrozen unit or booklet uses the item) is checked by
    # ``services.content_deletion`` and again by the database functions behind these calls.

    def question_parts(
        self, college_id: CollegeId, question_id: QuestionId
    ) -> Sequence[QuestionPart]:
        """Every version of every part of the question, retired ones included."""
        ...

    def delete_question(self, college_id: CollegeId, question_id: QuestionId) -> int:
        """Remove every version of the question and of its parts; the number of rows gone."""
        ...

    def delete_blueprint(self, college_id: CollegeId, blueprint_id: BlueprintId) -> int:
        """Remove every version of the blueprint; the number of rows gone."""
        ...


class CollegeRepository(Protocol):
    def get(self, college_id: CollegeId) -> College: ...

    def names(self, college_ids: Sequence[CollegeId]) -> Mapping[CollegeId, str]:
        """Names of colleges, any college's (the public college directory). Unknown ids are
        left out."""
        ...

    def save(self, college: College) -> None: ...


class UserRepository(Protocol):
    def get(self, college_id: CollegeId, user_id: UserId) -> User: ...

    def list(self, college_id: CollegeId) -> Sequence[User]: ...

    def save(self, college_id: CollegeId, user: User) -> None:
        """Insert or update. A second admin or a second governor in the college is refused
        (``InvariantError``; D161, D180)."""
        ...


class EntitlementRepository(Protocol):
    """Which subjects each SME may work on (``sme_subjects``, P24). A college repository."""

    def subjects_of(self, college_id: CollegeId, user_id: UserId) -> frozenset[SubjectId]: ...

    def grants(self, college_id: CollegeId) -> Sequence[SubjectGrant]:
        """Every grant of the college, oldest first."""
        ...

    def grant(self, college_id: CollegeId, grant: SubjectGrant) -> None:
        """Adds the grant; an existing (user, subject) grant is left as it is."""
        ...

    def revoke(self, college_id: CollegeId, user_id: UserId, subject_id: SubjectId) -> None: ...


class UnitRepository(Protocol):
    """Units of work (P26). A college repository."""

    def get(self, college_id: CollegeId, unit_id: UnitId) -> Unit: ...

    def list(
        self,
        college_id: CollegeId,
        *,
        subject_id: SubjectId | None = None,
        owner_id: UserId | None = None,
        state: UnitState | None = None,
    ) -> Sequence[Unit]:
        """Oldest first."""
        ...

    def find(self, college_id: CollegeId, paper_id: BlueprintId, year: str) -> Unit | None:
        """The unit of this paper and year (compared without regard to case), if any."""
        ...

    def count(self, college_id: CollegeId) -> int:
        """Units the college has ever made (codes are numbered from it)."""
        ...

    def save(self, college_id: CollegeId, unit: Unit) -> None:
        """Insert, or update the stored unit when ``unit.version`` is one more than its
        version (``StaleWriteError`` otherwise). A code or (paper, year) already taken is
        ``AlreadyExistsError``."""
        ...

    # --- transfers and the delegation inbox (P27) ------------------------------------------

    def save_transfer(self, college_id: CollegeId, transfer: UnitTransfer) -> None:
        """Insert only."""
        ...

    def transfers(self, college_id: CollegeId, unit_id: UnitId) -> Sequence[UnitTransfer]:
        """Oldest first."""
        ...

    def get_request(
        self, college_id: CollegeId, request_id: DelegationRequestId
    ) -> DelegationRequest: ...

    def requests(
        self,
        college_id: CollegeId,
        *,
        requested_by: UserId | None = None,
        state: RequestState | None = None,
    ) -> Sequence[DelegationRequest]:
        """Oldest first."""
        ...

    def pending_request(
        self, college_id: CollegeId, unit_id: UnitId
    ) -> DelegationRequest | None: ...

    def save_request(self, college_id: CollegeId, request: DelegationRequest) -> None:
        """Insert, or record how a pending request was closed. A second pending request for
        the unit is ``AlreadyExistsError``."""
        ...

    # --- submission, return, freeze (P28) -------------------------------------------------

    def save_submission(self, college_id: CollegeId, submission: UnitSubmission) -> None:
        """Insert (with its unmarked booklets), or record the return of a submission that was
        not returned yet (``StaleWriteError`` otherwise)."""
        ...

    def submissions(self, college_id: CollegeId, unit_id: UnitId) -> Sequence[UnitSubmission]:
        """Oldest first."""
        ...

    def save_frozen(self, college_id: CollegeId, record: FrozenUnit) -> None:
        """Insert only; a second record for the unit is ``AlreadyExistsError``."""
        ...

    def frozen(self, college_id: CollegeId, unit_id: UnitId) -> FrozenUnit | None: ...


class StudentRepository(Protocol):
    """The roster."""

    def get(self, college_id: CollegeId, student_id: StudentId) -> Student: ...

    def list(self, college_id: CollegeId) -> Sequence[Student]: ...

    def find_by_usn(self, college_id: CollegeId, usn: str) -> Student | None: ...

    def search(self, college_id: CollegeId, query: str, limit: int) -> Sequence[Student]:
        """Students whose USN starts with, or whose name contains, ``query`` (any case);
        ordered by name, then USN. An empty query lists the first ``limit``."""
        ...

    def save(self, college_id: CollegeId, student: Student) -> None: ...


class BookletRepository(Protocol):
    """A booklet and what was extracted from it: pages, regions, segments, answers, diagrams."""

    def get(self, college_id: CollegeId, booklet_id: BookletId) -> Booklet: ...

    def list(self, college_id: CollegeId) -> Sequence[Booklet]: ...

    def find_by_hash(self, college_id: CollegeId, file_sha256: str) -> Sequence[Booklet]: ...

    def in_unit(self, college_id: CollegeId, unit_id: UnitId) -> Sequence[Booklet]:
        """The unit's booklets, oldest first."""
        ...

    def unit_rows(self, college_id: CollegeId, unit_id: UnitId, query: UnitRowQuery) -> UnitRows:
        """The SME's student list (P32, D217): the unit's booklets that match ``query``, by the
        student's roll number, one page of them, the tally of each one's answers and how many
        match in all. One query for the store, never one per booklet."""
        ...

    def find_students(
        self, college_id: CollegeId, unit_ids: frozenset[UnitId], text: str, *, limit: int
    ) -> Sequence[StudentHit]:
        """The global search (P37): booklets of ``unit_ids`` only whose student's roll number
        starts with ``text`` (spaces ignored, any case) or whose name contains it (any case),
        by roll number, at most ``limit``. No unit: nothing."""
        ...

    def count_waiting(self, college_id: CollegeId, user_id: UserId) -> int:
        """Booklets this user uploaded that are still queued or being processed."""
        ...

    def pins_blueprint(self, college_id: CollegeId, blueprint_id: BlueprintId) -> bool:
        """Whether any booklet of the college is pinned to a version of this blueprint (the
        structure lock, P34, D222)."""
        ...

    def save(self, college_id: CollegeId, booklet: Booklet) -> None: ...

    def delete(self, college_id: CollegeId, booklet_id: BookletId) -> None:
        """Removes the booklet and everything extracted from it (D14)."""
        ...

    def pages(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[Page]: ...

    def save_page(self, college_id: CollegeId, page: Page) -> None: ...

    def regions(self, college_id: CollegeId, page_id: PageId) -> Sequence[Region]: ...

    def save_region(self, college_id: CollegeId, region: Region) -> None: ...

    def replace_regions(
        self, college_id: CollegeId, page_id: PageId, regions: Sequence[Region]
    ) -> None:
        """Removes the page's regions (with their readings) and stores ``regions`` in this
        order (parents before the cells that point at them)."""
        ...

    def segments(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[Segment]:
        """In written order (``position``)."""
        ...

    def save_segment(self, college_id: CollegeId, segment: Segment) -> None: ...

    def delete_segment(self, college_id: CollegeId, segment_id: SegmentId) -> None:
        """Removes one segment (a re-segmentation or a teacher's merge); its diagrams go with
        it. No error when it is already gone."""
        ...

    def answers(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[Answer]: ...

    def get_answer(self, college_id: CollegeId, answer_id: AnswerId) -> Answer: ...

    def save_answer(self, college_id: CollegeId, answer: Answer) -> None: ...

    def delete_answer(self, college_id: CollegeId, answer_id: AnswerId) -> None:
        """Removes an answer that lost all its segments; its scores and reviews must be
        removed first (``ScoreRepository.delete_for_answers``)."""
        ...

    def diagrams(
        self, college_id: CollegeId, booklet_id: BookletId
    ) -> Sequence[StudentDiagram]: ...

    def save_diagram(self, college_id: CollegeId, diagram: StudentDiagram) -> None: ...

    # --- the review (P15) ---------------------------------------------------------------

    def lock(self, college_id: CollegeId, booklet_id: BookletId) -> BookletLock | None:
        """The booklet's lock, live or expired, or None. A database also locks the booklet's
        row until the transaction ends, so the writes to one booklet run one at a time.
        Raises ``NotFoundError`` for an unknown booklet."""
        ...

    def save_lock(self, college_id: CollegeId, lock: BookletLock) -> None:
        """Insert or replace the booklet's one lock."""
        ...

    def delete_lock(self, college_id: CollegeId, booklet_id: BookletId) -> None:
        """No error when there is none."""
        ...

    def amendments(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[Amendment]:
        """Oldest first."""
        ...

    def save_amendment(self, college_id: CollegeId, amendment: Amendment) -> None:
        """Insert, or record how an open amendment was closed."""
        ...

    def save_region_edit(self, college_id: CollegeId, edit: RegionEdit) -> None:
        """Insert only: the history of a booklet's text corrections."""
        ...

    def region_edits(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[RegionEdit]:
        """Oldest first."""
        ...


class ScoreRepository(Protocol):
    """AI suggestions and teacher reviews; both kept in full history."""

    def save_score(self, college_id: CollegeId, score: AnswerScore) -> None: ...

    def scores(self, college_id: CollegeId, answer_id: AnswerId) -> Sequence[AnswerScore]:
        """Oldest first."""
        ...

    def save_review(self, college_id: CollegeId, review: Review) -> None: ...

    def reviews(self, college_id: CollegeId, answer_id: AnswerId) -> Sequence[Review]:
        """Oldest first."""
        ...

    def delete_for_answers(self, college_id: CollegeId, answer_ids: Sequence[AnswerId]) -> None:
        """Booklet deletion only (D14)."""
        ...

    def vectors(
        self, college_id: CollegeId, answer_id: AnswerId, embedder: EngineRef
    ) -> Sequence[SentenceVector]:
        """The answer's stored sentence vectors from this embedder version, by index."""
        ...

    def replace_vectors(
        self,
        college_id: CollegeId,
        answer_id: AnswerId,
        embedder: EngineRef,
        vectors: Sequence[SentenceVector],
    ) -> None:
        """Replace the answer's vectors from this embedder version (the text changed). A store
        whose vector column has another dimension keeps nothing (the vectors are a cache)."""
        ...


class ResultSheetRepository(Protocol):
    """All versions are kept; earlier versions stay valid (rule 7)."""

    def save(self, college_id: CollegeId, sheet: ResultSheet) -> None:
        """Raises InvariantError unless ``sheet.version`` is the next version for its booklet."""
        ...

    def versions(self, college_id: CollegeId, booklet_id: BookletId) -> Sequence[ResultSheet]: ...

    def delete_for_booklet(self, college_id: CollegeId, booklet_id: BookletId) -> None:
        """Booklet deletion only (D14)."""
        ...


class OverviewRepository(Protocol):
    """The figures behind the admin's dashboard and progress report (P29, D167): counts only,
    computed by the store (SQL aggregates), never a mark, never booklet or student data. A
    college repository. ``today`` is the clock's date (UTC), so "overdue" is the caller's day."""

    def sme_counts(self, college_id: CollegeId) -> SmeCounts:
        """Live SMEs (not removed) by status: suspended, idle (active, no open unit), active."""
        ...

    def unit_counts(self, college_id: CollegeId, today: date) -> UnitCounts: ...

    def booklet_stages(self, college_id: CollegeId) -> StageCounts:
        """Every booklet of the college by stage."""
        ...

    def sme_progress(self, college_id: CollegeId, today: date) -> Sequence[SmeProgress]:
        """One row per live SME, by name; units are grouped by their current owner (D163)."""
        ...

    def unit_progress(self, college_id: CollegeId, today: date) -> Sequence[UnitProgress]:
        """One row per unit, newest first, with its booklets by stage."""
        ...

    def owners_of_open_units(self, college_id: CollegeId) -> frozenset[UserId]:
        """Who owns at least one open unit (everyone else active is idle)."""
        ...

    def activity(self, college_id: CollegeId, limit: int) -> Sequence[ActivityItem]:
        """The latest audited events of ``FEED_ACTIONS``, newest first: action, time, who and
        the unit's code. Nothing of an event's before/after."""
        ...

    def queue_depth(self, college_id: CollegeId) -> QueueDepth:
        """The college's jobs queued and running."""
        ...

    def assignment_counts(
        self, college_id: CollegeId, owner_id: UserId, year: AcademicYear
    ) -> AssignmentCounts:
        """The units ``owner_id`` owns now (P31, D216): all, those due in ``year``, by state,
        and the turnarounds of the submitted and frozen ones (``tarn_core.domain.assignments``:
        from the last transfer to the owner, else creation, to the latest submission). Never
        another SME's units."""
        ...

    def report_counts(
        self,
        college_id: CollegeId,
        owner_id: UserId,
        year: AcademicYear,
        quarters: Sequence[Quarter],
    ) -> ReportCounts:
        """My Reports (P36, D226, D239) over the units ``owner_id`` owns now: turnarounds
        (lifetime, and units due in ``year``), units handed in and on time, per quarter the
        units submitted (latest submission) and booklets approved (first result sheet), the
        open units and the booklets pending in them. Never another SME's units, never a
        mark."""
        ...

    def attention(self, college_id: CollegeId, today: date, limit: int) -> Sequence[AttentionUnit]:
        """The Governor's "Needs your attention" list (P39, D261): submitted units, the oldest
        latest submission first, then open units due before ``today``, the soonest due first
        (ties by code); at most ``limit`` of each kind."""
        ...

    def handed_in_by_owner(self, college_id: CollegeId) -> Mapping[UserId, HandedIn]:
        """The Governor's SME Workload (P41, D268): per current owner (D163) the submitted and
        frozen units, those handed in, on time (D240: the latest submission's UTC date on or
        before the due date) and their turnarounds (``assignments.turnaround``). Owners with
        none of these are left out. Never a mark."""
        ...


class AnalyticsRepository(Protocol):
    """The Governor's figures from frozen records only (Stage H, D249): final marks, unchanged
    by later edits and alive after content deletion. A college repository; the store counts
    and sums (SQL aggregates), the core divides and rounds (``tarn_core.domain.analytics``).
    P41 adds the groups (trends are the year grouping), question analysis and agreement."""

    def year_marks(self, college_id: CollegeId, year: AcademicYear, pass_percent: int) -> YearMarks:
        """Over the units frozen in ``year`` (``frozen_at``'s UTC date, D261): how many, their
        approved booklets with marks to give (count, the sum of their percentages, how many
        pass at ``pass_percent`` by ``analytics.passes``) and their unmarked booklets. Open and
        submitted units never count."""
        ...

    def options(self, college_id: CollegeId) -> AnalyticsOptions:
        """The years, subjects and exam codes found in the college's frozen records (any
        order; the service sorts)."""
        ...

    def groups(
        self, college_id: CollegeId, by: GroupBy, where: AnalyticsFilter, pass_percent: int
    ) -> Sequence[GroupCounts]:
        """Frozen booklets kept by ``where``, grouped ``by`` subject, paper or year (D265): every
        booklet, the marked ones (approved, with marks to give) with their percentages summed,
        median, lowest, highest, how many pass (``passes``) and the 10-point bands (``band``),
        and the unmarked ones. Groups in any order (the service sorts)."""
        ...

    def paper_versions(self, college_id: CollegeId, paper_id: BlueprintId) -> Sequence[FrozenPaper]:
        """Each version of the paper some frozen booklet pins, newest version first, as the most
        recent freeze holds it (the paper may be deleted since, D203). Empty when none."""
        ...

    def question_counts(
        self, college_id: CollegeId, paper_id: BlueprintId, version: int
    ) -> Sequence[SlotCounts]:
        """Per answer slot of that paper version, over the marked booklets that pin it: answers
        with an SME mark and marks to give, their percentages summed, zeros, and the answers
        that also had an AI mark and those the SME changed. Any order."""
        ...

    def agreement(self, college_id: CollegeId, where: AnalyticsFilter) -> Sequence[AgreementCounts]:
        """Per subject, over the answers of marked booklets kept by ``where`` that had an AI and
        an SME mark and marks to give: how many, |AI - SME| as a percent of max summed, and
        how many differ. Never per SME (D249). Any order."""
        ...


class AuditLog(Protocol):
    """The Governor's read of the college's audit events (Stage H, P42; D254). A college
    repository. Rows come out as ``AuditRow``: there is no before/after in them and no adapter
    reads those columns whole (D210)."""

    def page(
        self,
        college_id: CollegeId,
        where: AuditFilter,
        *,
        before: AuditCursor | None,
        limit: int,
    ) -> Sequence[AuditRow]:
        """The events kept by ``where``, newest first by (time, id), at most ``limit``, those
        strictly before the cursor when there is one (keyset paging: equal times are ordered
        by id, so no row repeats or is skipped). Each row has the actor's name and role (or
        system / Tarn operator), the code of the event's unit (its own unit id, or its
        booklet's unit) and, for content events, the code of the question, paper or subject
        (None once the item is deleted)."""
        ...


class NotificationRepository(Protocol):
    """In-app notices for SMEs (P37, D227). A college repository; every read and write is for
    one user, and another user's notice is not found."""

    def add(self, college_id: CollegeId, notification: Notification) -> bool:
        """Insert. A due notice (``DUE_KINDS``) whose (unit, kind, day) is stored already is
        left out and False is returned (the sweep's rerun adds nothing)."""
        ...

    def page(
        self, college_id: CollegeId, user_id: UserId, *, limit: int, offset: int = 0
    ) -> NotificationPage:
        """The user's notices, newest first (then id), with the total and unread counts."""
        ...

    def unread(self, college_id: CollegeId, user_id: UserId) -> int: ...

    def mark_read(
        self, college_id: CollegeId, user_id: UserId, notification_id: NotificationId, at: datetime
    ) -> Notification:
        """Sets ``read_at`` once (a read notice keeps its time). Another user's or college's
        notice: ``NotFoundError``."""
        ...

    def mark_all_read(self, college_id: CollegeId, user_id: UserId, at: datetime) -> int:
        """Marks every unread notice of the user read; how many were."""
        ...


class ReportRequestRepository(Protocol):
    """The Governor's report requests (P43, D255). A college repository; another college's
    request is not found."""

    def get(self, college_id: CollegeId, request_id: ReportRequestId) -> ReportRequest: ...

    def list(
        self, college_id: CollegeId, *, state: ReportRequestState | None = None
    ) -> Sequence[ReportRequest]:
        """Oldest first."""
        ...

    def count(self, college_id: CollegeId, state: ReportRequestState) -> int: ...

    def save(self, college_id: CollegeId, request: ReportRequest) -> None:
        """Insert a new request (version 1), or record how a waiting one was answered or
        withdrawn: ``request.version`` must be one more than the stored version and the stored
        request still waiting (``StaleWriteError`` otherwise)."""
        ...
