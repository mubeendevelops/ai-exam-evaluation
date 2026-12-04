"""P44 item 2: the Governor portal's whole story, from two submitted units to analytics that
outlive a deleted paper, on the in-memory adapters (the PostgreSQL + MinIO run is in
``test_e2e_postgres.py``). See ``tarn_api.governor_journey``."""

from uuid import UUID

from fastapi.testclient import TestClient

from tarn_adapters.config import Settings
from tarn_adapters.stages import LocalStageRunner
from tarn_adapters.testing import scripted_stages
from tarn_api.admin_journey import JOURNEY_PAGE
from tarn_api.app import create_app
from tarn_api.governor_journey import GovernorJourney
from tarn_api.journey import Event, event_payload
from tarn_api.testing import MemoryBackends
from tarn_core.ids import BookletId, CollegeId, UnitId


def test_governor_portal_journey_from_submission_to_analytics() -> None:
    backends = MemoryBackends()
    mem = backends.mem
    app = create_app(
        Settings(_env_file=None, device="cpu", rate_limits_enabled=False), backends=backends
    )

    def process() -> None:
        errors = LocalStageRunner(scripted_stages(mem.blobs, JOURNEY_PAGE), mem).run(
            CollegeId(UUID(int=0)), BookletId(UUID(int=0))
        )
        assert errors == []

    def events(college: UUID) -> list[Event]:
        return [
            Event(e.action.value, e.booklet_id, event_payload(e.before, e.after))
            for e in mem.audit.events
            if e.college_id == college
        ]

    with TestClient(app) as client:
        journey = GovernorJourney(client, backends, process, events, mem.mailer)
        result = journey.run()

    assert journey.log.count("unit.submitted") == 3
    assert journey.log.count("unit.frozen") == 2
    assert journey.log.count("unit.returned") == 1
    # The frozen records hold every booklet; the deleted paper's figures came from them.
    for code in ("CT", "DB"):
        frozen = mem.units.frozen(result["college"], UnitId(UUID(result["units"][code])))
        assert frozen is not None
        assert {str(b.booklet_id) for b in frozen.booklets} == set(result["booklets"][code])
