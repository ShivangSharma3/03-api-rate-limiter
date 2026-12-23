"""Send a concurrent burst to a fresh local quota."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from uuid import uuid4

import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=20)
    args = parser.parse_args()
    if min(args.requests, args.workers) < 1:
        parser.error("Choose positive request and worker counts")
    with httpx.Client(base_url="http://127.0.0.1:8002", timeout=10, trust_env=False,
                      headers={"X-User-ID": uuid4().hex}) as client:
        config = client.get("/config").raise_for_status().json()

        def attempt(_):
            return client.post("/check/sliding-log?scope=user").status_code

        start = perf_counter()
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            statuses = Counter(pool.map(attempt, range(args.requests)))
        elapsed = perf_counter() - start
        print(f"{dict(statuses)} in {elapsed:.3f}s")
        if elapsed >= config["window_seconds"]:
            raise SystemExit("Burst crossed the window. Increase WINDOW_SECONDS and repeat.")
        expected = min(args.requests, config["limit"])
        if statuses[200] != expected or statuses[429] != args.requests - expected:
            raise SystemExit("Unexpected admission count")


if __name__ == "__main__":
    main()
