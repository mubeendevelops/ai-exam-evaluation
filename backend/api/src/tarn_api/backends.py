"""What a request needs from the outside world, and the per-request unit of work.

``Backends`` opens the two kinds of session: the identity store (credentials) and one
college's repositories (profiles, roster, audit). Production uses PostgreSQL for both, as the
roles ``tarn_auth`` and ``tarn_app``; API tests use the in-memory adapters.

``Unit`` is one request's work: both sessions, the services built on them, and a mailer that
sends only after both sessions have committed."""

from collections.abc import Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Protocol

from tarn_adapters.auth.mail import DeferredMailer
from tarn_adapters.auth.secrets import SIGNING_KEY, secret_source
from tarn_adapters.auth.wiring import auth_kit
from tarn_adapters.blob.wiring import build_blob_store
from tarn_adapters.config import Settings
from tarn_adapters.identity.database import IdentityDatabase
from tarn_adapters.postgres.database import PostgresDatabase
from tarn_adapters.postgres.jobs import JobSettings
from tarn_adapters.runtime import SystemClock, UuidGenerator
from tarn_adapters.sheets import PyMuPdfPaperRenderer, PyMuPdfSheetRenderer
from tarn_core.domain.tenancy import User
from tarn_core.ids import BookletId, CollegeId
from tarn_core.ports.identity import IdentityStore
from tarn_core.ports.jobs import JobQueue
from tarn_core.ports.rendering import PaperRenderer, SheetRenderer
from tarn_core.ports.repositories import (
    AnalyticsRepository,
    AuditLog,
    BookletRepository,
    CollegeRepository,
    ContentRepository,
    EntitlementRepository,
    NotificationRepository,
    OverviewRepository,
    ReportRequestRepository,
    ResultSheetRepository,
    ScoreRepository,
    StudentRepository,
    UnitRepository,
    UserRepository,
)
from tarn_core.ports.runtime import Clock, IdGenerator
from tarn_core.ports.storage import BlobStore
from tarn_core.services._support import Runtime
from tarn_core.services.access import AccessService, Reach, reach_of
from tarn_core.services.analytics import AnalyticsService
from tarn_core.services.audit_log import AuditLogService
from tarn_core.services.auth import AccountService, AuthKit, AuthService
from tarn_core.services.blueprints import BlueprintService
from tarn_core.services.booklets import BookletService
from tarn_core.services.content_deletion import ContentDeletion
from tarn_core.services.delegation import DelegationService
from tarn_core.services.diagrams.jobs import QueuedRescore
from tarn_core.services.diagrams.service import ReferenceDiagrams
from tarn_core.services.entitlements import EntitlementService
from tarn_core.services.evaluated import EvaluatedBooklets
from tarn_core.services.governor import GovernorService
from tarn_core.services.notifications import NotificationService
from tarn_core.services.overview import OverviewService
from tarn_core.services.paper_sheet import PaperSheets
from tarn_core.services.pipeline import PageDecisions
from tarn_core.services.question_bank import QuestionBankService
from tarn_core.services.question_usage import QuestionUsageService
from tarn_core.services.registration import RegistrationService
from tarn_core.services.report_requests import ReportRequestService
from tarn_core.services.roster import RosterService
from tarn_core.services.search import SearchService
from tarn_core.services.subjects import SubjectService
from tarn_core.services.transfers import TransferService
from tarn_core.services.unit_flow import UnitFlowService
from tarn_core.services.unit_marks import UnitMarksService
from tarn_core.services.unit_upload import UnitUploadService
from tarn_core.services.units import UnitService
from tarn_core.services.uploads import UploadLimits, UploadService
from tarn_core.services.workflow import (
    BookletGuard,
    CorrectionTruth,
    LockPolicy,
    RescoreRequests,
    ResegmentRequests,
    ReviewService,
    SegmentEdits,
    SheetBuilder,
    SheetPublisher,
    StudentGraphEdits,
    TextEditor,
)


