"""Request and response bodies (the OpenAPI contract, ``docs/api/openapi.json``)."""

from datetime import date, datetime
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from tarn_core.domain.tenancy import DEPARTMENT_MAX, EMPLOYEE_ID_MAX, User

Email = Field(min_length=3, max_length=320, examples=["evaluator@institution.edu"])
Password = Field(min_length=1, max_length=1024)
DiagramKindName = Literal[
    "flowchart", "block", "network", "tree", "circuit", "plot", "labelled_drawing"
]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


class ErrorOut(BaseModel):
    detail: str


class PolicyErrorOut(BaseModel):
    detail: str
    reasons: list[str]


# --- sign-in ----------------------------------------------------------------------------------


class LoginIn(_In):
    institution_id: str = Field(
        min_length=1,
        max_length=64,
        description="Institution / Org Domain ID; compared upper-cased.",
        examples=["TARN_INST_01"],
    )
    email: str = Email
    password: str = Password
    remember: bool = Field(False, description="Remember session: a persistent, longer session.")


class UserOut(BaseModel):
    id: UUID
    college_id: UUID
    display_name: str
    email: str
    role: Literal["admin", "sme", "governor"] = Field(
        description="The persona (D159): the college's shared admin login, a subject expert "
        "(SME) or the Governor."
    )
    active: bool
    employee_id: str | None = Field(
        default=None, description="Set by the admin (D225); staff data. Null when not set."
    )
    department: str | None = Field(default=None, description="Set by the admin (D225).")

    @classmethod
    def of(cls, user: User) -> "UserOut":
        return cls(
            id=user.id,
            college_id=user.college_id,
            display_name=user.display_name,
            email=user.email,
            role=user.role.value,
            active=user.active,
            employee_id=user.employee_id,
            department=user.department,
        )


class TokenOut(BaseModel):
    status: Literal["signed_in"] = "signed_in"
    access_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105  (OAuth2 token type)
    expires_in: int = Field(description="Seconds until the access token expires.")
    user: UserOut


class ResetRequiredOut(BaseModel):
    """The password is right, but an administrator requires a new one first."""

    status: Literal["reset_required"] = "reset_required"
    reset_token: str = Field(description="Use with POST /api/v1/auth/password/reset.")


CapabilityName = Literal[
    "manage_smes",
    "manage_subjects",
    "manage_students",
    "assign_units",
    "upload_booklets",
    "redistribute_units",
    "request_reassignment",
    "submit_units",
    "return_units",
    "freeze_units",
    "view_overview",
    "view_progress",
    "view_own_work",
    "receive_notices",
    "view_marks",
    "view_workload",
    "set_pass_percent",
    "view_audit",
    "request_reports",
    "handle_report_requests",
    "author_content",
    "evaluate",
]


class MeOut(BaseModel):
    user: UserOut
    institution_id: str
    college_name: str
    recovery_codes_left: int
    capabilities: list[CapabilityName] = Field(
        description="What this persona may do (D177); the screens show what these allow."
    )


# --- passwords --------------------------------------------------------------------------------


class ForgotIn(_In):
    institution_id: str = Field(min_length=1, max_length=64)
    email: str = Email


class ResetIn(_In):
    token: str = Field(min_length=10, max_length=256)
    new_password: str = Password


class RecoverIn(_In):
    institution_id: str = Field(min_length=1, max_length=64)
    email: str = Email
    recovery_code: str = Field(min_length=16, max_length=64, examples=["ABCD-EFGH-IJKL-MNOP"])
    new_password: str = Password


class ChangePasswordIn(_In):
    current_password: str = Password
    new_password: str = Password


class CurrentPasswordIn(_In):
    current_password: str = Password


class RecoveryCodesOut(BaseModel):
    codes: list[str] = Field(description="Shown once. Only their hashes are stored.")


class InviteAcceptIn(_In):
    token: str = Field(min_length=10, max_length=256)
    password: str = Password


# --- registration -----------------------------------------------------------------------------


class AvailabilityOut(BaseModel):
    institution_id: str
    valid: bool
    available: bool
    problem: str | None = None


class RegistrationIn(_In):
    institution_id: str = Field(
        min_length=1,
        max_length=20,
        description="Upper-case letters, digits and _ - * &; at most 20; no spaces.",
        examples=["TARN_INST_01&*"],
    )
    institution_name: str | None = Field(None, max_length=200)
    admin_name: str = Field(min_length=1, max_length=200, examples=["Dr. Sarah Connor"])
    email: str = Email
    password: str = Password


class RegistrationOut(BaseModel):
    institution_id: str
    status: str
    approval_required: bool


class VerifyEmailIn(_In):
    token: str = Field(min_length=10, max_length=256)


class TenantStatusOut(BaseModel):
    institution_id: str
    status: str


# --- accounts ---------------------------------------------------------------------------------


class AccountOut(BaseModel):
    user: UserOut
    status: Literal["PENDING", "ACTIVE", "DISABLED"]
    locked_until: datetime | None
    force_reset: bool
    subject_ids: list[UUID] = Field(
        default_factory=list, description="An SME's subjects (D160); empty for other personas."
    )
    idle: bool = Field(
        False,
        description="An active SME who owns no open unit (D163, computed): the directory shows "
        "Idle instead of Active.",
    )


class InviteIn(_In):
    display_name: str = Field(min_length=1, max_length=200)
    email: str = Email
    employee_id: str | None = Field(
        default=None, max_length=EMPLOYEE_ID_MAX, description="Optional (D225); blank = none."
    )
    department: str | None = Field(
        default=None, max_length=DEPARTMENT_MAX, description="Optional (D225); blank = none."
    )
    subject_ids: list[UUID] = Field(
        default_factory=list,
        max_length=200,
        description="Subjects granted to the new SME at once (optional for now).",
    )


class ProfileIn(_In):
    """An SME's name and staff details, as the admin sets them (P36, D225). Every field is
    sent: a blank employee ID or department clears it."""

    display_name: str = Field(min_length=1, max_length=200)
    employee_id: str | None = Field(max_length=EMPLOYEE_ID_MAX)
    department: str | None = Field(max_length=DEPARTMENT_MAX)


class AccountSubjectsOut(BaseModel):
    user_id: UUID
    subject_ids: list[UUID]


# --- roster -----------------------------------------------------------------------------------


class RowErrorOut(BaseModel):
    line: int
    field: str
    message: str


class RosterReportOut(BaseModel):
    imported: bool = Field(description="False if any row has an error: then nothing is written.")
    rows: int
    created: int
    updated: int
    unchanged: int
    errors: list[RowErrorOut]


class StudentOut(BaseModel):
    id: UUID
    name: str
    usn: str
    class_section: str


class StudentIn(_In):
    name: str = Field(min_length=1, max_length=200, examples=["Asha Rao"])
    usn: str = Field(
        min_length=1, max_length=40, description="Roll number; stored upper case, no spaces."
    )
    class_section: str = Field(default="", max_length=80, examples=["CSE-A"])


# --- subjects and exam blueprints -------------------------------------------------------------


class SubjectIn(_In):
    code: str = Field(min_length=1, max_length=40, examples=["PHY-501"])
    name: str = Field(min_length=1, max_length=200, examples=["Physics"])


class SubjectOut(BaseModel):
    id: UUID
    code: str
    name: str
    version: int = 1
    retired: bool = Field(
        default=False,
        description="Retired by the admin: not granted, not used for a new paper (D181).",
    )


class IssueOut(BaseModel):
    path: str = Field(description="Where in the document, e.g. sections[1].items[3].marks.")
    message: str


