import json
import time
from collections import OrderedDict
from threading import Lock

from redis.exceptions import RedisError

from .policies import POLICIES


class StorageUnavailable(Exception):
    """Quota state cannot be updated safely."""


class MemoryStore:
    def __init__(self, limit, window_ms, clock=time.monotonic_ns, max_keys=10000):
        self.limit = limit
        self.window = window_ms
        self.clock = clock
        self.max_keys = max_keys
        self.entries = OrderedDict()
        self.lock = Lock()

    def check(self, policy, identity):
        key = (policy, identity)
        with self.lock:
            now = self.clock() // 1_000_000
            while self.entries:
                oldest = next(iter(self.entries.values()))
                if oldest["seen"] + 2 * self.window > now:
                    break
                self.entries.popitem(last=False)
            if key not in self.entries and len(self.entries) >= self.max_keys:
                raise StorageUnavailable
            state = self.entries.setdefault(key, {})
            self.entries.move_to_end(key)
            state["seen"] = now
            return POLICIES[policy](state, now, self.limit, self.window)


# Compare the snapshot and store the new state in one Redis operation.
COMMIT = """
local current = redis.call('GET', KEYS[1])
if (current or '') ~= ARGV[1] then return 0 end
redis.call('SET', KEYS[1], ARGV[2], 'PX', ARGV[3])
return 1
"""


class RedisStore:
    def __init__(self, client, limit, window_ms):
        self.client = client
        self.limit = limit
        self.window = window_ms
        self.commit = client.register_script(COMMIT)

    def check(self, policy, identity):
        key = f"limits:v1:{self.limit}:{self.window}:{policy}:{identity}"
        try:
            for _ in range(32):
                with self.client.pipeline(transaction=True) as pipe:
                    raw, (seconds, microseconds) = pipe.get(key).time().execute()
                state = json.loads(raw) if raw else {}
                now = max(state.get("seen", 0), seconds * 1000 + microseconds // 1000)
                state["seen"] = now
                decision = POLICIES[policy](state, now, self.limit, self.window)
                if not decision.allowed:
                    return decision
                updated = json.dumps(state, separators=(",", ":"))
                if self.commit(keys=[key], args=[raw or "", updated, 2 * self.window]):
                    return decision
        except RedisError as exc:
            raise StorageUnavailable from exc
        raise StorageUnavailable