class CollegeScope(Protocol):
    """The college-zone adapters of one transaction bound to one college."""

    @property
    def colleges(self) -> CollegeRepository: ...

    @property
    def users(self) -> UserRepository: ...

    @property
    def students(self) -> StudentRepository: ...

    @property
    def content(self) -> ContentRepository: ...

    @property
    def entitlements(self) -> EntitlementRepository: ...

    @property
    def units(self) -> UnitRepository: ...

    @property
    def overview(self) -> OverviewRepository: ...

    @property
    def analytics(self) -> AnalyticsRepository: ...

    @property
    def audit_log(self) -> AuditLog: ...

    @property
    def booklets(self) -> BookletRepository: ...

    @property
    def scores(self) -> ScoreRepository: ...

    @property
    def sheets(self) -> ResultSheetRepository: ...

    @property
    def jobs(self) -> JobQueue: ...

    @property
    def notifications(self) -> NotificationRepository: ...

    @property
    def report_requests(self) -> ReportRequestRepository: ...

    @property
    def blobs(self) -> BlobStore: ...

    @property
    def runtime(self) -> Runtime: ...


class Backends(Protocol):
    kit: AuthKit
    clock: Clock
    ids: IdGenerator
    signing_key: bytes
    secure_cookies: bool
    access_token_minutes: int
    upload_limits: UploadLimits
    lock_minutes: float
    sheet_renderer: SheetRenderer
    paper_renderer: PaperRenderer

    def identity(self) -> AbstractContextManager[IdentityStore]: ...

    def college(self, college_id: CollegeId) -> AbstractContextManager[CollegeScope]: ...


