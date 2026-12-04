"""In-memory adapters for every port, for tests only. Never wire these into production."""

from dataclasses import dataclass, field

from tarn_core.services._support import Runtime
from tarn_core.services.auth import AuthKit, AuthSettings
from tarn_core.testing.fake_engines import (
    FakePageTransform,
    FixedCreditScorer,
    HashEmbedder,
    MemoryCalibrationStore,
    MemoryScoringCalibrationStore,
    PageOcrEngine,
    ScriptedDiagramRecognizer,
    ScriptedLayoutDetector,
    ScriptedOcrEngine,
    SetWordList,
)
from tarn_core.testing.fake_pages import FakePageCleaner, FakePageSplitter, fake_image, fake_pdf
from tarn_core.testing.memory_analytics import MemoryAnalyticsRepository
from tarn_core.testing.memory_audit_log import MemoryAuditLog
from tarn_core.testing.memory_identity import (
    CountingRandom,
    FakeCipher,
    FakeHasher,
    FakeKeyManager,
    MemoryIdentityStore,
    MemoryMailer,
    SetPasswords,
)
from tarn_core.testing.memory_notifications import MemoryNotificationRepository
from tarn_core.testing.memory_overview import MemoryOverviewRepository
from tarn_core.testing.memory_report_requests import MemoryReportRequestRepository
from tarn_core.testing.memory_repositories import (
    MemoryBookletRepository,
    MemoryCollegeRepository,
    MemoryContentRepository,
    MemoryEntitlementRepository,
    MemoryResultSheetRepository,
    MemoryScoreRepository,
    MemoryStudentRepository,
    MemoryUnitRepository,
    MemoryUserRepository,
    TenantLog,
)
from tarn_core.testing.memory_runtime import (
    FixedClock,
    MemoryAuditSink,
    MemoryBlobStore,
    MemoryJobQueue,
    MemoryPageSource,
    MemoryQueueHarness,
    QueuedJob,
    SequentialIds,
)


@dataclass
class InMemory:
    """One of each in-memory adapter, sharing one tenant log."""

    log: TenantLog = field(default_factory=TenantLog)
    clock: FixedClock = field(default_factory=FixedClock)
    ids: SequentialIds = field(default_factory=SequentialIds)
    audit: MemoryAuditSink = field(default_factory=MemoryAuditSink)
    jobs: MemoryJobQueue = field(init=False)
    blobs: MemoryBlobStore = field(default_factory=MemoryBlobStore)
    page_source: MemoryPageSource = field(default_factory=MemoryPageSource)
    content: MemoryContentRepository = field(init=False)
    calibrations: MemoryCalibrationStore = field(default_factory=MemoryCalibrationStore)
    scoring_calibrations: MemoryScoringCalibrationStore = field(
        default_factory=MemoryScoringCalibrationStore
    )
    hasher: FakeHasher = field(default_factory=FakeHasher)
    keys: FakeKeyManager = field(default_factory=FakeKeyManager)
    cipher: FakeCipher = field(default_factory=FakeCipher)
    random: CountingRandom = field(default_factory=CountingRandom)
    mailer: MemoryMailer = field(default_factory=MemoryMailer)
    common_passwords: SetPasswords = field(default_factory=SetPasswords)
    auth_settings: AuthSettings = field(default_factory=AuthSettings)

    def __post_init__(self) -> None:
        self.jobs = MemoryJobQueue(self.clock)
        self.identity = MemoryIdentityStore(self.log)
        self.content = MemoryContentRepository(self.log)
        self.colleges = MemoryCollegeRepository(self.log)
        self.users = MemoryUserRepository(self.log)
        self.entitlements = MemoryEntitlementRepository(self.log)
        self.students = MemoryStudentRepository(self.log)
        self.units = MemoryUnitRepository(self.log)
        self.booklets = MemoryBookletRepository(self.log, students=self.students)
        self.scores = MemoryScoreRepository(self.log)
        self.sheets = MemoryResultSheetRepository(self.log)
        self.notifications = MemoryNotificationRepository(self.log)
        self.report_requests = MemoryReportRequestRepository(self.log)
        self.overview = MemoryOverviewRepository(
            users=self.users,
            units=self.units,
            booklets=self.booklets,
            sheets=self.sheets,
            audit=self.audit,
            jobs=self.jobs,
        )
        self.analytics = MemoryAnalyticsRepository(units=self.units)
        self.audit_log = MemoryAuditLog(
            audit=self.audit,
            users=self.users,
            units=self.units,
            booklets=self.booklets,
            content=self.content,
        )

    @property
    def runtime(self) -> Runtime:
        return Runtime(clock=self.clock, ids=self.ids, audit=self.audit)

    @property
    def auth_kit(self) -> AuthKit:
        return AuthKit(
            hasher=self.hasher,
            keys=self.keys,
            cipher=self.cipher,
            random=self.random,
            mailer=self.mailer,
            common_passwords=self.common_passwords,
            settings=self.auth_settings,
        )


__all__ = [
    "CountingRandom",
    "FakeCipher",
    "FakeHasher",
    "FakeKeyManager",
    "FakePageCleaner",
    "FakePageSplitter",
    "FakePageTransform",
    "FixedClock",
    "FixedCreditScorer",
    "HashEmbedder",
    "InMemory",
    "MemoryAnalyticsRepository",
    "MemoryAuditLog",
    "MemoryAuditSink",
    "MemoryBlobStore",
    "MemoryBookletRepository",
    "MemoryCalibrationStore",
    "MemoryCollegeRepository",
    "MemoryContentRepository",
    "MemoryEntitlementRepository",
    "MemoryIdentityStore",
    "MemoryJobQueue",
    "MemoryMailer",
    "MemoryNotificationRepository",
    "MemoryOverviewRepository",
    "MemoryPageSource",
    "MemoryQueueHarness",
    "MemoryReportRequestRepository",
    "MemoryResultSheetRepository",
    "MemoryScoreRepository",
    "MemoryStudentRepository",
    "MemoryUnitRepository",
    "MemoryUserRepository",
    "PageOcrEngine",
    "QueuedJob",
    "ScriptedDiagramRecognizer",
    "ScriptedLayoutDetector",
    "ScriptedOcrEngine",
    "SequentialIds",
    "SetPasswords",
    "SetWordList",
    "TenantLog",
    "fake_image",
    "fake_pdf",
]
