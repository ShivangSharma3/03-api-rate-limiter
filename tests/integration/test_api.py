from concurrent.futures import ThreadPoolExecutor

import fakeredis
import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError

from rate_limiter.api import create_app
from rate_limiter.policies import POLICIES
from rate_limiter.storage import RedisStore


def test_scopes_and_headers():
    with TestClient(create_app(1, 60, "")) as client:
        path = "/check/sliding-log"
        assert client.post(path).status_code == 200
        denied = client.post(path)
        assert denied.status_code == 429
        assert int(denied.headers["Retry-After"]) > 0
        assert denied.headers["X-RateLimit-Remaining"] == "0"
        assert client.post(path + "?scope=user").status_code == 422
        for name in ["alice", "bob"]:
            assert client.post(path + "?scope=user", headers={"X-User-ID": name}).status_code == 200
        assert client.post("/check/unknown").status_code == 422


def test_concurrent_burst():
    with TestClient(create_app(10, 60, "")) as client:
        with ThreadPoolExecutor(max_workers=10) as pool:
            codes = list(pool.map(lambda _: client.post("/check/sliding-log").status_code, range(100)))
        assert codes.count(200) == 10
        assert codes.count(429) == 90


@pytest.mark.parametrize("policy", POLICIES)
def test_shared_redis_quota(policy):
    server = fakeredis.FakeServer()
    stores = [RedisStore(fakeredis.FakeRedis(server=server), 2, 60000) for _ in range(2)]
    assert stores[0].check(policy, "alice").allowed
    assert stores[1].check(policy, "alice").allowed
    assert not stores[0].check(policy, "alice").allowed


def test_conflicting_snapshot_retries():
    client = fakeredis.FakeRedis()
    store = RedisStore(client, 1, 60000)
    commit = store.commit

    def race(keys, args):
        assert RedisStore(client, 1, 60000).check("sliding-log", "alice").allowed
        return commit(keys=keys, args=args)

    store.commit = race
    assert not store.check("sliding-log", "alice").allowed


def test_redis_failure(monkeypatch):
    def offline(*args, **kwargs):
        raise ConnectionError("offline")

    monkeypatch.setattr("redis.Redis.pipeline", offline)
    with TestClient(create_app(1, 10, "redis://localhost")) as client:
        assert client.post("/check/sliding-log").status_code == 503
