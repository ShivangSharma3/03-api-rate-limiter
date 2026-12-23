import pytest

from rate_limiter.policies import POLICIES
from rate_limiter.storage import MemoryStore, StorageUnavailable


@pytest.mark.parametrize("policy", POLICIES.values(), ids=POLICIES)
def test_retry_deadline(policy):
    state = {}
    assert [policy(state, 0, 3, 1000).remaining for _ in range(3)] == [2, 1, 0]
    denied = policy(state, 0, 3, 1000)
    assert not denied.allowed
    assert not policy(state, denied.retry_ms - 1, 3, 1000).allowed
    assert policy(state, denied.retry_ms, 3, 1000).allowed


def test_boundary_burst():
    for name in ("fixed-window", "sliding-log", "sliding-counter"):
        state = {}
        decide = POLICIES[name]
        assert decide(state, 999, 1, 1000).allowed
        assert decide(state, 1000, 1, 1000).allowed == (name == "fixed-window")


def test_idle_cleanup_and_capacity():
    ticks = [0]
    store = MemoryStore(1, 1000, lambda: ticks[0], max_keys=1)
    store.check("sliding-log", "a")
    with pytest.raises(StorageUnavailable):
        store.check("sliding-log", "b")
    ticks[0] = 2_000_000_000
    assert store.check("sliding-log", "b").allowed