@dataclass
class Unit:
    identity: IdentityStore
    scope: CollegeScope
    kit: AuthKit
    limits: UploadLimits
    renderer: SheetRenderer
    paper_renderer: PaperRenderer
    lock_minutes: float = 15.0

    @property
    def auth(self) -> AuthService:
        return AuthService(
            identity=self.identity, users=self.scope.users, kit=self.kit, runtime=self.scope.runtime
        )

    @property
    def accounts(self) -> AccountService:
        return AccountService(
            identity=self.identity,
            users=self.scope.users,
            entitlements=self.scope.entitlements,
            kit=self.kit,
            runtime=self.scope.runtime,
            units=self.scope.units,
        )

    @property
    def entitlements(self) -> EntitlementService:
        return EntitlementService(
            entitlements=self.scope.entitlements,
            users=self.scope.users,
            content=self.scope.content,
            units=self.scope.units,
            runtime=self.scope.runtime,
        )

    @property
    def transfers(self) -> TransferService:
        return TransferService(
            units=self.scope.units,
            users=self.scope.users,
            entitlements=self.scope.entitlements,
            entitlement_service=self.entitlements,
            content=self.scope.content,
            booklets=self.scope.booklets,
            mailer=self.kit.mailer,
            runtime=self.scope.runtime,
            notifications=self.scope.notifications,
        )

    @property
    def overview(self) -> OverviewService:
        return OverviewService(
            overview=self.scope.overview,
            users=self.scope.users,
            content=self.scope.content,
            blobs=self.scope.blobs,
            runtime=self.scope.runtime,
        )

    @property
    def analytics(self) -> AnalyticsService:
        return AnalyticsService(
            analytics=self.scope.analytics,
            colleges=self.scope.colleges,
            users=self.scope.users,
            runtime=self.scope.runtime,
        )

    @property
    def audit_log(self) -> AuditLogService:
        return AuditLogService(audit_log=self.scope.audit_log, users=self.scope.users)

    @property
    def governor(self) -> GovernorService:
        return GovernorService(
            overview=self.scope.overview,
            analytics=self.scope.analytics,
            colleges=self.scope.colleges,
            users=self.scope.users,
            content=self.scope.content,
            runtime=self.scope.runtime,
            report_requests=self.scope.report_requests,
        )

    @property
    def report_requests(self) -> ReportRequestService:
        return ReportRequestService(
            requests=self.scope.report_requests,
            users=self.scope.users,
            notifications=self.scope.notifications,
            mailer=self.kit.mailer,
            runtime=self.scope.runtime,
        )

    @property
    def unit_flow(self) -> UnitFlowService:
        return UnitFlowService(
            units=self.scope.units,
            users=self.scope.users,
            booklets=self.scope.booklets,
            scores=self.scope.scores,
            sheets=self.scope.sheets,
            content=self.scope.content,
            mailer=self.kit.mailer,
            runtime=self.scope.runtime,
            notifications=self.scope.notifications,
        )

    @property
    def unit_marks(self) -> UnitMarksService:
        return UnitMarksService(
            units=self.scope.units,
            users=self.scope.users,
            students=self.scope.students,
            colleges=self.scope.colleges,
            booklets=self.scope.booklets,
            sheets=self.scope.sheets,
            blobs=self.scope.blobs,
            flow=self.unit_flow,
        )

    @property
    def content_deletion(self) -> ContentDeletion:
        return ContentDeletion(
            content=self.scope.content,
            units=self.scope.units,
            booklets=self.scope.booklets,
            scores=self.scope.scores,
            users=self.scope.users,
            entitlements=self.scope.entitlements,
            blobs=self.scope.blobs,
            runtime=self.scope.runtime,
        )

    @property
    def question_usage(self) -> QuestionUsageService:
        return QuestionUsageService(
            content=self.scope.content,
            units=self.scope.units,
            users=self.scope.users,
            entitlements=self.scope.entitlements,
        )

    @property
    def delegation(self) -> DelegationService:
        return DelegationService(
            units=self.scope.units,
            users=self.scope.users,
            entitlements=self.scope.entitlements,
            runtime=self.scope.runtime,
            notifications=self.scope.notifications,
        )

    @property
    def notifications(self) -> NotificationService:
        return NotificationService(
            notifications=self.scope.notifications,
            users=self.scope.users,
            runtime=self.scope.runtime,
        )

    @property
    def search(self) -> SearchService:
        return SearchService(
            users=self.scope.users,
            entitlements=self.scope.entitlements,
            units=self.scope.units,
            content=self.scope.content,
            booklets=self.scope.booklets,
        )

    @property
    def access(self) -> AccessService:
        return AccessService(
            users=self.scope.users,
            entitlements=self.scope.entitlements,
            content=self.scope.content,
            booklets=self.scope.booklets,
            units=self.scope.units,
        )

    def reach(self, user: User) -> Reach:
        """The subjects ``user``'s work is limited to (D178) and, for booklets, the units an
        SME owns (P26)."""
        return reach_of(user, self.scope.entitlements, self.scope.units)

    @property
    def registration(self) -> RegistrationService:
        return RegistrationService(
            identity=self.identity,
            users=self.scope.users,
            colleges=self.scope.colleges,
            kit=self.kit,
            runtime=self.scope.runtime,
        )

    @property
    def roster(self) -> RosterService:
        return RosterService(
            students=self.scope.students, users=self.scope.users, runtime=self.scope.runtime
        )

    @property
    def subjects(self) -> SubjectService:
        return SubjectService(
            content=self.scope.content,
            users=self.scope.users,
            entitlements=self.scope.entitlements,
            runtime=self.scope.runtime,
        )

    @property
    def bank(self) -> QuestionBankService:
        return QuestionBankService(
            content=self.scope.content,
            users=self.scope.users,
            entitlements=self.scope.entitlements,
            blobs=self.scope.blobs,
            runtime=self.scope.runtime,
        )

    @property
    def paper_sheets(self) -> PaperSheets:
        return PaperSheets(
            content=self.scope.content, colleges=self.scope.colleges, renderer=self.paper_renderer
        )

    @property
    def blueprints(self) -> BlueprintService:
        return BlueprintService(
            content=self.scope.content,
            users=self.scope.users,
            entitlements=self.scope.entitlements,
            runtime=self.scope.runtime,
            units=self.scope.units,
            booklets=self.scope.booklets,
        )

    @property
    def booklet_service(self) -> BookletService:
        return BookletService(
            booklets=self.scope.booklets,
            students=self.scope.students,
            users=self.scope.users,
            content=self.scope.content,
            scores=self.scope.scores,
            sheets=self.scope.sheets,
            blobs=self.scope.blobs,
            runtime=self.scope.runtime,
            units=self.scope.units,
        )

    @property
    def units(self) -> UnitService:
        return UnitService(
            units=self.scope.units,
            users=self.scope.users,
            entitlements=self.scope.entitlements,
            content=self.scope.content,
            booklets=self.scope.booklets,
            mailer=self.kit.mailer,
            runtime=self.scope.runtime,
            notifications=self.scope.notifications,
        )

    @property
    def unit_uploads(self) -> UnitUploadService:
        return UnitUploadService(
            uploads=self.uploads,
            booklet_service=self.booklet_service,
            units=self.scope.units,
            booklets=self.scope.booklets,
            students=self.scope.students,
            users=self.scope.users,
            runtime=self.scope.runtime,
            limits=self.limits,
        )

    @property
    def uploads(self) -> UploadService:
        return UploadService(
            booklets=self.booklet_service,
            repository=self.scope.booklets,
            blobs=self.scope.blobs,
            jobs=self.scope.jobs,
            runtime=self.scope.runtime,
            limits=self.limits,
        )

    @property
    def reference_diagrams(self) -> ReferenceDiagrams:
        """Edits only: the API loads no recognizer (recognition is the worker's job)."""
        return ReferenceDiagrams(
            content=self.scope.content,
            users=self.scope.users,
            entitlements=self.scope.entitlements,
            blobs=self.scope.blobs,
            runtime=self.scope.runtime,
            recognizers={},
            labels=None,
            glossary=self.bank,
        )

    def student_diagrams(self, booklet_id: BookletId) -> StudentGraphEdits:
        """A corrected drawing's answer is re-scored by the worker (``answers.rescore``)."""
        return StudentGraphEdits(
            booklets=self.scope.booklets,
            runtime=self.scope.runtime,
            guard=self.guard,
            rescore=self.rescore(booklet_id),
        )

    # --- the review (P15) ---------------------------------------------------------------

    @property
    def guard(self) -> BookletGuard:
        return BookletGuard(
            booklets=self.scope.booklets,
            users=self.scope.users,
            units=self.scope.units,
            runtime=self.scope.runtime,
            policy=LockPolicy(timeout=timedelta(minutes=self.lock_minutes)),
        )

    def rescore(self, booklet_id: BookletId) -> RescoreRequests:
        """New suggestions come from the worker (``answers.rescore``): the API loads no
        models."""
        return RescoreRequests(
            booklets=self.scope.booklets,
            runtime=self.scope.runtime,
            rescorer=QueuedRescore(self.scope.jobs, booklet_id),
        )

    def review(self, booklet_id: BookletId) -> ReviewService:
        return ReviewService(
            booklets=self.scope.booklets,
            scores=self.scope.scores,
            content=self.scope.content,
            sheets=self.scope.sheets,
            users=self.scope.users,
            runtime=self.scope.runtime,
            guard=self.guard,
            rescore=self.rescore(booklet_id),
            publisher=self.sheet_publisher,
        )

    @property
    def sheet_publisher(self) -> SheetPublisher:
        """Result sheet PDFs are drawn and stored when a sheet is issued (P18)."""
        return SheetPublisher(
            builder=SheetBuilder(
                booklets=self.scope.booklets,
                scores=self.scope.scores,
                content=self.scope.content,
                colleges=self.scope.colleges,
                students=self.scope.students,
                users=self.scope.users,
                blobs=self.scope.blobs,
            ),
            renderer=self.renderer,
            blobs=self.scope.blobs,
        )

    @property
    def evaluated(self) -> EvaluatedBooklets:
        return EvaluatedBooklets(
            booklets=self.scope.booklets,
            students=self.scope.students,
            content=self.scope.content,
            sheets=self.scope.sheets,
            blobs=self.scope.blobs,
            units=self.scope.units,
        )

    def text_editor(self, booklet_id: BookletId) -> TextEditor:
        """Every text correction is also kept as OCR ground truth in the booklet's folder
        (P16)."""
        return TextEditor(
            booklets=self.scope.booklets,
            runtime=self.scope.runtime,
            guard=self.guard,
            rescore=self.rescore(booklet_id),
            truth=CorrectionTruth(booklets=self.scope.booklets, blobs=self.scope.blobs),
        )

    def resegment(self) -> ResegmentRequests:
        return ResegmentRequests(
            booklets=self.scope.booklets, guard=self.guard, jobs=self.scope.jobs
        )

    def segment_edits(self, booklet_id: BookletId) -> SegmentEdits:
        return SegmentEdits(
            booklets=self.scope.booklets,
            scores=self.scope.scores,
            content=self.scope.content,
            runtime=self.scope.runtime,
            guard=self.guard,
            rescore=self.rescore(booklet_id),
        )

    @property
    def page_decisions(self) -> PageDecisions:
        return PageDecisions(
            booklets=self.scope.booklets,
            units=self.scope.units,
            runtime=self.scope.runtime,
            jobs=self.scope.jobs,
        )