class SectionSummaryOut(BaseModel):
    label: str
    method: str
    items: int = Field(description="M in 'answer any N of M'.")
    counted: int = Field(description="N: how many items count towards the total.")
    max_marks: float = Field(description="Most this section can earn: the N largest items.")


class ValidationOut(BaseModel):
    valid: bool
    issues: list[IssueOut]
    warnings: list[IssueOut]
    sections: list[SectionSummaryOut] = Field(
        description="Empty if the document is too broken to read its sections."
    )
    computed_total: float | None = Field(
        description="Sum of the section maximums with the choice rules applied; null if unknown."
    )
    question_count: int
    unlinked: list[str] = Field(
        description="Leaf labels (7, 12.a) not linked to a question yet. Allowed in a blueprint, "
        "but booklets can only be registered once this is empty."
    )


class BlueprintSummaryOut(BaseModel):
    id: UUID
    version: int
    title: str
    course_code: str
    exam_code: str = Field(description="Names the exam (blueprint 1.1); empty when not set.")
    subject_id: UUID
    subject_name: str | None
    total_marks: float
    duration_minutes: int | None
    section_count: int
    question_count: int
    unlinked_count: int
    kind: Literal["schema", "paper"] = Field(description="Blueprint 1.2 (D219).")
    target_batch: str
    weightage_note: str
    description: str
    descriptor: str
    from_schema: UUID | None = Field(
        description="The schema this paper was made from (it may have been deleted since)."
    )
    updated_at: datetime | None = Field(description="When this version was saved.")


class BlueprintOut(BlueprintSummaryOut):
    document: dict[str, Any] = Field(
        description="The blueprint in the public form, see docs/api/blueprint.schema.json."
    )
    structure_locked: bool = Field(
        False,
        description="A booklet is pinned to a version of this paper (D222): a new version may "
        "change only the title, descriptor, description, target batch, duration and course code.",
    )


class SchemaCardOut(BaseModel):
    """One card of Manage Schema (P33)."""

    id: UUID
    version: int
    title: str
    course_code: str
    subject_id: UUID
    subject_name: str | None
    target_batch: str
    weightage_note: str
    description: str
    total_marks: float
    section_count: int
    updated_at: datetime | None
    used_in: int = Field(description="Papers (newest versions) made from this schema.")


class SchemaListOut(BaseModel):
    items: list[SchemaCardOut]
    batches: list[str] = Field(
        description="Target batches of every schema in reach, for the filter (not filtered)."
    )


class CloneIn(_In):
    title: str | None = Field(None, max_length=200, description='Default "<title> (copy)".')
    target_batch: str | None = Field(None, max_length=100)
    weightage_note: str | None = Field(None, max_length=1000)
    descriptor: str | None = Field(
        None, max_length=50, description="A paper's copy only; default the source's."
    )


class GeneratePaperIn(_In):
    title: str | None = Field(None, max_length=200, description='Default "<title> paper".')
    descriptor: str | None = Field(None, max_length=50, description="Default the schema's.")


class PaperIn(_In):
    """Create Question Paper (P34, modal 6)."""

    title: str = Field(min_length=1, max_length=200)
    subject_id: UUID
    descriptor: str = Field("", max_length=50)
    schema_id: UUID | None = Field(
        None, description="Start from this schema of the same subject; else a starter paper."
    )


class PaperCardOut(BaseModel):
    """One card of Manage Question Papers (P34)."""

    id: UUID
    version: int
    title: str
    subject_id: UUID
    subject_name: str | None
    descriptor: str
    description: str
    exam_code: str
    course_code: str
    duration_minutes: int | None
    total_marks: float
    section_count: int
    created_at: datetime | None = Field(description="When version 1 was saved.")
    updated_at: datetime | None = Field(description="When the newest version was saved.")
    in_use: bool = Field(description="A unit uses this paper.")
    from_schema: UUID | None


class PaperListOut(BaseModel):
    items: list[PaperCardOut]
    total: int = Field(description="Papers matching the filters, not just this page.")
    limit: int
    offset: int
    descriptors: list[str] = Field(
        description="Descriptors of every paper in reach, for the filter and the suggestions."
    )


# --- question bank ----------------------------------------------------------------------------

DifficultyName = Literal["easy", "medium", "hard"]


class ListItemBody(_In):
    term: str = Field(min_length=1, max_length=200)
    synonyms: list[str] = Field(default_factory=list, max_length=50)


class ListParamsBody(_In):
    items: list[ListItemBody] = Field(min_length=1, max_length=100)
    required_count: int = Field(ge=1, description="How many items the student must name.")


class NumericParamsBody(_In):
    expected: float
    tolerance: float = Field(0, ge=0)
    unit: str = Field("", max_length=40)


class SemanticParamsBody(_In):
    reference_statement: str = Field(min_length=1, max_length=2000)


class DiagramParamsBody(_In):
    reference_diagram_id: UUID
    component: Literal["whole", "nodes", "edges", "labels"] = "whole"


class _CriterionBase(_In):
    id: UUID | None = Field(
        None, description="Omit for a new criterion; give it to save a new version of one."
    )
    label: str = Field(min_length=1, max_length=200)
    weight: float = Field(gt=0, description="In marks. All weights add up to the question's marks.")


class ListCriterion(_CriterionBase):
    type: Literal["list"]
    params: ListParamsBody


class NumericCriterion(_CriterionBase):
    type: Literal["numeric"]
    params: NumericParamsBody


class SemanticCriterion(_CriterionBase):
    type: Literal["semantic"]
    params: SemanticParamsBody


class DiagramCriterion(_CriterionBase):
    type: Literal["diagram"]
    params: DiagramParamsBody


CriterionBody = Annotated[
    ListCriterion | NumericCriterion | SemanticCriterion | DiagramCriterion,
    Field(discriminator="type"),
]


class QuestionCreateIn(_In):
    subject_id: UUID
    code: str = Field(min_length=1, max_length=40, examples=["PHY-Q101"])
    text: str = Field(min_length=1, max_length=5000)
    max_marks: float = Field(gt=0)
    difficulty: DifficultyName = "medium"
    category: str = Field("", max_length=200, description="The topic, e.g. Electromagnetism.")
    reference_answer: str | None = Field(None, max_length=20000)
    criteria: list[CriterionBody] = Field(default_factory=list, max_length=50)


class QuestionUpdateIn(_In):
    code: str = Field(min_length=1, max_length=40)
    text: str = Field(min_length=1, max_length=5000)
    max_marks: float = Field(gt=0)
    difficulty: DifficultyName
    category: str = Field("", max_length=200)
    criteria: list[CriterionBody] | None = Field(
        None,
        max_length=50,
        description="Replaces the rubric. Required when the marks change and a rubric exists.",
    )


class RubricIn(_In):
    criteria: list[CriterionBody] = Field(max_length=50)


class ReferenceAnswerIn(_In):
    text: str = Field(min_length=1, max_length=20000)
    guidance_only: bool = Field(
        False, description="The key is guidance only: no AI score, the teacher marks by hand (C8)."
    )


class GlossaryIn(_In):
    terms: list[str] = Field(max_length=500)


class QuestionSummaryOut(BaseModel):
    id: UUID
    version: int
    code: str
    text: str
    max_marks: float
    difficulty: DifficultyName
    category: str
    subject_id: UUID
    subject_name: str | None
    key_count: int = Field(description="Reference answers plus attached key files.")


class QuestionPageOut(BaseModel):
    items: list[QuestionSummaryOut]
    total: int
    limit: int
    offset: int


class ReferenceAnswerOut(BaseModel):
    id: UUID
    version: int
    text: str
    guidance_only: bool
    synthetic: bool


class CriterionOut(BaseModel):
    """A criterion as stored: the same shape the editor sends, with its id and version."""

    version: int
    criterion: CriterionBody


