"""Async load test script for Samarth AI chat endpoints."""

from __future__ import annotations

import argparse
import asyncio
from collections import Counter
import time

import httpx


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    low = int(rank)
    high = min(len(sorted_values) - 1, low + 1)
    weight = rank - low
    return sorted_values[low] * (1.0 - weight) + sorted_values[high] * weight


async def _send_one(
    client: httpx.AsyncClient,
    semaphore: asyncio.Semaphore,
    url: str,
    question: str,
    stream: bool,
) -> tuple[int, float, str | None]:
    async with semaphore:
        started = time.perf_counter()
        try:
            if stream:
                async with client.stream("POST", url, json={"question": question}) as resp:
                    await resp.aread()
                    elapsed_ms = (time.perf_counter() - started) * 1000
                    return resp.status_code, elapsed_ms, None
            resp = await client.post(url, json={"question": question})
            elapsed_ms = (time.perf_counter() - started) * 1000
            return resp.status_code, elapsed_ms, None
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - started) * 1000
            return 0, elapsed_ms, str(exc)


async def run_load_test(
    url: str,
    total_requests: int,
    concurrency: int,
    question: str,
    stream: bool,
    timeout: float,
) -> int:
    semaphore = asyncio.Semaphore(max(1, concurrency))
    async with httpx.AsyncClient(timeout=timeout) as client:
        tasks = [
            _send_one(client, semaphore, url, question, stream)
            for _ in range(total_requests)
        ]
        results = await asyncio.gather(*tasks)

    latencies = sorted(latency for _, latency, _ in results)
    statuses = Counter(status for status, _, _ in results)
    errors = sum(1 for status, _, err in results if err is not None or status >= 400)
    rate_limited = statuses.get(429, 0)
    p50 = _percentile(latencies, 50)
    p95 = _percentile(latencies, 95)

    print(f"Target:        {url}")
    print(f"Requests:      {total_requests} (concurrency={concurrency})")
    print(f"Status counts: {dict(statuses)}")
    print(f"429 responses: {rate_limited}")
    print(f"Error rate:    {errors / total_requests:.2%} ({errors}/{total_requests})")
    print(f"p50 latency:   {p50:.1f} ms")
    print(f"p95 latency:   {p95:.1f} ms")
    print(f"max latency:   {latencies[-1] if latencies else 0.0:.1f} ms")
    return 1 if errors == total_requests else 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Load test Samarth AI chat API.")
    parser.add_argument("--url", default="http://127.0.0.1:8000/api/v1/chat")
    parser.add_argument("-n", "--requests", type=int, default=20)
    parser.add_argument("-c", "--concurrency", type=int, default=8)
    parser.add_argument("--question", default="How do I import students?")
    parser.add_argument("--stream", action="store_true")
    parser.add_argument("--timeout", type=float, default=120.0)
    args = parser.parse_args()

    raise SystemExit(
        asyncio.run(
            run_load_test(
                url=args.url,
                total_requests=args.requests,
                concurrency=args.concurrency,
                question=args.question,
                stream=args.stream,
                timeout=args.timeout,
            )
        )
    )


if __name__ == "__main__":
    main()
