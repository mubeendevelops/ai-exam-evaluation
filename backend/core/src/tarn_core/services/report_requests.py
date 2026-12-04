"""Report requests (Stage H, P43; D255, D256, D260).

The Governor (``request_reports``) asks the admin for a report and may withdraw it while it
waits; the admin (``handle_report_requests``) marks it initiated, naming who it was passed to,
or declines it with a note. Both read every request of the college. Every write names the
version it was loaded at (``StaleWriteError`` otherwise, 409) and moves only a waiting request
(``IllegalTransitionError``, 409).

The audit log holds ids, the purpose code and whether a note was given, never the free texts
(O139). Each event writes a notice (the admin for a new request; the Governor for an answer)
and emails the same active people after the commit: title, purpose and dates only."""

from collections.abc import Sequence
from datetime import UTC, date

from tarn_core.domain.audit import AuditAction
from tarn_core.domain.common import JsonValue
from tarn_core.domain.notifications import NotificationKind
from tarn_core.domain.personas import Capability, can
from tarn_core.domain.report_request import (
    PURPOSE_LABELS,
    ReportPurpose,
    ReportRequest,
    ReportRequestState,
    normalise,
)
from tarn_core.domain.tenancy import Role, User
from tarn_core.errors import PermissionDeniedError, StaleWriteError
from tarn_core.ids import CollegeId, ReportRequestId, UserId
from tarn_core.ports.identity import EmailMessage, Mailer
from tarn_core.ports.repositories import (
    NotificationRepository,
    ReportRequestRepository,
    UserRepository,
)
from tarn_core.services._support import Runtime
from tarn_core.services.access import require
from tarn_core.services.notifications import Notices, active_with_role

STALE = "The request changed since it was loaded: reload it."

_S = ReportRequestState


