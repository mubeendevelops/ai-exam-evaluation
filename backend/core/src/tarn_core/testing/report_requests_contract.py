"""Report requests (P43, D255) on one scenario, for every backend: the in-memory adapters and
PostgreSQL must keep, list, count and answer requests alike, refuse a stale or second answer,
and write the same notices (about the request, not a unit).

Test code that lives in the package so adapters can reuse it."""

from datetime import date

from tarn_core.domain.notifications import NotificationKind
from tarn_core.domain.report_request import ReportPurpose, ReportRequest, ReportRequestState
from tarn_core.domain.tenancy import Role, User
from tarn_core.errors import NotFoundError, StaleWriteError
from tarn_core.ids import CollegeId, UserId
from tarn_core.ports.repositories import ReportRequestRepository
from tarn_core.testing.builders import Backend, CollegeFixture, make_services
from tarn_core.testing.memory_identity import MemoryMailer

FREE_TEXTS = {
    "title": "Synthetic NAAC criterion two figures",
    "scope": "Synthetic scope: every subject of the second year",
    "note": "Synthetic note: the principal wants it early",
    "passed_to": "Synthetic Coordinator Name",
    "role": "Synthetic NAAC coordinator",
    "decline": "Synthetic decline: filed already last month",
}
"""Free texts the tests look for where they must never appear (audit, notices, emails)."""

S = ReportRequestState


def check_lifecycle(mem: Backend, college: CollegeFixture) -> ReportRequest:
    """Returns the first request (initiated)."""
    cid = college.id
    governor = User(
        id=UserId(mem.ids.new()),
        college_id=cid,
        display_name="Contract Governor",
        email=f"governor.{str(cid)[:8]}@example.test",
        role=Role.GOVERNOR,
    )
    mem.users.save(cid, governor)
    mail = MemoryMailer()
    rr = make_services(mem, mailer=mail).report_requests

    def ask(purpose: ReportPurpose) -> ReportRequest:
        return rr.create(
            cid,
            governor.id,
            title=FREE_TEXTS["title"],
            purpose=purpose,
            scope=FREE_TEXTS["scope"],
            period_from=date(2026, 7, 1),
            period_to=date(2026, 12, 31),
            needed_by=date(2027, 1, 15),
            note=FREE_TEXTS["note"],
        )

    first = ask(ReportPurpose.NAAC)
    assert mem.report_requests.get(cid, first.id) == first
    second = ask(ReportPurpose.NIRF)
    third = ask(ReportPurpose.UNIVERSITY)
    assert [r.id for r in mem.report_requests.list(cid)] == [first.id, second.id, third.id]
    assert mem.report_requests.count(cid, S.REQUESTED) == 3

    done = rr.initiate(
        cid,
        college.admin.id,
        first.id,
        passed_to_name=FREE_TEXTS["passed_to"],
        passed_to_role=FREE_TEXTS["role"],
        expected_version=1,
    )
    assert mem.report_requests.get(cid, first.id) == done
    no = rr.decline(
        cid, college.admin.id, second.id, note=FREE_TEXTS["decline"], expected_version=1
    )
    assert mem.report_requests.get(cid, second.id) == no
    # A second answer to the same version loses (two admins at once).
    late = second.closed(S.WITHDRAWN, by=governor.id, at=mem.runtime.clock.now())
    try:
        mem.report_requests.save(cid, late)
    except StaleWriteError:
        pass
    else:
        raise AssertionError("a second answer was stored")
    assert mem.report_requests.get(cid, second.id) == no
    assert mem.report_requests.count(cid, S.REQUESTED) == 1
    assert [r.id for r in mem.report_requests.list(cid, state=S.REQUESTED)] == [third.id]

    # Waiting first, then the newest (the service's order).
    assert next(r.id for r in rr.list(cid, governor.id)) == third.id

    # Notices: three to the admin, two to the Governor, each about its request.
    notices = mem.notifications.page(cid, college.admin.id, limit=50).items
    assert sorted(n.kind for n in notices) == [NotificationKind.REPORT_REQUESTED] * 3
    told = mem.notifications.page(cid, governor.id, limit=50).items
    assert {(n.kind, n.report_request_id) for n in told} == {
        (NotificationKind.REPORT_INITIATED, first.id),
        (NotificationKind.REPORT_DECLINED, second.id),
    }
    assert all(n.unit_id is None for n in (*notices, *told))
    assert len(mail.sent) == 5
    return done


def check_isolated(
    repo: ReportRequestRepository, college_id: CollegeId, made: ReportRequest
) -> None:
    """Asked as ``college_id`` (another college than ``made``'s): nothing to see."""
    assert repo.list(college_id) == []
    assert repo.count(college_id, S.INITIATED) == 0
    try:
        repo.get(college_id, made.id)
    except NotFoundError:
        pass
    else:
        raise AssertionError("another college's request was found")


__all__ = ["FREE_TEXTS", "check_isolated", "check_lifecycle"]
