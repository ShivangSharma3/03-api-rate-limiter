"""All times use integer milliseconds. Each call owns its state dictionary."""

from dataclasses import dataclass
from math import ceil


@dataclass(frozen=True)
class Decision:
    allowed: bool
    remaining: int
    retry_ms: int = 0


def fixed_window(state, now, limit, window):
    period, offset = divmod(now, window)
    if state.get("period") != period:
        state.update(period=period, count=0)
    if state["count"] >= limit:
        return Decision(False, 0, window - offset)
    state["count"] += 1
    return Decision(True, limit - state["count"])


def sliding_log(state, now, limit, window):
    timestamps = [t for t in state.get("timestamps", []) if t > now - window]
    state["timestamps"] = timestamps
    if len(timestamps) >= limit:
        return Decision(False, 0, timestamps[0] + window - now)
    timestamps.append(now)
    return Decision(True, limit - len(timestamps))


def sliding_counter(state, now, limit, window):
    period, offset = divmod(now, window)
    if period != state.get("period"):
        previous = state.get("count", 0) if state.get("period") == period - 1 else 0
        state.update(period=period, previous=previous, count=0)
    previous, current = state["previous"], state["count"]
    # Round the weighted estimate up so an admitted request fits the budget.
    estimated = current + ceil(previous * (window - offset) / window)
    if estimated >= limit:
        if current == limit:
            delay = window - offset + ceil(window / limit)
        else:
            delay = window - offset - (limit - current - 1) * window // previous
        return Decision(False, 0, delay)
    state["count"] += 1
    return Decision(True, limit - estimated - 1)


def token_bucket(state, now, limit, window):
    # One token costs 'window' units. Each millisecond adds 'limit' units.
    capacity = limit * window
    elapsed = now - state.get("last", now)
    tokens = min(capacity, state.get("tokens", capacity) + elapsed * limit)
    state.update(last=now, tokens=tokens)
    if tokens < window:
        return Decision(False, 0, ceil((window - tokens) / limit))
    state["tokens"] -= window
    return Decision(True, state["tokens"] // window)


def leaky_bucket(state, now, limit, window):
    # A meter rejects overflow immediately. There is no background work queue.
    capacity = limit * window
    elapsed = now - state.get("last", now)
    level = max(0, state.get("level", 0) - elapsed * limit)
    state.update(last=now, level=level)
    if level + window > capacity:
        return Decision(False, 0, ceil((level + window - capacity) / limit))
    state["level"] += window
    return Decision(True, (capacity - state["level"]) // window)


POLICIES = {
    "fixed-window": fixed_window,
    "sliding-log": sliding_log,
    "sliding-counter": sliding_counter,
    "token-bucket": token_bucket,
    "leaky-bucket": leaky_bucket,
}