class RubricOut(BaseModel):
    criteria: list[CriterionOut]
    total: float = Field(description="Sum of the weights.")
    max_marks: float
    complete: bool = Field(description="True if the weights add up to the question's marks.")


class GlossaryOut(BaseModel):
    teacher_terms: list[str]
    reference_labels: list[str] = Field(description="Labels read from the reference diagrams.")
    terms: list[str] = Field(description="Both lists together, case-insensitively de-duplicated.")


class KeyFileOut(BaseModel):
    id: UUID
    name: str
    media_type: str
    size_bytes: int
    keywords: list[str]
    content_url: str


class ReferenceDiagramOut(BaseModel):
    id: UUID
    name: str
    node_count: int
    edge_count: int
    labels: list[str]
    content_url: str
    kind: DiagramKindName
    recognition: Literal["pending", "recognised", "failed", "edited"] = Field(
        description="pending: the worker has not read the PNG yet; failed: draw it by hand."
    )
    version: int
    graph_url: str


class QuestionOut(QuestionSummaryOut):
    reference_answers: list[ReferenceAnswerOut]
    rubric: RubricOut
    glossary: GlossaryOut
    key_files: list[KeyFileOut]
    diagrams: list[ReferenceDiagramOut]


# --- booklets: upload, page cleaning, status ----------------------------------------------------

BookletStatusName = Literal[
    "uploaded",
    "processing",
    "needs_retake",
    "pages_ready",
    "reading",
    "text_ready",
    "segmented",
    "failed",
    "scored",
    "in_review",
    "approved",
    "amendment_in_progress",
    "approved_amended",
]
RetakeReasonName = Literal["blurry", "glare", "low_resolution", "no_page_found"]


class BookletStudentOut(BaseModel):
    id: UUID
    name: str
    usn: str


class BookletBlueprintOut(BaseModel):
    id: UUID
    version: int
    title: str


class PageOut(BaseModel):
    number: int = Field(description="Page number in upload order, from 1.")
    cleaned: bool
    width: int
    height: int
    retake_reasons: list[RetakeReasonName] = Field(
        description="Why the quality gate asks for a retake; empty when the page passed."
    )
    use_anyway: bool = Field(description="The teacher chose to go on with a flagged page.")
    sharpness: float | None = Field(
        description="Edge strength of the writing; null when the page has too little writing."
    )
    glare_share: float | None
    rotation_degrees: int | None = Field(description="Clockwise quarter turn applied to the page.")
    rotation_guessed: bool | None = Field(
        description="The direction of that turn is a default, not a finding."
    )
    skew_degrees: float | None
    cropped: bool | None
    perspective_corrected: bool | None
    neighbour_removed: bool | None = Field(description="A neighbouring page was cut away.")
    page_found: bool | None
    image_url: str | None = Field(description="The cleaned page (needs the bearer token).")
    original_url: str | None
    text_read: bool = Field(description="OCR has read this page (P10).")
    needs_text: bool = Field(
        description="Every OCR engine failed on this page: the teacher types it or retakes it."
    )
    ocr_failures: list[str] = Field(
        description="Engines that failed on this page, as `engine:timeout` or `engine:error`."
    )
    text_url: str | None = Field(description="The page's lines and readings, once read.")


class BookletResultOut(BaseModel):
    total: float
    max_marks: float
    sheet_version: int = Field(description="The latest result sheet's version.")


UnitStateName = Literal["open", "submitted", "frozen"]
RowStatusName = Literal["processing", "needs_retake", "failed", "ready", "in_review", "completed"]


class AnswerTallyOut(BaseModel):
    attempted: int = Field(description="Answers with text: each needs a decision.")
    approved: int = Field(description="Those approved.")


class BookletUnitOut(BaseModel):
    id: UUID
    code: str


class BookletOut(BaseModel):
    id: UUID
    status: BookletStatusName
    student: BookletStudentOut
    unit: BookletUnitOut
    unit_state: UnitStateName = Field(
        description="Submitted or frozen: the booklet is read-only (P28, D164)."
    )
    blueprint: BookletBlueprintOut
    uploaded_by: UUID
    uploaded_at: datetime
    version: int
    page_count: int = Field(description="0 until the file has been split into pages.")
    pages_cleaned: int
    flagged_pages: list[int] = Field(
        description="Numbers of the pages that still need a retake or a 'use anyway'."
    )
    pages_read: int = Field(description="Pages OCR has read.")
    needs_text_pages: list[int] = Field(
        description="Numbers of the pages no OCR engine could read."
    )
    failure_reason: (
        Literal[
            "unreadable_file",
            "too_many_pages",
            "processing_failed",
            "reading_failed",
            "segmentation_failed",
            "diagrams_failed",
            "scoring_failed",
        ]
        | None
    )
    duplicate_of: list[UUID] = Field(
        description="Other booklets of this college with the same file (set on upload only)."
    )
    result: BookletResultOut | None = Field(
        None, description="The latest result sheet's total, once the booklet is approved."
    )
    row_status: RowStatusName = Field(
        description="The student list's badge: processing, needs_retake, failed, ready (scored), "
        "in_review or completed (a result sheet stands)."
    )
    answers: AnswerTallyOut | None = Field(
        None, description="Approved of attempted answers; for the SME only (in a unit's list)."
    )


class BookletDetailOut(BookletOut):
    pages: list[PageOut]


ContentClassName = Literal["print", "cursive", "numeric"]


class ReadingOut(BaseModel):
    engine: str
    engine_version: str
    text: str
    confidence: float = Field(description="The engine's raw confidence, 0..1.")
    box: list[int] = Field(description="x0, y0, x1, y1 in page pixels.")
    calibrated: float | None = Field(description="p̂: the confidence through the calibration.")
    agreement: float | None
    lexicon: float | None
    weight: float | None
    score: float | None = Field(description="S = weight·p̂ + α·agreement + β·lexicon.")
    competing: bool | None = Field(
        description="False when the engine is not in the line's class set (kept, never chosen)."
    )


class RegionOut(BaseModel):
    id: UUID
    kind: Literal["text_line", "text_block", "diagram", "table", "label"]
    box: list[int]
    text: str | None = Field(description="The teacher's text if corrected, else the chosen one.")
    chosen: int | None = Field(description="Index of the chosen reading.")
    content_class: ContentClassName | None
    line_score: float | None = Field(description="Winner's S over the best S possible, 0..1.")
    flagged: bool = Field(description="Below the line threshold: highlighted for the teacher.")
    struck_out: bool = Field(description="Left out of scoring (set by the teacher).")
    read_by: list[str]
    parent_id: UUID | None = Field(description="The table a cell belongs to.")
    row: int | None
    col: int | None
    readings: list[ReadingOut]


class PageTextOut(BaseModel):
    number: int
    text_read: bool
    needs_text: bool
    ocr_failures: list[str]
    regions: list[RegionOut] = Field(description="In reading order; table cells after their table.")


class BookletPageOut(BaseModel):
    items: list[BookletOut]
    total: int
    limit: int
    offset: int
    waiting: int = Field(description="Your booklets that are queued or being processed.")
    max_waiting: int = Field(description="How many you may have waiting at once.")


# --- units of work (P26) -------------------------------------------------------------------------


class UnitPaperOut(BaseModel):
    id: UUID
    version: int = Field(description="The paper's current version (new booklets pin it).")
    title: str
    exam_code: str
    course_code: str
    total_marks: float


class UnitSubjectOut(BaseModel):
    id: UUID
    code: str
    name: str


class UnitOwnerOut(BaseModel):
    id: UUID
    name: str