@contextmanager
def unit_of_work(backends: Backends, college_id: CollegeId) -> Iterator[Unit]:
    """Both sessions for one college. The college session commits first, then the identity
    session; mail goes out only after both. Any exception rolls both back and sends nothing."""
    mailer = DeferredMailer(backends.kit.mailer)
    with backends.identity() as identity, backends.college(college_id) as scope:
        yield Unit(
            identity=identity,
            scope=scope,
            kit=replace(backends.kit, mailer=mailer),
            limits=backends.upload_limits,
            renderer=backends.sheet_renderer,
            paper_renderer=backends.paper_renderer,
            lock_minutes=backends.lock_minutes,
        )
    mailer.flush()


class PostgresBackends:
    """``tarn_app`` on the application database, ``tarn_auth`` on the identity database."""

    def __init__(self, settings: Settings) -> None:
        secrets = secret_source(settings)
        self.kit = auth_kit(settings, secrets=secrets)
        self.clock: Clock = SystemClock()
        self.ids: IdGenerator = UuidGenerator()
        self.signing_key = secrets.get(SIGNING_KEY)
        if len(self.signing_key) < 32:
            raise ValueError("the token signing key must be at least 32 bytes (HS256)")
        self.secure_cookies = settings.env == "production"
        self.access_token_minutes = settings.access_token_minutes
        self.upload_limits = UploadLimits(
            max_waiting=settings.max_queued_booklets_per_teacher,
            max_total_bytes=settings.upload_max_bytes,
            max_files=settings.upload_max_pages,
            max_batch_files=settings.upload_max_files,
        )
        self.lock_minutes = settings.booklet_lock_minutes
        self.sheet_renderer: SheetRenderer = PyMuPdfSheetRenderer()
        self.paper_renderer: PaperRenderer = PyMuPdfPaperRenderer()
        self._app = PostgresDatabase(
            settings.app_database_url,
            job_settings=JobSettings(
                max_attempts=settings.job_max_attempts,
                lease_seconds=settings.job_lease_seconds,
                backoff_seconds=settings.job_backoff_seconds,
            ),
        )
        self._identity = IdentityDatabase(settings.identity_app_database_url)
        # The client connects on first use, so building the app needs no object store.
        self._blobs = build_blob_store(settings)

    def identity(self) -> AbstractContextManager[IdentityStore]:
        return self._identity.session()

    def college(self, college_id: CollegeId) -> AbstractContextManager[CollegeScope]:
        return self._app.session(college_id, ids=self.ids, clock=self.clock, blobs=self._blobs)

    def dispose(self) -> None:
        self._app.dispose()
        self._identity.dispose()
