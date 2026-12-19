"""In-memory backends for API tests: the whole API without a database. Tests only."""

from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from typing import Any

from tarn_adapters.sheets import PyMuPdfPaperRenderer, PyMuPdfSheetRenderer
from tarn_api.backends import CollegeScope
from tarn_core.ids import CollegeId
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
from tarn_core.services.auth import AuthKit
from tarn_core.services.blob_scope import scoped_blobs
from tarn_core.services.uploads import UploadLimits
from tarn_core.testing import InMemory


@dataclass
class MemoryScope:
    """The in-memory adapters seen from one college: the blob store is bound to it, as in
    ``PostgresSession`` (the repositories check ``college_id`` themselves)."""

    mem: InMemory
    college_id: CollegeId

    @property
    def colleges(self) -> CollegeRepository:
        return self.mem.colleges

    @property
    def users(self) -> UserRepository:
        return self.mem.users

    @property
    def students(self) -> StudentRepository:
        return self.mem.students

    @property
    def content(self) -> ContentRepository:
        return self.mem.content

    @property
    def entitlements(self) -> EntitlementRepository:
        return self.mem.entitlements

    @property
    def units(self) -> UnitRepository:
        return self.mem.units

    @property
    def overview(self) -> OverviewRepository:
        return self.mem.overview

    @property
    def analytics(self) -> AnalyticsRepository:
        return self.mem.analytics

    @property
    def audit_log(self) -> AuditLog:
        return self.mem.audit_log

    @property
    def booklets(self) -> BookletRepository:
        return self.mem.booklets

    @property
    def scores(self) -> ScoreRepository:
        return self.mem.scores

    @property
    def sheets(self) -> ResultSheetRepository:
        return self.mem.sheets

    @property
    def jobs(self) -> JobQueue:
        return self.mem.jobs

    @property
    def notifications(self) -> NotificationRepository:
        return self.mem.notifications

    @property
    def report_requests(self) -> ReportRequestRepository:
        return self.mem.report_requests

    @property
    def blobs(self) -> BlobStore:
        return scoped_blobs(self.mem.blobs, self.college_id)

    @property
    def runtime(self) -> Runtime:
        return self.mem.runtime


@dataclass
class MemoryBackends:
    mem: InMemory = field(default_factory=InMemory)
    signing_key: bytes = b"api-test-signing-key-0123456789abcdef"
    secure_cookies: bool = False
    access_token_minutes: int = 15
    upload_limits: UploadLimits = field(default_factory=UploadLimits)
    lock_minutes: float = 15.0
    sheet_renderer: SheetRenderer = field(default_factory=PyMuPdfSheetRenderer)
    """The real PDF renderer: API tests read the sheets they download."""
    paper_renderer: PaperRenderer = field(default_factory=PyMuPdfPaperRenderer)

    def __post_init__(self) -> None:
        self.kit: AuthKit = self.mem.auth_kit
        self.clock: Clock = self.mem.clock  # advance it through ``mem.clock``
        self.ids: IdGenerator = self.mem.ids

    def identity(self) -> AbstractContextManager[IdentityStore]:
        return nullcontext(self.mem.identity)

    def college(self, college_id: CollegeId) -> AbstractContextManager[CollegeScope]:
        return nullcontext(MemoryScope(self.mem, college_id))


def upload_for_paper(
    client: Any,
    admin: dict[str, str],
    paper_id: str,
    usn: str,
    pdf: bytes,
) -> Any:
    """Tests only. The admin uploads one student's PDF (named by the roll number) into the
    college's unit of ``paper_id`` (the seed has one per demo paper, P26). Returns the response
    of ``POST /units/{id}/booklets``."""
    units = client.get("/api/v1/units", headers=admin).json()
    unit = next(u for u in units if u["paper"]["id"] == str(paper_id))
    return client.post(
        f"/api/v1/units/{unit['id']}/booklets",
        headers=admin,
        files=[("files", (f"{usn}.pdf", pdf, "application/pdf"))],
    )


def queued_booklet(response: Any) -> str:
    """The booklet id of a one-file unit upload that was queued."""
    if response.status_code != 200:
        raise AssertionError(response.text)
    (result,) = response.json()["files"]
    if result["outcome"] != "queued":
        raise AssertionError(result)
    return str(result["booklet_id"])