class UnitCountsOut(BaseModel):
    total: int = Field(description="Booklets in the unit.")
    processing: int = Field(description="Uploaded, being cleaned, read, segmented or scored.")
    needs_retake: int
    failed: int
    ready: int = Field(description="Scored, waiting for the SME (not opened yet).")
    in_review: int = Field(description="Opened by the SME, not approved yet.")
    completed: int = Field(description="Approved (result sheet issued), amendments included.")


class UnitRequestRefOut(BaseModel):
    id: UUID
    requested_at: datetime


UnmarkedReasonName = Literal["absent", "unreadable", "other"]


class UnmarkedOut(BaseModel):
    booklet_id: UUID
    reason: UnmarkedReasonName
    note: str


class UnitSubmissionOut(BaseModel):
    id: UUID
    submitted_by: UnitOwnerOut
    submitted_at: datetime
    unmarked: list[UnmarkedOut] = Field(description="Booklets not marked, with the reason.")
    returned_at: datetime | None
    returned_by: UnitOwnerOut | None
    returned_by_role: Literal["admin", "governor"] | None = Field(
        default=None, description="Who sent the unit back: the admin or the Governor (D252)."
    )
    return_note: str = Field(
        description="The note of the admin or the Governor when the unit was returned."
    )


class UnitFrozenOut(BaseModel):
    frozen_by: UnitOwnerOut
    frozen_at: datetime


class UnitOut(BaseModel):
    id: UUID
    code: str = Field(description="Short readable code, U-0001, unique in the college.")
    paper: UnitPaperOut
    subject: UnitSubjectOut
    year: str = Field(description="The student year or batch, for example 2024.")
    owner: UnitOwnerOut
    due_date: date
    state: UnitStateName
    created_at: datetime
    version: int
    counts: UnitCountsOut
    pending_request: UnitRequestRefOut | None = Field(
        default=None, description="The SME's request to move this unit, while it waits (P27)."
    )
    submission: UnitSubmissionOut | None = Field(
        default=None,
        description="The latest submission (P28): while submitted, or after a return (the "
        "admin's note is shown to the SME).",
    )
    frozen: UnitFrozenOut | None = Field(default=None, description="Set once frozen.")


class UnitDetailOut(UnitOut):
    booklets: list[BookletOut] = Field(
        description="Oldest first. Processing status only: no marks, page images or text (D167)."
    )
    matching: int = Field(
        description="Booklets that match the filter (all of the unit's without one); "
        "`booklets` holds the requested page of them."
    )
    waiting: int = Field(description="Your booklets that are queued or being processed.")
    max_waiting: int = Field(description="How many you may have waiting at once.")
    max_files: int = Field(description="PDFs per upload.")


class UnitIn(BaseModel):
    paper_id: UUID
    year: str = Field(min_length=1, max_length=40)
    owner_id: UUID = Field(description="An active SME entitled to the paper's subject.")
    due_date: date


Reason = Field(min_length=1, max_length=500)


class TransferIn(_In):
    owner_id: UUID = Field(description="Another active SME entitled to the unit's subject.")
    reason: str = Reason
    expected_version: int | None = Field(
        default=None, description="The unit's version as loaded (409 when it changed)."
    )


class UnmarkedIn(_In):
    booklet_id: UUID
    reason: UnmarkedReasonName
    note: str = Field(default="", max_length=500, description="Required for 'other'.")


class SubmitIn(_In):
    unmarked: list[UnmarkedIn] = Field(
        default_factory=list,
        max_length=1000,
        description="A reason for every booklet that is not approved.",
    )
    expected_version: int | None = Field(
        default=None, description="The unit's version as loaded (409 when it changed)."
    )


class ReturnIn(_In):
    note: str = Reason
    expected_version: int | None = None


class FreezeIn(_In):
    expected_version: int | None = None


class FrozenSheetOut(BaseModel):
    version: int
    total: float
    max_marks: float
    issued_at: datetime
    note: str


class FrozenAnswerOut(BaseModel):
    slot_label: str
    question_id: UUID | None
    question_version: int | None
    question_code: str
    max_marks: float
    ai_mark: float | None
    sme_mark: float | None = Field(description="None when the answer was not approved.")
    counted: bool


class FrozenBookletOut(BaseModel):
    booklet_id: UUID
    student_id: UUID
    paper_id: UUID
    paper_version: int
    outcome: Literal["approved", "unmarked"]
    reason: UnmarkedReasonName | None
    total: float | None
    max_marks: float
    sheets: list[FrozenSheetOut]
    answers: list[FrozenAnswerOut]


class FrozenPaperOut(BaseModel):
    paper_id: UUID
    version: int
    title: str
    exam_code: str
    course_code: str
    total_marks: float


class FrozenRecordOut(BaseModel):
    unit_id: UUID
    unit_code: str
    year: str
    subject_code: str
    subject_name: str
    frozen_by: UnitOwnerOut
    frozen_at: datetime
    papers: list[FrozenPaperOut]
    booklets: list[FrozenBookletOut]


MarksOutcomeName = Literal["approved", "unmarked"]


class UnmarkedCountsOut(BaseModel):
    absent: int
    unreadable: int
    other: int


class UnitMarksSummaryOut(BaseModel):
    booklets: int
    marked: int = Field(description="Approved booklets with marks to give.")
    unmarked: UnmarkedCountsOut = Field(description="Booklets not marked, by reason.")
    mean_percent: float | None = Field(
        description="Mean of the marked booklets' percentages, one decimal."
    )
    pass_rate: float | None = Field(
        description="Share of marked booklets at or above the pass percentage, one decimal."
    )
    pass_percent: int = Field(description="The college's pass percentage (D250).")
    distribution: list[int] = Field(
        description="Marked booklets per 10-point band: 0-10 %, 10-20 %, ... 90-100 %."
    )
    answers_compared: int = Field(description="Approved answers that had an AI mark.")
    answers_changed: int = Field(description="Those whose SME mark differs from the AI's.")
    changed_share: float | None = Field(
        description="answers_changed as a percent of answers_compared, one decimal."
    )


class MarksSheetOut(BaseModel):
    version: int
    total: float
    max_marks: float
    issued_at: datetime
    pdf_url: str | None = Field(description="Download for `view_marks`; None without a PDF.")


class MarksAnswerOut(BaseModel):
    slot_label: str
    question_code: str
    max_marks: float
    ai_mark: float | None
    sme_mark: float | None = Field(description="None when the answer was not approved.")
    counted: bool = Field(description="Counted on the last result sheet (best N, OR).")


class MarksRowOut(BaseModel):
    """One student's booklet: never page images, OCR or answer text, remarks or tags."""

    booklet_id: UUID
    student_id: UUID
    name: str
    roll_number: str
    outcome: MarksOutcomeName
    reason: UnmarkedReasonName | None
    note: str = Field(description="The SME's note on an unmarked booklet.")
    total: float | None
    max_marks: float
    percent: float | None
    sheets: list[MarksSheetOut]
    answers: list[MarksAnswerOut]


class UnitMarksOut(BaseModel):
    unit: UnitOut
    preview: bool = Field(
        description="True for a submitted unit: the frozen record it would get if frozen now, "
        "built by the freeze's own code (nothing saved)."
    )
    summary: UnitMarksSummaryOut = Field(description="Over every booklet, whatever the filter.")
    rows: list[MarksRowOut]
    matching: int = Field(description="Rows that match the filter.")
    offset: int
    limit: int


class DeletionCheckOut(BaseModel):
    allowed: bool
    blockers: list[str] = Field(description="Why it cannot be deleted yet, one line each.")


class QuestionUnitUseOut(BaseModel):
    id: UUID
    code: str
    year: str


class QuestionPaperUseOut(BaseModel):
    id: UUID
    title: str
    exam_code: str
    open_units: list[QuestionUnitUseOut] = Field(
        description="The paper's units that are open, oldest first."
    )


