"""Pure timer math (build plan §7, tests focus "timer math").

Active time is the sum of the intervals between a start/resume event and the
next pause/stop event, plus the open interval up to ``now`` if the timer is
running. Everything here is a pure function over (event_type, occurred_at)
pairs so pause/resume edge cases and clock behavior are testable without a
database. Server timestamps only: the client never supplies a time (§13).
"""

from datetime import UTC, datetime

OPENING_EVENTS = frozenset({"start", "resume"})
CLOSING_EVENTS = frozenset({"pause", "stop"})


def active_seconds(events: list[tuple[str, datetime]], now: datetime, *, running: bool) -> int:
    """Active seconds for one timer's event stream.

    ``events`` are (event_type, occurred_at) in insertion order; ``running``
    says whether the timer is currently in a running state (an open interval
    counts up to ``now``). Paused intervals between sittings never count, so
    a solve can span many evenings (plan §7 multi-session).
    """
    total = 0
    opened: datetime | None = None
    for event_type, occurred_at in events:
        if event_type in OPENING_EVENTS:
            opened = occurred_at
        elif event_type in CLOSING_EVENTS and opened is not None:
            total += _interval(opened, occurred_at)
            opened = None
    if running and opened is not None:
        total += _interval(opened, now)
    return total


def _interval(started: datetime, ended: datetime) -> int:
    # Clamp at zero: server-side timestamps make negative intervals
    # impossible, but a clamp keeps the math total (and honest under skew).
    return max(0, int((ended - started).total_seconds()))


def now_utc() -> datetime:
    """The one clock the timing system trusts: server UTC."""
    return datetime.now(UTC)
