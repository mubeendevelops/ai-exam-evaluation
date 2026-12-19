"""Scored booklets and the review services wired to the in-memory adapters (P15 tests). The
re-scorer is the scorer itself, so new suggestions arrive at once. All text is synthetic."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from tarn_core.domain.blueprint import ExamBlueprint
from tarn_core.domain.booklet import Booklet, BookletStatus
from tarn_core.ports.rendering import SheetRenderer
from tarn_core.services.diagrams.service import Rescorer
from tarn_core.services.scoring import BookletScorer, ScoringPolicy, ScoringService
from tarn_core.services.segmentation.resegment import BookletResegmenter
from tarn_core.services.segmentation.similarity import TrigramEmbedder
from tarn_core.services.workflow import (
    BookletGuard,
    LockPolicy,
    RescoreRequests,
    ResegmentRequests,
    ReviewService,
    SegmentEdits,
    StudentGraphEdits,
    TextEditor,
)
from tarn_core.services.workflow.sheets import SheetBuilder, SheetPublisher
from tarn_core.services.workflow.truth import CorrectionTruth
from tarn_core.testing.builders import Backend, CollegeFixture, make_services, unit_for
from tarn_core.testing.scoring import Line, written_answer
from tarn_core.testing.sheets import FakeSheetRenderer

POLICY = ScoringPolicy(half=0.25, full=0.45, relevance_min=0.0, relevance_soft=0.0)
GOOD = ["alpha and beta.", "The idea follows from alpha and beta."]
"""Full marks on ``add_rubric``."""
HALF = ["alpha only."]


def booklet_scorer(mem: Backend) -> BookletScorer:
    return BookletScorer(
        booklets=mem.booklets,
        scoring=ScoringService.standard(
            booklets=mem.booklets,
            scores=mem.scores,
            content=mem.content,
            runtime=mem.runtime,
            embedder=TrigramEmbedder(),
            policy=POLICY,
        ),
        runtime=mem.runtime,
    )


def sheet_publisher(mem: Backend, renderer: SheetRenderer) -> SheetPublisher:
    return SheetPublisher(
        builder=SheetBuilder(
            booklets=mem.booklets,
            scores=mem.scores,
            content=mem.content,
            colleges=mem.colleges,
            students=mem.students,
            users=mem.users,
            blobs=mem.blobs,
        ),
        renderer=renderer,
        blobs=mem.blobs,
    )


@dataclass(frozen=True, slots=True)
class Workflow:
    guard: BookletGuard
    rescore: RescoreRequests
    review: ReviewService
    text: TextEditor
    segments: SegmentEdits
    graphs: StudentGraphEdits
    resegment: ResegmentRequests
    resegmenter: BookletResegmenter
    """What the worker's ``booklet.resegment`` job runs."""
    renderer: FakeSheetRenderer
    """Draws the result sheets ``review`` issues; keeps what it drew."""


def workflow(
    mem: Backend, *, policy: LockPolicy | None = None, rescorer: Rescorer | None = None
) -> Workflow:
    rt = mem.runtime
    guard = BookletGuard(
        booklets=mem.booklets, users=mem.users, units=mem.units, runtime=rt, policy=policy
    )
    rescore = RescoreRequests(
        booklets=mem.booklets, runtime=rt, rescorer=rescorer or booklet_scorer(mem)
    )
    renderer = FakeSheetRenderer()
    return Workflow(
        renderer=renderer,
        guard=guard,
        rescore=rescore,
        review=ReviewService(
            booklets=mem.booklets,
            scores=mem.scores,
            content=mem.content,
            sheets=mem.sheets,
            users=mem.users,
            runtime=rt,
            guard=guard,
            rescore=rescore,
            publisher=sheet_publisher(mem, renderer),
        ),
        text=TextEditor(
            booklets=mem.booklets,
            runtime=rt,
            guard=guard,
            rescore=rescore,
            truth=CorrectionTruth(booklets=mem.booklets, blobs=mem.blobs),
        ),
        segments=SegmentEdits(
            booklets=mem.booklets,
            scores=mem.scores,
            content=mem.content,
            runtime=rt,
            guard=guard,
            rescore=rescore,
        ),
        graphs=StudentGraphEdits(booklets=mem.booklets, runtime=rt, guard=guard, rescore=rescore),
        resegment=ResegmentRequests(booklets=mem.booklets, guard=guard, jobs=mem.jobs),
        resegmenter=BookletResegmenter(
            booklets=mem.booklets,
            scores=mem.scores,
            content=mem.content,
            embedder=TrigramEmbedder(),
            runtime=rt,
            rescore=rescore,
        ),
    )


def scored_booklet(
    mem: Backend,
    college: CollegeFixture,
    blueprint: ExamBlueprint,
    answers: Mapping[str, Sequence[str | Line]],
    *,
    student: int = 0,
) -> Booklet:
    """A booklet of the college's first student (or ``student``) with these answers, scored
    (``scored``)."""
    booklet = (
        make_services(mem)
        .booklets.register(
            college.id,
            college.teacher.id,
            student_id=college.students[student].id,
            unit_id=unit_for(mem, college.id, blueprint.id),
            file_sha256=f"{mem.ids.new().int:064x}"[-64:],
        )
        .booklet
    )
    # The machine stages are other tests' business: jump to segmented.
    segmented = replace(booklet, status=BookletStatus.SEGMENTED, version=booklet.version + 1)
    mem.booklets.save(college.id, segmented)
    for label, lines in answers.items():
        written_answer(mem, segmented, label, lines)
    booklet_scorer(mem).step(college.id, booklet.id)
    return mem.booklets.get(college.id, booklet.id)