class QuestionUsageOut(BaseModel):
    papers: list[QuestionPaperUseOut] = Field(
        description="Papers of my subjects whose newest version links the question, by title. "
        "A change to the question reaches each of them (D223)."
    )


class TransferOut(BaseModel):
    id: UUID
    from_owner: UnitOwnerOut
    to_owner: UnitOwnerOut
    reason: str
    at: datetime
    request_id: UUID | None = Field(description="The SME's request this transfer answered.")


class RevokeTransferIn(_In):
    unit_id: UUID
    owner_id: UUID = Field(description="The SME who receives the unit.")


class RevokeIn(_In):
    transfers: list[RevokeTransferIn] = Field(
        default_factory=list,
        max_length=500,
        description="One per open unit the SME has in the subject: all of them, or nothing "
        "changes (409).",
    )
    reason: str = Field(default="", max_length=500, description="Needed with transfers.")


DelegationStateName = Literal["pending", "done", "declined", "withdrawn"]


class DelegationRequestIn(_In):
    reason: str = Reason
    suggested_to: UUID | None = Field(
        None,
        description="An SME you suggest (one of `GET /units/{id}/delegates`); the admin decides.",
    )


class DeclineIn(_In):
    note: str = Reason


class DelegationUnitOut(BaseModel):
    id: UUID
    code: str
    paper_title: str
    subject: UnitSubjectOut
    year: str
    due_date: date
    owner: UnitOwnerOut = Field(description="Who has the unit now.")
    counts: UnitCountsOut


class SuggestedSmeOut(BaseModel):
    id: UUID
    name: str
    available: bool = Field(
        description="Still active, entitled to the unit's subject and not its owner: the "
        "transfer can go to them."
    )


class DelegateOut(BaseModel):
    """An SME the unit's owner may suggest: a name only."""

    id: UUID
    name: str


class DelegationRequestOut(BaseModel):
    id: UUID
    unit: DelegationUnitOut
    requested_by: UnitOwnerOut
    reason: str
    requested_at: datetime
    state: DelegationStateName
    closed_at: datetime | None
    note: str = Field(description="The admin's note when declining.")
    suggested: SuggestedSmeOut | None = Field(
        description="The SME the requester suggested, if any."
    )


class UnitChoicePaperOut(UnitPaperOut):
    subject: UnitSubjectOut


class UnitSmeOut(BaseModel):
    id: UUID
    name: str
    email: str


FileProblemName = Literal[
    "bad_name",
    "not_pdf",
    "empty",
    "too_large",
    "unknown_usn",
    "usn_twice",
    "same_file_twice",
    "already_in_unit",
    "uploaded_before",
    "queue_full",
]


class UploadFileOut(BaseModel):
    name: str = Field(description="The file name as sent.")
    outcome: Literal["queued", "refused", "not_queued"]
    problem: FileProblemName | None
    message: str | None = Field(description="Why, in words; null when queued.")
    usn: str | None = Field(description="The roll number read from the name, if any.")
    student_id: UUID | None
    booklet_id: UUID | None = Field(description="The new booklet, when queued.")


class UnitUploadOut(BaseModel):
    files: list[UploadFileOut] = Field(description="One per file, in the order sent.")
    queued: int
    refused: int
    not_queued: int


# --- diagrams (P14) ---------------------------------------------------------------------------

ShapeName = Literal["terminal", "process", "decision", "io", "circle", "block", "other"]
EditOpName = Literal[
    "add_node",
    "remove_node",
    "relabel_node",
    "reshape_node",
    "add_edge",
    "remove_edge",
    "relabel_edge",
    "reverse_edge",
    "set_edge_ends",
]


class GraphNodeOut(BaseModel):
    id: str
    shape: ShapeName
    label: str
    box: list[int] | None = Field(description="[x0, y0, x1, y1] in the image's pixels.")
    confidence: float = Field(description="The recognizer's confidence in the shape, 0..1.")
    label_confidence: float | None = Field(description="OCR line score of the label, 0..1.")


class GraphEdgeOut(BaseModel):
    id: str
    source: str | None = Field(description="The node at the tail; null: touches no shape.")
    target: str | None = Field(description="The node at the head; null: touches no shape.")
    label: str
    directed: bool = Field(description="false: a line without an arrow head.")
    confidence: float
    box: list[int] | None
    tail: list[int] | None = Field(description="[x, y]")
    head: list[int] | None = Field(description="[x, y]")


class FreeLabelOut(BaseModel):
    text: str
    box: list[int] | None
    confidence: float | None


class EngineOut(BaseModel):
    name: str
    version: str


class DiagramGraphOut(BaseModel):
    """``docs/api/diagram-graph.schema.json`` v1.0."""

    schema_version: Literal["1.0"]
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    free_labels: list[FreeLabelOut]
    recognizer: EngineOut | None = Field(description="null: drawn by the teacher.")
    label_engines: list[str]
    edited_by_teacher: bool


class ReferenceGraphOut(BaseModel):
    diagram_id: UUID
    version: int = Field(description="Send it back as expected_version when editing.")
    kind: DiagramKindName
    recognition: Literal["pending", "recognised", "failed", "edited"]
    graph: DiagramGraphOut
    content_url: str


class GraphEditIn(_In):
    op: EditOpName
    id: str | None = Field(
        None, max_length=64, description="The node or edge; for an add, the new id or null."
    )
    shape: ShapeName | None = None
    label: str | None = Field(None, max_length=200)
    source: str | None = Field(None, max_length=64)
    target: str | None = Field(None, max_length=64)
    directed: bool | None = None
    box: list[Annotated[int, Field(ge=0)]] | None = Field(None, min_length=4, max_length=4)


class ReferenceGraphEditIn(_In):
    expected_version: int = Field(ge=1)
    edits: list[GraphEditIn] = Field(default_factory=list, max_length=500)
    kind: DiagramKindName | None = Field(None, description="Change what the diagram is.")


class StudentDiagramOut(BaseModel):
    id: UUID
    segment_id: UUID
    region_id: UUID | None
    version: int = Field(description="Send it back as expected_version when editing.")
    kind: DiagramKindName
    box: list[int] = Field(description="Where it is on its page, in page pixels.")
    graph: DiagramGraphOut


class StudentGraphEditIn(_In):
    expected_version: int = Field(ge=1)
    edits: list[GraphEditIn] = Field(min_length=1, max_length=500)


class DiagramComparisonOut(BaseModel):
    criterion_id: UUID
    criterion_version: int
    credit: float
    similarity: float | None
    flags: list[str]
    document: dict[str, Any] = Field(
        description="The R6 result, as docs/api/diagram-comparison.schema.json v1.0 describes."
    )


# --- the review (P15) ---------------------------------------------------------------------------

AnswerStatusName = Literal["suggested", "skipped", "approved"]


class LockOut(BaseModel):
    holder_id: UUID
    holder_name: str
    acquired_at: datetime
    expires_at: datetime = Field(
        description="Lapses then unless the holder writes or refreshes (POST .../lock) first."
    )
    mine: bool = Field(description="The caller holds it.")


class LockedOut(BaseModel):
    detail: str
    holder_id: UUID | None = Field(
        description="Who has the booklet open (GET .../review names them)."
    )
    expires_at: datetime | None


class SecondOpinionOut(BaseModel):
    """The LLM's judgement of a criterion another scorer scored (P19). It never changes the
    mark: Panel B shows it beside the credit."""

    scorer: str
    credit: float = Field(description="0, 0.5 or 1.")
    marks: float
    reason: str = Field(description="The model's own words; may name what the answer lacks.")
    disagrees: bool = Field(
        description="More than one band from the credit above (the `disagree` flag)."
    )