class ReportRequestService:
    def __init__(
        self,
        *,
        requests: ReportRequestRepository,
        users: UserRepository,
        notifications: NotificationRepository,
        mailer: Mailer,
        runtime: Runtime,
    ) -> None:
        self._repo = requests
        self._users = users
        self._mailer = mailer
        self._rt = runtime
        self._notices = Notices(notifications, runtime)

    # --- reading -----------------------------------------------------------------------------

    def _reader(self, college_id: CollegeId, actor_id: UserId) -> User:
        user = self._users.get(college_id, actor_id)
        if can(user, Capability.REQUEST_REPORTS) or can(user, Capability.HANDLE_REPORT_REQUESTS):
            return user
        raise PermissionDeniedError("Your role cannot do this.")

    def list(
        self, college_id: CollegeId, actor_id: UserId, *, state: ReportRequestState | None = None
    ) -> Sequence[ReportRequest]:
        """Waiting requests first, then the newest first."""
        self._reader(college_id, actor_id)
        found = self._repo.list(college_id, state=state)
        newest = sorted(found, key=lambda r: (r.requested_at, str(r.id)), reverse=True)
        return sorted(newest, key=lambda r: not r.waiting)

    def get(
        self, college_id: CollegeId, actor_id: UserId, request_id: ReportRequestId
    ) -> ReportRequest:
        self._reader(college_id, actor_id)
        return self._repo.get(college_id, request_id)

    def waiting(self, college_id: CollegeId) -> int:
        """Requests the admin has not answered (the Governor's dashboard figure)."""
        return self._repo.count(college_id, _S.REQUESTED)

    # --- the Governor ------------------------------------------------------------------------

    def create(
        self,
        college_id: CollegeId,
        actor_id: UserId,
        *,
        title: str,
        purpose: ReportPurpose,
        scope: str,
        period_from: date,
        period_to: date,
        needed_by: date | None = None,
        note: str = "",
    ) -> ReportRequest:
        """``InvariantError`` for a field out of its limits."""
        require(self._users.get(college_id, actor_id), Capability.REQUEST_REPORTS)
        made = ReportRequest(
            id=self._rt.new_id(ReportRequestId),
            college_id=college_id,
            title=normalise(title),
            purpose=purpose,
            scope=normalise(scope),
            period_from=period_from,
            period_to=period_to,
            needed_by=needed_by,
            note=normalise(note),
            requested_by=actor_id,
            requested_at=self._rt.clock.now(),
        )
        self._repo.save(college_id, made)
        self._audit(college_id, actor_id, AuditAction.REPORT_REQUESTED, None, made)
        self._tell(made, NotificationKind.REPORT_REQUESTED, (Role.ADMIN,))
        return made

    def withdraw(
        self,
        college_id: CollegeId,
        actor_id: UserId,
        request_id: ReportRequestId,
        *,
        expected_version: int,
    ) -> ReportRequest:
        """No notice: the admin's inbox shows it withdrawn."""
        require(self._users.get(college_id, actor_id), Capability.REQUEST_REPORTS)
        found = self._load(college_id, request_id, expected_version)
        closed = found.closed(_S.WITHDRAWN, by=actor_id, at=self._rt.clock.now())
        self._repo.save(college_id, closed)
        self._audit(college_id, actor_id, AuditAction.REPORT_WITHDRAWN, found, closed)
        return closed

    # --- the admin ---------------------------------------------------------------------------

    def initiate(
        self,
        college_id: CollegeId,
        actor_id: UserId,
        request_id: ReportRequestId,
        *,
        passed_to_name: str,
        passed_to_role: str | None = None,
        expected_version: int,
    ) -> ReportRequest:
        require(self._users.get(college_id, actor_id), Capability.HANDLE_REPORT_REQUESTS)
        found = self._load(college_id, request_id, expected_version)
        role = normalise(passed_to_role or "") or None
        closed = found.closed(
            _S.INITIATED,
            by=actor_id,
            at=self._rt.clock.now(),
            passed_to_name=normalise(passed_to_name),
            passed_to_role=role,
        )
        self._repo.save(college_id, closed)
        self._audit(college_id, actor_id, AuditAction.REPORT_INITIATED, found, closed)
        self._tell(closed, NotificationKind.REPORT_INITIATED, (Role.GOVERNOR,))
        return closed

    def decline(
        self,
        college_id: CollegeId,
        actor_id: UserId,
        request_id: ReportRequestId,
        *,
        note: str,
        expected_version: int,
    ) -> ReportRequest:
        require(self._users.get(college_id, actor_id), Capability.HANDLE_REPORT_REQUESTS)
        found = self._load(college_id, request_id, expected_version)
        closed = found.closed(
            _S.DECLINED, by=actor_id, at=self._rt.clock.now(), decline_note=normalise(note)
        )
        self._repo.save(college_id, closed)
        self._audit(college_id, actor_id, AuditAction.REPORT_DECLINED, found, closed)
        self._tell(closed, NotificationKind.REPORT_DECLINED, (Role.GOVERNOR,))
        return closed

    # --- shared ------------------------------------------------------------------------------

    def _load(
        self, college_id: CollegeId, request_id: ReportRequestId, expected_version: int
    ) -> ReportRequest:
        found = self._repo.get(college_id, request_id)
        if found.version != expected_version:
            raise StaleWriteError(STALE)
        return found

    def _audit(
        self,
        college_id: CollegeId,
        actor_id: UserId,
        action: AuditAction,
        before: ReportRequest | None,
        after: ReportRequest,
    ) -> None:
        """Ids, the purpose code, the state and whether a note was given: never a free text."""
        note_given = bool(after.note) if before is None else after.decline_note is not None
        record: dict[str, JsonValue] = {
            "request_id": str(after.id),
            "purpose": after.purpose.value,
            "state": after.state.value,
            "version": after.version,
            "note_given": note_given,
        }
        if after.state is _S.INITIATED:
            record["role_given"] = after.passed_to_role is not None
        self._rt.record(
            college_id,
            actor_id,
            action,
            before=None
            if before is None
            else {
                "request_id": str(before.id),
                "state": before.state.value,
                "version": before.version,
            },
            after=record,
        )

    def _tell(
        self, request: ReportRequest, kind: NotificationKind, roles: tuple[Role, ...]
    ) -> None:
        told = active_with_role(self._users, request.college_id, roles)
        self._notices.report(request, kind, told)
        for user in told:
            self._mailer.send(_email(request, kind, user))


def _email(request: ReportRequest, kind: NotificationKind, to: User) -> EmailMessage:
    """Title, purpose and dates only (D260): never the scope, a note or the passed-to name."""
    purpose = PURPOSE_LABELS[request.purpose]
    day = (request.closed_at or request.requested_at).astimezone(UTC).date().isoformat()
    if kind is NotificationKind.REPORT_REQUESTED:
        subject = f"Tarn: the Governor asked for a {purpose} report"
        line = f"On {day} the Governor asked you to file a report."
        after = "Sign in to Tarn AI Evaluation and open Audit & External Reports to answer it."
    elif kind is NotificationKind.REPORT_INITIATED:
        subject = f"Tarn: your {purpose} report request was initiated"
        line = f"On {day} the admin marked your report request initiated."
        after = "Sign in to Tarn AI Evaluation to see who it was passed to."
    else:
        subject = f"Tarn: your {purpose} report request was declined"
        line = f"On {day} the admin declined your report request."
        after = "Sign in to Tarn AI Evaluation to read the admin's note."
    needed = request.needed_by.isoformat() if request.needed_by else "not given"
    return EmailMessage(
        to=to.email,
        subject=subject,
        text=(
            f"Hello {to.display_name},\n\n"
            f"{line}\n\n"
            f"Request: {request.title}\n"
            f"Purpose: {purpose}\n"
            f"Period: {request.period_from.isoformat()} to {request.period_to.isoformat()}\n"
            f"Needed by: {needed}\n\n"
            f"{after}"
        ),
    )


__all__ = ["STALE", "ReportRequestService"]
