#!/usr/bin/env python3
"""Allo pilot-scale load test.

Simulates realistic pilot traffic against a running Allo instance and reports
latency percentiles and error rates against the launch SLOs
(core API p95 <= 2s, 5xx rate < 1% — docs/OPERATIONS_RUNBOOK.md §5).

Default profile is read-heavy and makes NO AI-provider calls, so it is safe to
run repeatedly (no provider tokens burned). Pass --chat-ratio 0.02 to add a
small share of real chat requests.

Usage:
    python scripts/load_test.py                          # localhost:8000, 50 users, 5 min
    python scripts/load_test.py --base-url https://test.example \
        --users 50 --duration 300 --ramp 30 --output loadtest-results.json

Exit code 0 when the pilot-scale SLOs hold; 1 otherwise.
Requires httpx (already a project dependency). Stdlib otherwise.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import string
import sys
import time
from collections import Counter

import httpx

LEVELS = ["a1", "a2", "b1", "b2"]
EXAM_SKILLS = ["tef/reading", "tef/listening", "tcf/reading", "tcf/listening"]

# Read-heavy pilot mix (no AI calls). weights are relative.
UNAUTHED_MIX = [
    (2, ("GET", "/")),
    (1, ("GET", "/learn/french-for-canada")),
    (2, ("GET", "/api/learn/courses")),
    (1, ("GET", "/api/exam/formats")),
    (1, ("GET", "/api/plans")),
    (1, ("GET", "/health")),
]
AUTHED_MIX = [
    (2, ("GET", "/api/learn/courses/{level}")),
    (2, ("GET", "/api/learn/courses/{level}/lessons/{lesson_id}")),
    (1, ("GET", "/api/progress")),
    (1, ("GET", "/api/exam/practice/{skill}")),
    (1, ("GET", "/api/user")),
    (1, ("GET", "/api/flashcards")),
]


def _rand_name(prefix: str) -> str:
    suffix = "".join(random.choices(string.ascii_lowercase + string.digits, k=10))
    return f"{prefix}_{suffix}"


class Recorder:
    def __init__(self) -> None:
        self.latencies: list[float] = []
        self.statuses: Counter[int] = Counter()
        self.errors: list[str] = []

    def record(self, label: str, status: int, seconds: float, error: str | None) -> None:
        self.statuses[status] += 1
        self.latencies.append(seconds)
        if error:
            self.errors.append(f"{label}: {error}")

    def summary(self) -> dict:
        lat = sorted(self.latencies)

        def pct(p: float) -> float:
            return round(lat[min(int(len(lat) * p), len(lat) - 1)], 4) if lat else 0.0

        total = sum(self.statuses.values())
        errors_5xx = sum(n for s, n in self.statuses.items() if s >= 500)
        return {
            "total_requests": total,
            "status_counts": dict(sorted(self.statuses.items())),
            "error_rate_5xx": round(errors_5xx / total, 5) if total else 1.0,
            "p50_s": pct(0.50),
            "p95_s": pct(0.95),
            "p99_s": pct(0.99),
            "first_errors": self.errors[:10],
        }


async def _do(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    rec: Recorder,
    label: str,
    **kwargs,
) -> httpx.Response | None:
    start = time.perf_counter()
    try:
        resp = await client.request(method, url, **kwargs)
        rec.record(label, resp.status_code, time.perf_counter() - start, None)
        return resp
    except Exception as exc:  # noqa: BLE001 - load test must not die on one request
        rec.record(label, 0, time.perf_counter() - start, f"{type(exc).__name__}: {exc}")
        return None


async def _vuser(
    client: httpx.AsyncClient,
    base: str,
    rec: Recorder,
    stop_at: float,
    chat_ratio: float,
    ramp_s: float,
) -> None:
    # stagger starts across the ramp window
    await asyncio.sleep(random.uniform(0, ramp_s) if ramp_s > 0 else 0.0)
    username = _rand_name("load")
    email = f"{username}@loadtest.invalid"
    password = "".join(random.choices(string.ascii_letters + string.digits, k=18)) + "Aa1!"

    r = await _do(client, "POST", f"{base}/api/auth/signup", rec, "signup",
                  json={"username": username, "email": email, "password": password})
    if not r or r.status_code >= 400:
        # fall back to login with a shared test account? no — pilot test creates
        # its own; skip authed path for this user if signup failed (rate limit).
        authed = False
    else:
        r = await _do(client, "POST", f"{base}/api/auth/login", rec, "login",
                      json={"username": username, "password": password})
        authed = bool(r and r.status_code < 400)

    level = random.choice(LEVELS)
    lesson_id = None
    if authed:
        r = await _do(client, "GET", f"{base}/api/learn/courses/{level}", rec, "course_detail")
        if r and r.status_code < 400:
            try:
                lessons = (r.json().get("lessons") or [{}])[0].get("id")
                lesson_id = lessons
            except Exception:
                lesson_id = None

    weights_unauthed = [w for w, _ in UNAUTHED_MIX]
    weights_authed = [w for w, _ in AUTHED_MIX]

    while time.time() < stop_at:
        if authed and random.random() < 0.8:
            w, (method, path) = random.choices(AUTHED_MIX, weights=weights_authed)[0]
            url = base + path.format(
                level=level,
                lesson_id=lesson_id or "first",
                skill=random.choice(EXAM_SKILLS),
            )
        else:
            w, (method, path) = random.choices(UNAUTHED_MIX, weights=weights_unauthed)[0]
            url = base + path

        await _do(client, method, url, rec, f"{method} {path[:40]}")

        # optional real AI chat traffic (costs provider tokens)
        if authed and chat_ratio > 0 and random.random() < chat_ratio:
            await _do(client, "POST", f"{base}/api/chat", rec, "chat",
                      json={"message": "What is the difference between 'bonjour' and 'salut'?",
                            "conversation_id": None})

        await asyncio.sleep(random.uniform(0.5, 3.0))  # think time


async def run(args: argparse.Namespace) -> dict:
    rec = Recorder()
    limits = httpx.Limits(max_connections=args.users + 10, max_keepalive_connections=args.users)
    timeout = httpx.Timeout(30.0, connect=10.0)
    async with httpx.AsyncClient(limits=limits, timeout=timeout, follow_redirects=True) as client:
        # preflight: refuse to run against a dead target
        r = await _do(client, "GET", f"{args.base_url}/health", rec, "preflight")
        if not r or r.status_code != 200:
            print(f"FAIL: preflight /health did not return 200 ({r.status_code if r else 'no response'})",
                  file=sys.stderr)
            sys.exit(2)
        rec.latencies.clear()
        rec.statuses.clear()
        rec.errors.clear()

        stop_at = time.time() + args.duration
        print(f"Load test: {args.users} users → {args.base_url} for {args.duration}s "
              f"(ramp {args.ramp}s, chat_ratio {args.chat_ratio})")
        tasks = [
            asyncio.create_task(_vuser(client, args.base_url, rec, stop_at, args.chat_ratio, args.ramp))
            for _i in range(args.users)
        ]
        await asyncio.gather(*tasks)

    result = rec.summary()
    result["config"] = {
        "base_url": args.base_url, "users": args.users, "duration_s": args.duration,
        "ramp_s": args.ramp, "chat_ratio": args.chat_ratio,
    }
    result["rps"] = round(result["total_requests"] / args.duration, 2)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--users", type=int, default=50, help="concurrent virtual users (pilot scale)")
    parser.add_argument("--duration", type=int, default=300, help="steady-state seconds after ramp")
    parser.add_argument("--ramp", type=int, default=30, help="ramp-up seconds")
    parser.add_argument("--chat-ratio", type=float, default=0.0,
                        help="fraction of authed requests that hit the real AI provider (0 = none)")
    parser.add_argument("--output", help="write the JSON summary to this path")
    args = parser.parse_args()

    result = asyncio.run(run(args))
    print(json.dumps(result, indent=2))
    if args.output:
        with open(args.output, "w") as fh:
            json.dump(result, fh, indent=2)

    p95_ok = result["p95_s"] <= 2.0
    err_ok = result["error_rate_5xx"] < 0.01
    print(f"\nSLO check: p95 {result['p95_s']}s <= 2s: {'PASS' if p95_ok else 'FAIL'}; "
          f"5xx rate {result['error_rate_5xx']:.2%} < 1%: {'PASS' if err_ok else 'FAIL'}")
    return 0 if (p95_ok and err_ok) else 1


if __name__ == "__main__":
    sys.exit(main())