class CriterionResultOut(BaseModel):
    criterion_id: UUID
    criterion_version: int
    weight: float
    credit: float = Field(description="0..1; marks = weight × credit.")
    marks: float
    scorer: str
    flags: list[str] = Field(
        description="`check`: borderline; `manual`: the teacher marks it; `disagree`: the LLM's "
        "second opinion is more than one band away."
    )
    similarity: float | None
    reason: str | None = Field(description="Why this credit (Panel B).")
    matched: list[str]
    missing: list[str]
    second_opinion: SecondOpinionOut | None = Field(
        default=None,
        description="Set only when the college has the LLM scorer on and it answered.",
    )


class SuggestionOut(BaseModel):
    id: UUID
    mark: float | None = Field(description="None: the key is guidance only (mark manually).")
    mark_step: float
    flags: list[str]
    reasons: list[str] = Field(
        description="Answer-level notes, including the notice of a re-score after the key, "
        "rubric, glossary or reference diagram changed."
    )
    relevance: float | None
    created_at: datetime
    criteria: list[CriterionResultOut]


class ApprovalOut(BaseModel):
    id: UUID
    ai_mark: float | None
    teacher_mark: float
    overridden: bool
    tags: list[str]
    remarks: str
    reviewer_id: UUID
    reviewed_at: datetime


class DraftOut(BaseModel):
    amendment_id: UUID
    reason: str
    opened_by: UUID
    opened_at: datetime


class ReviewAnswerOut(BaseModel):
    id: UUID
    slot_label: str
    status: AnswerStatusName
    version: int = Field(description="Send it back as expected_version with a decision.")
    rescore_pending: bool = Field(
        description="A new suggestion is on its way; the answer cannot be approved until then."
    )
    attempted: bool = Field(description="False when segment edits left it without text.")
    max_marks: float
    suggestion: SuggestionOut | None = Field(description="The latest AI suggestion.")
    approval: ApprovalOut | None = Field(
        description="The latest approval (the amended one while the answer is a draft)."
    )
    draft: DraftOut | None = Field(description="Set while the answer is an amendment draft.")
    question_id: UUID = Field(description="The question the answer's slot is marked against.")
    question_code: str | None = Field(
        description="That question's code; null once the question has been deleted (D166)."
    )


class SlotResultOut(BaseModel):
    section_label: str
    slot_label: str
    mark: float | None
    counted: bool
    outcome: str = Field(
        description="counted, not attempted, not counted: best N, or not counted: other OR "
        "alternative scored higher."
    )


class TotalsOut(BaseModel):
    total: float
    max_marks: float
    slots: list[SlotResultOut]


class SheetVersionOut(BaseModel):
    version: int
    total: float
    max_marks: float
    issued_at: datetime
    note: str = Field(description="What this version amended (empty on version 1).")
    pdf_url: str | None = Field(
        description="Where to download the PDF (with the bearer token); null for a sheet that "
        "was issued before PDFs were stored."
    )


class ResultSheetOut(SheetVersionOut):
    id: UUID
    issued_by: UUID
    lines: list[SlotResultOut]


class ReviewOut(BaseModel):
    booklet_id: UUID
    status: BookletStatusName
    version: int = Field(
        description="Send it back as expected_version when approving the booklet or editing "
        "its text or segments."
    )
    approved: bool = Field(description="A result sheet stands (also during an amendment).")
    amendment_in_progress: bool = Field(description="The badge of an approved booklet.")
    lock: LockOut | None
    can_approve: bool
    waiting: list[str] = Field(description="Questions whose answers still need a decision.")
    answers: list[ReviewAnswerOut]
    totals: TotalsOut = Field(
        description="Teacher marks where approved, AI marks elsewhere, best N and OR applied."
    )
    sheets: list[ResultSheetOut] = Field(description="Every version issued, oldest first.")
    rescoring: list[UUID] = Field(
        default_factory=list,
        description="On open: answers sent for re-scoring because their content changed.",
    )
    notices: list[str] = Field(default_factory=list)


class ExpectedVersionIn(_In):
    expected_version: int = Field(ge=1)


class ApproveAnswerIn(_In):
    expected_version: int = Field(ge=1)
    teacher_mark: float | None = Field(
        None,
        ge=0,
        description="Omit to accept the AI's mark; required when there is none. A multiple of "
        "the paper's mark step, at most the question's marks.",
    )
    tags: list[Annotated[str, Field(min_length=1, max_length=40)]] = Field(
        default_factory=list, max_length=10
    )
    remarks: str = Field("", max_length=2000)


class ReopenIn(_In):
    expected_version: int = Field(ge=1)
    reason: str = Field("", max_length=500, description="Optional (design decision 7).")


class RegionEditIn(_In):
    expected_version: int = Field(ge=1, description="The booklet's version.")
    text: str | None = Field(None, max_length=2000, description="Omit to keep the text.")
    struck_out: bool | None = Field(None, description="Omit to keep the mark.")


class RegionEditOut(BaseModel):
    booklet_version: int
    region: RegionOut
    rescoring: list[UUID] = Field(description="Answers sent for re-scoring.")


class SegmentOut(BaseModel):
    id: UUID
    slot_label: str | None = Field(description="None: the unassigned tray.")
    proposed_label: str | None
    position: int
    source: Literal["rule", "similarity", "teacher"]
    flags: list[str]
    match_score: float | None
    region_ids: list[UUID]
    page_ids: list[UUID]


class SegmentsOut(BaseModel):
    booklet_version: int
    segments: list[SegmentOut]
    rescoring: list[UUID] = Field(default_factory=list)
    emptied: list[UUID] = Field(
        default_factory=list, description="Answers left without text (not attempted)."
    )


class ResegmentOut(BaseModel):
    booklet_version: int = Field(
        description="The version the request was made at. The segments are replaced when the "
        "worker has run: the booklet's version then moves on."
    )


class MergeIn(_In):
    expected_version: int = Field(ge=1)
    first: UUID
    second: UUID


class SplitIn(_In):
    expected_version: int = Field(ge=1)
    segment_id: UUID
    at_region: UUID
    label: str | None = Field(None, max_length=32, description="None: the unassigned tray.")


class ReassignIn(_In):
    expected_version: int = Field(ge=1)
    segment_id: UUID
    label: str | None = Field(None, max_length=32, description="None: the unassigned tray.")


class MoveBoundaryIn(_In):
    expected_version: int = Field(ge=1)
    upper: UUID
    lower: UUID
    region: UUID = Field(description="The first region of `lower` after the move.")


# --- the admin's dashboard and progress report (P29, D167: counts, never marks) ------------------

SmeStatusName = Literal["active", "idle", "suspended"]


class SmeCountsOut(BaseModel):
    active: int = Field(description="Active SMEs who own an open unit.")
    idle: int = Field(description="Active SMEs who own no open unit.")
    suspended: int


class UnitStateCountsOut(BaseModel):
    open: int
    submitted: int
    frozen: int
    overdue: int = Field(description="Open units whose due date has passed.")


class StageCountsOut(BaseModel):
    processing: int = Field(description="Uploaded, cleaned, read, segmented or being scored.")
    ready: int = Field(description="Scored, waiting for the SME to open it.")
    in_review: int
    approved: int = Field(description="Approved, amendments included.")
    attention: int = Field(description="Needs a retake or failed (the admin's to act on).")
    total: int


class ActivityOut(BaseModel):
    at: datetime
    action: str = Field(description="An audit action such as `unit.created`.")
    actor_name: str | None
    unit_code: str | None


