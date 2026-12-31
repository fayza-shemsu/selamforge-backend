import uuid
from datetime import datetime, timedelta

from sqlalchemy import select

from app.core import event_worker
from app.core.db import SessionLocal
from app.core.event_worker import backoff_seconds, process_batch
from app.models.event import Event


def _make_event(org_id, event_type, payload=None, max_attempts=3):
    with SessionLocal() as db:
        ev = Event(
            org_id=uuid.UUID(org_id),
            event_type=event_type,
            source_module="test",
            payload=payload or {},
            max_attempts=max_attempts,
        )
        db.add(ev)
        db.commit()
        return ev.id


def _get(event_id):
    with SessionLocal() as db:
        ev = db.get(Event, event_id)
        db.expunge(ev)
        return ev


def _run(now, batch_size=10):
    with SessionLocal() as db:
        return process_batch(db, batch_size=batch_size, now=now)


def _only_handler(monkeypatch, event_type, func):
    # isolate from real handlers and from leftover events of other tests
    monkeypatch.setattr(event_worker, "registry", {event_type: func})


def test_backoff_seconds_doubles_and_caps():
    assert backoff_seconds(0) == 0
    assert [backoff_seconds(n) for n in (1, 2, 3, 4)] == [2, 4, 8, 16]
    assert backoff_seconds(50) == 300


def test_failure_waits_then_retries_then_fails(tenants, monkeypatch):
    org_id = tenants.a.org_id
    etype = f"test.flaky.{uuid.uuid4().hex[:8]}"
    calls = []

    def flaky(session, payload):
        calls.append(1)
        raise RuntimeError("boom")

    _only_handler(monkeypatch, etype, flaky)
    event_id = _make_event(org_id, etype, max_attempts=3)
    t0 = datetime.utcnow()

    assert _run(t0) == 1
    ev = _get(event_id)
    assert (ev.status, ev.attempts) == ("pending", 1)
    assert ev.next_attempt_at == t0 + timedelta(seconds=2)

    assert _run(t0 + timedelta(seconds=1)) == 0  # still waiting
    assert len(calls) == 1

    assert _run(t0 + timedelta(seconds=2)) == 1
    ev = _get(event_id)
    assert (ev.status, ev.attempts) == ("pending", 2)
    assert ev.next_attempt_at == t0 + timedelta(seconds=2 + 4)

    assert _run(t0 + timedelta(seconds=6)) == 1
    ev = _get(event_id)
    assert (ev.status, ev.attempts) == ("failed", 3)
    assert len(calls) == 3

    assert _run(t0 + timedelta(hours=1)) == 0  # failed events are never retried


def test_success_marks_done(tenants, monkeypatch):
    etype = f"test.ok.{uuid.uuid4().hex[:8]}"
    _only_handler(monkeypatch, etype, lambda session, payload: None)
    event_id = _make_event(tenants.a.org_id, etype)

    assert _run(datetime.utcnow()) == 1
    ev = _get(event_id)
    assert ev.status == "done"
    assert ev.next_attempt_at is None


def test_failing_handler_rolls_back_its_writes_and_does_not_block_others(tenants, monkeypatch):
    org_id = tenants.a.org_id
    etype = f"test.mixed.{uuid.uuid4().hex[:8]}"
    side_type = f"test.side.{uuid.uuid4().hex[:8]}"

    def handler(session, payload):
        if payload.get("fail"):
            session.add(Event(org_id=uuid.UUID(org_id), event_type=side_type,
                              source_module="test", payload={}))
            session.flush()
            raise RuntimeError("boom")

    _only_handler(monkeypatch, etype, handler)
    bad = _make_event(org_id, etype, {"fail": True})
    good = _make_event(org_id, etype, {"fail": False})

    assert _run(datetime.utcnow()) == 2
    assert _get(bad).status == "pending"
    assert _get(good).status == "done"
    with SessionLocal() as db:
        leaked = db.execute(select(Event).where(Event.event_type == side_type)).scalars().all()
    assert leaked == []  # the failed handler's insert was rolled back


def test_events_without_handler_do_not_starve_handled_ones(tenants, monkeypatch):
    org_id = tenants.a.org_id
    stuck_type = f"test.nohandler.{uuid.uuid4().hex[:8]}"
    etype = f"test.handled.{uuid.uuid4().hex[:8]}"
    stuck = [_make_event(org_id, stuck_type) for _ in range(12)]
    _only_handler(monkeypatch, etype, lambda session, payload: None)
    event_id = _make_event(org_id, etype)

    assert _run(datetime.utcnow(), batch_size=10) == 1
    assert _get(event_id).status == "done"
    assert all(_get(i).status == "pending" for i in stuck)
