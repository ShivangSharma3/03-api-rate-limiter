# API Rate Limiter

Open the [browser interface](http://127.0.0.1:8002/ui/) after starting the server. HTML, CSS and JavaScript live in `frontend/`. Choose a policy and send requests to observe quota usage.

Compare five request admission algorithms through a FastAPI service. Each POST consumes one unit of the selected quota. A full quota returns HTTP 429 and a retry delay.

## Run locally

Use Python 3.11 or newer from the repository root.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m uvicorn core.main:app --port 8002 --no-proxy-headers
```

Open [Swagger UI](http://127.0.0.1:8002/docs). Expand **POST /check/{policy}**, click **Try it out**, choose **sliding-log**, leave **scope** at **ip** and click **Execute** six times within ten seconds. The first five responses report 4, 3, 2, 1 and 0 remaining. The sixth returns 429. Wait for the number of seconds in Retry-After and try again.

For independent user quotas choose **user** and enter `alice` in **X-User-ID**. Switch to `bob` and compare their remaining counts.

```bash
curl -i -X POST 'http://127.0.0.1:8002/check/token-bucket?scope=user' -H 'X-User-ID: alice'
```

| Route | Result |
| --- | --- |
| GET /health | Process liveness |
| GET /config | Limit, window, policies and backend |
| POST /check/{policy} | 200 admitted, 429 denied, 422 invalid input, 503 storage unavailable |

The response includes `X-RateLimit-Limit` and `X-RateLimit-Remaining`. A denial includes `Retry-After` in whole seconds and `retry_after_ms` in the response body.

## Policy selection

| Policy | How capacity returns |
| --- | --- |
| fixed-window | Entire budget resets at aligned boundaries. |
| sliding-log | Each accepted timestamp leaves the rolling window individually. |
| sliding-counter | Previous window counts lose weight linearly. |
| token-bucket | Tokens refill continuously up to the burst limit. |
| leaky-bucket | A meter drains continuously and rejects overflow. |

## Storage and configuration

```mermaid
flowchart LR
  Client --> API[FastAPI]
  API --> Store{Quota state}
  Store --> Memory[Process lock]
  Store --> Redis[Redis snapshot and Lua commit]
  Memory --> Policy[Policy decision]
  Redis --> Policy
```

Set `RATE_LIMIT` (default 5, range 1–10000) and `WINDOW_SECONDS` (default 10, range 1–86400) before starting Uvicorn. Memory mode supports one worker and resets on restart. Set `REDIS_URL` to share state across processes. Run `docker compose up --build` to start the API and Redis together on the same API port.

This is a local learning service. Each policy and scope has a separate quota. The demo trusts a caller-supplied user ID. For enforcement, choose the policy on the server and derive identity from authenticated requests. IP scope uses the connection address, which may represent a proxy or multiple clients.

## Tests and concurrent benchmark

```bash
python -m pytest -q
RATE_LIMIT=100 WINDOW_SECONDS=60 python -m uvicorn core.main:app --port 8002 --no-proxy-headers
```

With that server running, execute `./.venv/bin/python -m benchmarks.burst` in a second terminal at the project root. It issues 1,000 requests through 20 threads using a fresh user and sliding-log. It checks that 100 are admitted and 900 denied within one window.

## Source layout

| Path | Purpose |
| --- | --- |
| core/main.py | ASGI entry point |
| rate_limiter/api.py | HTTP, settings, identity and response headers |
| rate_limiter/policies.py | Algorithms and admission decision |
| rate_limiter/storage.py | Locking, cleanup and Redis conflict handling |
| tests/unit/ | Deterministic time and boundary checks |
| tests/integration/ | HTTP and simulated Redis tests |
| benchmarks/burst.py | Live HTTP concurrency check |