class DashboardOut(BaseModel):
    smes: SmeCountsOut
    units: UnitStateCountsOut
    booklets: StageCountsOut
    activity: list[ActivityOut] = Field(
        description="The latest events about units, people and subjects, newest first. Nothing "
        "of an event's details: no student data."
    )


class SystemOut(BaseModel):
    queue_queued: int = Field(description="The college's jobs waiting for the worker.")
    queue_running: int
    storage_bytes: int = Field(
        description="Bytes the college stores; no limit until D167's Provisioner."
    )


class AcademicYearOut(BaseModel):
    start: date = Field(description="1 July (D216), included.")
    end: date = Field(description="The next 1 July, excluded.")
    label: str = Field(examples=["2026-27"])


class UnitBreakdownOut(BaseModel):
    frozen: int
    submitted: int
    open: int


class AssignmentSummaryOut(BaseModel):
    """The SME's own figures on My Assignments (P31, D216): their current units only."""

    academic_year: AcademicYearOut
    units_lifetime: int = Field(description="Units the SME owns now, in any state.")
    units_current_year: int = Field(description="Of those, units due in the academic year.")
    completed: int = Field(description="Submitted or frozen.")
    active: int = Field(description="Open.")
    completion_rate: float | None = Field(
        description="Completed as a percent of the units owned, one decimal; null with none."
    )
    breakdown: UnitBreakdownOut
    average_turnaround_days: float | None = Field(
        description="Days from receiving a unit (creation or the last transfer to the SME) to "
        "its latest submission, over submitted and frozen units, one decimal; null with none."
    )
    turnaround_units: int = Field(description="How many units the average is over.")


class TurnaroundOut(BaseModel):
    average_days: float | None = Field(
        description="Days from receiving a unit to its latest submission, one decimal; null "
        "with none."
    )
    units: int = Field(description="How many units the average is over.")


class QuarterOut(BaseModel):
    label: str = Field(examples=["2026 Q4"])
    start: date = Field(description="First day of the calendar quarter, included.")
    end: date = Field(description="First day of the next quarter, excluded.")
    units_submitted: int = Field(description="Units whose latest submission fell in the quarter.")
    booklets_approved: int = Field(
        description="Booklets whose first result sheet was issued in the quarter."
    )


class MyReportOut(BaseModel):
    """The SME's own reports (P36, D226, D239): their current units only, never a mark."""

    academic_year: AcademicYearOut
    turnaround_lifetime: TurnaroundOut
    turnaround_year: TurnaroundOut = Field(description="Over units due in the academic year.")
    on_time_rate: float | None = Field(
        description="Units handed in on or before their due date (UTC), as a percent of the "
        "units handed in, one decimal; null with none."
    )
    units_handed_in: int = Field(description="Submitted and frozen units the rate is over.")
    quarters: list[QuarterOut] = Field(
        description="The last four calendar quarters, oldest first; the current one last."
    )
    open_units: int
    booklets_pending: int = Field(description="Not approved yet, in the SME's open units.")


class SmeProgressOut(BaseModel):
    user_id: UUID
    display_name: str
    status: SmeStatusName
    units_owned: int
    open_units: int
    overdue_units: int
    booklets: int = Field(description="Booklets of every unit the SME owns now (D163).")
    approved: int
    pending: int = Field(description="Not approved yet, in open units.")
    last_activity: datetime | None = Field(
        description="The SME's latest audited action other than signing in."
    )
    heavy_load: bool = Field(description="More than 100 booklets pending.")


class UnitProgressOut(BaseModel):
    unit_id: UUID
    code: str
    year: str
    paper_title: str | None
    exam_code: str | None
    subject_code: str | None
    subject_name: str | None
    owner_id: UUID
    owner_name: str
    due_date: date
    state: UnitStateName
    overdue: bool
    booklets: StageCountsOut


class ProgressOut(BaseModel):
    smes: list[SmeProgressOut]
    units: list[UnitProgressOut]


# --- notifications and search (P37) ---------------------------------------------------------

NotificationKindName = Literal[
    "assigned",
    "transferred_away",
    "returned",
    "request_done",
    "request_declined",
    "due_soon",
    "overdue",
    "unit_submitted",
    "unit_frozen",
    "report_requested",
    "report_initiated",
    "report_declined",
]


class NotificationOut(BaseModel):
    """One notice (D227, D241, D256): codes, dates and ids only; ``note`` is the return note.
    A notice is about a unit (``unit_id``, ``unit_code``) or, for the ``report_*`` kinds, a
    report request (``report_request_id``, ``purpose``)."""

    id: UUID
    kind: NotificationKindName
    unit_id: UUID | None
    unit_code: str = Field(description="Empty on a report request's notice.")
    report_request_id: UUID | None = None
    purpose: Literal["naac", "nirf", "university", "other"] | None = None
    due_date: date | None = None
    request_id: UUID | None = None
    note: str | None = None
    returned_by: Literal["admin", "governor"] | None = Field(
        default=None, description="On a returned notice: who sent the unit back (P40)."
    )
    created_at: datetime
    read_at: datetime | None


class NotificationPageOut(BaseModel):
    items: list[NotificationOut]
    total: int
    unread: int
    limit: int
    offset: int


class UnreadCountOut(BaseModel):
    unread: int


class MarkedReadOut(BaseModel):
    marked: int


class UnitHitOut(BaseModel):
    unit_id: UUID
    code: str
    paper_title: str
    exam_code: str
    year: str
    due_date: date
    state: UnitStateName


class StudentHitOut(BaseModel):
    booklet_id: UUID
    unit_id: UUID
    name: str
    usn: str


class BlueprintHitOut(BaseModel):
    blueprint_id: UUID
    title: str
    exam_code: str
    descriptor: str
    subject_id: UUID


class QuestionHitOut(BaseModel):
    question_id: UUID
    code: str
    text: str = Field(description="The first line of the question, at most 120 characters.")
    subject_id: UUID


class SearchOut(BaseModel):
    """At most 5 per group, over what the SME reaches (D228, D243)."""

    units: list[UnitHitOut]
    students: list[StudentHitOut]
    papers: list[BlueprintHitOut]
    schemas: list[BlueprintHitOut]
    questions: list[QuestionHitOut]


# --- the Governor's dashboard (P39, D247-D250, D261) --------------------------------------------


class AttentionOut(BaseModel):
    kind: Literal["submitted", "overdue"] = Field(
        description="Submitted: waiting for your sign-off. Overdue: open past its due date."
    )
    unit_id: UUID
    code: str
    year: str
    paper_title: str | None = Field(description="None when the paper was deleted (D166).")
    subject_name: str | None
    owner_name: str
    due_date: date
    submitted_at: datetime | None = Field(description="The latest submission (submitted only).")


class GovernorSummaryOut(BaseModel):
    academic_year: AcademicYearOut
    units_waiting: int = Field(description="Submitted units waiting for sign-off.")
    overdue_units: int = Field(description="Open units past their due date (D209).")
    frozen_this_year: int = Field(description="Units frozen in this academic year (UTC dates).")
    booklets_marked: int = Field(
        description="Approved booklets of the units frozen this academic year."
    )
    booklets_unmarked: int = Field(
        description="Booklets frozen unmarked (absent, unreadable, other); not in the averages."
    )
    mean_percent: float | None = Field(
        description="College mean of the marked booklets' percentages, one decimal; frozen "
        "records only (D249)."
    )
    pass_rate: float | None = Field(
        description="Percent of the marked booklets at or above the pass percentage (D250)."
    )
    pass_percent: int = Field(description="The college's pass percentage (default 40).")
    open_report_requests: int = Field(description="0 until report requests are built (P43).")
    attention: list[AttentionOut] = Field(
        description="Submitted units, oldest first, then overdue units, soonest due first; at "
        "most 25 of each."
    )


