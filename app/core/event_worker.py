import app.models  # noqa: F401 -- registers all models so FK targets resolve
import logging
import time
from datetime import datetime, timedelta

from sqlalchemy import or_, select

from app.core.db import SessionLocal
from app.core.handlers import registry
from app.models.event import Event

# Import handler modules here so their @on_event decorators run and
# populate the registry before the worker loop starts.
import app.handlers.employee_handlers  # noqa: F401

logger = logging.getLogger(__name__)

BACKOFF_BASE_SECONDS = 2
BACKOFF_MAX_SECONDS = 300


def backoff_seconds(attempts: int) -> int:
    """Wait before the next try: 2s, 4s, 8s, ... capped at 5 minutes."""
    if attempts < 1:
        return 0
    return min(BACKOFF_BASE_SECONDS * 2 ** min(attempts - 1, 20), BACKOFF_MAX_SECONDS)


def process_batch(session, batch_size: int = 10, now: datetime | None = None) -> int:
    """
    Process one batch of pending events. Returns how many rows were picked up.

    - Only event types that have a registered handler are selected, so events
      waiting for a future handler (e.g. attendance.clock_out) cannot fill the
      batch and starve everything else. They stay "pending", untouched.
    - A failed event is retried after an exponential backoff (next_attempt_at)
      and marked "failed" once attempts reach max_attempts.
    - Each handler runs in a savepoint, so a failure rolls back only that
      handler's writes. The whole batch is committed once at the end, which
      keeps the row locks held until every event in it is finished.
    """
    now = now or datetime.utcnow()
    handled_types = list(registry.keys())
    if not handled_types:
        return 0

    rows = session.execute(
        select(Event)
        .where(Event.status == "pending")
        .where(Event.event_type.in_(handled_types))
        .where(or_(Event.next_attempt_at.is_(None), Event.next_attempt_at <= now))
        .order_by(Event.created_at)
        .with_for_update(skip_locked=True)
        .limit(batch_size)
    ).scalars().all()

    for ev in rows:
        handler = registry[ev.event_type]
        try:
            with session.begin_nested():
                handler(session, ev.payload)
            ev.status = "done"
            ev.next_attempt_at = None
        except Exception:
            logger.exception("event %s (%s) failed", ev.id, ev.event_type)
            ev.attempts += 1
            if ev.attempts >= ev.max_attempts:
                ev.status = "failed"
                ev.next_attempt_at = None
            else:
                ev.next_attempt_at = now + timedelta(seconds=backoff_seconds(ev.attempts))

    session.commit()
    return len(rows)


def run_worker_loop(poll_interval_seconds: int = 5):
    print("event_worker: starting poll loop")
    while True:
        with SessionLocal() as session:
            count = process_batch(session)
            if count:
                print(f"event_worker: processed batch of {count}")
        time.sleep(poll_interval_seconds)


if __name__ == "__main__":
    run_worker_loop()