# --- the Governor's analytics and SME workload (P41; D249, D250, D265-D268) -------------------


class AnalyticsSubjectOut(BaseModel):
    id: UUID
    name: str = Field(description="As frozen most recently.")
    code: str


class AnalyticsOptionsOut(BaseModel):
    """What the filters can choose: found in the college's frozen records only."""

    years: list[str]
    subjects: list[AnalyticsSubjectOut]
    exam_codes: list[str]


class AnalyticsFilterOut(BaseModel):
    year: str | None
    subject_id: UUID | None
    exam_code: str | None


class GroupOut(BaseModel):
    """One subject, paper or year over frozen booklets (D249, D265). Percentages are one
    decimal; null when no booklet is marked."""

    key: str = Field(description="The subject or paper id, or the year text.")
    label: str = Field(description="The subject's name, the paper's title or the year.")
    code: str = Field(description="The subject's code or the paper's exam code; empty for a year.")
    booklets: int
    marked: int = Field(description="Approved booklets with marks to give.")
    unmarked: int = Field(description="Absent, unreadable or other: left out of every figure.")
    mean_percent: float | None
    median_percent: float | None
    lowest_percent: float | None
    highest_percent: float | None
    passed: int
    pass_rate: float | None
    distribution: list[int] = Field(
        description="Marked booklets per 10-point band, 0-10 % first (a band holds its lower "
        "edge; 100 % is in the last)."
    )
    small_group: bool = Field(description="Fewer than 5 marked booklets.")


class GroupsOut(BaseModel):
    by: Literal["subject", "paper", "year"]
    filter: AnalyticsFilterOut
    pass_percent: int
    groups: list[GroupOut]


class SlotOut(BaseModel):
    label: str = Field(description="The answer slot, e.g. 7 or 12.a, in paper order.")
    question_code: str
    max_marks: float
    answers: int = Field(description="Answers of marked booklets with an SME mark.")
    mean_percent: float | None = Field(description="SME mark as a percent of max, averaged.")
    zero_share: float | None = Field(description="Percent of those answers marked 0.")
    compared: int = Field(description="Answers that also had an AI mark.")
    changed_share: float | None = Field(
        description="Percent of the compared answers whose SME mark differs from the AI's."
    )
    small_group: bool


class QuestionAnalysisOut(BaseModel):
    paper_id: UUID
    version: int
    versions: list[int] = Field(description="Every frozen version, newest first.")
    title: str
    exam_code: str
    slots: list[SlotOut]


class AgreementOut(BaseModel):
    """AI-SME agreement for one subject; never per SME (D249)."""

    subject_id: UUID
    subject_name: str
    subject_code: str
    compared: int = Field(description="Answers with an AI and an SME mark.")
    mean_gap_percent: float | None = Field(
        description="Mean |AI - SME| as a percent of the answer's max, one decimal."
    )
    changed_share: float | None
    small_group: bool


class AgreementListOut(BaseModel):
    filter: AnalyticsFilterOut
    subjects: list[AgreementOut]


class PassPercentOut(BaseModel):
    pass_percent: int = Field(ge=1, le=100)
    default: int = Field(description="40 (D250).")


class PassPercentIn(BaseModel):
    pass_percent: int = Field(
        ge=1, le=100, description="A whole number from 1 to 100: at or above it passes."
    )


class WorkloadRowOut(BaseModel):
    """One SME (D258, D268): counts and days only, never marks."""

    user_id: UUID
    display_name: str
    status: Literal["active", "idle", "suspended"]
    open_units: int
    submitted_units: int
    frozen_units: int
    overdue_units: int
    booklets_pending: int = Field(description="Not approved, in open units (D209).")
    heavy_load: bool = Field(description="More than 100 pending booklets.")
    handed_in: int = Field(description="Submitted and frozen units with a submission.")
    on_time_rate: float | None = Field(
        description="Percent handed in by the due date (latest submission, UTC date; D240)."
    )
    average_turnaround_days: float | None = Field(
        description="Days from receiving a unit to its latest submission, one decimal (D240)."
    )


class WorkloadTotalsOut(BaseModel):
    open_units: int
    submitted_units: int
    frozen_units: int
    overdue_units: int
    booklets_pending: int
    handed_in: int
    on_time_rate: float | None = Field(description="Pooled over every unit handed in.")
    average_turnaround_days: float | None = Field(description="Pooled over every unit.")


class WorkloadOut(BaseModel):
    smes: list[WorkloadRowOut]
    totals: WorkloadTotalsOut


# --- the Governor's audit log (P42, D254) ------------------------------------------------------


class AuditGroupOut(BaseModel):
    key: Literal["access", "units", "marking", "content", "reports", "system"]
    label: str


class AuditActorOptionOut(BaseModel):
    key: str = Field(description="A user's id, `system` or `operator`: the `actor` filter.")
    name: str
    role: Literal["admin", "sme", "governor"] | None = Field(
        description="None for the system and the Tarn operator."
    )


class AuditOptionsOut(BaseModel):
    groups: list[AuditGroupOut]
    actors: list[AuditActorOptionOut]


class AuditEventOut(BaseModel):
    """One line of the log. There is no before/after, no booklet, student, roll number, mark
    or note here, by construction (D210, D254)."""

    id: UUID = Field(description="The event's id (also the tie-breaker of the paging).")
    at: datetime
    action: str = Field(description="The action's code, for filtering and tests.")
    label: str = Field(description="The action in the screen's words.")
    group: Literal["access", "units", "marking", "content", "reports", "system"]
    actor_kind: Literal["user", "system", "operator"]
    actor_id: UUID | None
    actor_name: str | None = Field(
        description="None for the system, a Tarn operator or a gone account."
    )
    actor_role: Literal["admin", "sme", "governor"] | None
    unit_code: str | None = Field(description="The unit the event concerns, if any.")
    content_code: str | None = Field(
        description="The question's, paper's (exam code) or subject's code of a content event; "
        "None once the item is deleted."
    )


class AuditEventsOut(BaseModel):
    events: list[AuditEventOut]
    next: str | None = Field(description="Pass as `before` for the next page; None at the end.")


# --- report requests (P43, D255) -------------------------------------------------------------

ReportPurposeName = Literal["naac", "nirf", "university", "other"]
ReportStateName = Literal["requested", "initiated", "declined", "withdrawn"]


class ReportRequestIn(_In):
    title: str = Field(min_length=1, max_length=120)
    purpose: ReportPurposeName
    scope: str = Field(
        min_length=1, max_length=500, description="What the report covers: subjects, exams."
    )
    period_from: date
    period_to: date
    needed_by: date | None = None
    note: str = Field(default="", max_length=500)


class ReportVersionIn(_In):
    expected_version: int = Field(ge=1, description="The version the request was loaded at.")


class ReportInitiateIn(ReportVersionIn):
    passed_to_name: str = Field(
        min_length=1, max_length=120, description="Who the filing was passed to (a name)."
    )
    passed_to_role: str | None = Field(default=None, max_length=120)


class ReportDeclineIn(ReportVersionIn):
    note: str = Field(min_length=1, max_length=500)


class ReportPersonOut(BaseModel):
    id: UUID
    name: str


class ReportRequestOut(BaseModel):
    id: UUID
    title: str
    purpose: ReportPurposeName
    scope: str
    period_from: date
    period_to: date
    needed_by: date | None
    note: str
    state: ReportStateName
    requested_by: ReportPersonOut
    requested_at: datetime
    passed_to_name: str | None = Field(description="Initiated: who the filing was passed to.")
    passed_to_role: str | None
    decline_note: str | None = Field(description="Declined: the admin's note.")
    closed_by: ReportPersonOut | None
    closed_at: datetime | None
    version: int
