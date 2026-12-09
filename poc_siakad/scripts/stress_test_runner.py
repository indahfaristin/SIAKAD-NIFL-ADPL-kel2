"""[PENGUJIAN BEBAN] Stress Test Runner Async HTTP/1.1 (3.000 Req / 80 VU).

Memverifikasi secara empiris:
  - NFR-01 : Throughput >= 300 RPS
  - NFR-02 : Latency P95 <= 1.500 ms & 0% Error HTTP 500/504
  - NFR-04 : Zero Race Condition pada TIF304-A (enrolled=5 / capacity=5)

Jalankan: python -m poc_siakad.scripts.stress_test_runner http://127.0.0.1:8000
"""

import asyncio
from collections import Counter
import json
import math
import sys
import time
from urllib.parse import urlparse


def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = min(len(sorted_values) - 1, max(0, math.ceil((pct / 100.0) * len(sorted_values)) - 1))
    return sorted_values[idx]


class KeepAliveHTTPClient:
    """Klien HTTP/1.1 keep-alive ringan berbasis asyncio stdlib."""

    def __init__(self, host: str, port: int) -> None:
        self.host = host
        self.port = port
        self.reader: asyncio.StreamReader | None = None
        self.writer: asyncio.StreamWriter | None = None

    async def _ensure_connected(self) -> None:
        if self.writer is None or self.writer.is_closing():
            self.reader, self.writer = await asyncio.open_connection(self.host, self.port)

    async def request(
        self, method: str, path: str, body: dict | None = None, token: str | None = None
    ) -> tuple[int, dict]:
        await self._ensure_connected()
        assert self.reader is not None and self.writer is not None

        payload = json.dumps(body).encode("utf-8") if body is not None else b""
        headers = [
            f"{method} {path} HTTP/1.1",
            f"Host: {self.host}:{self.port}",
            "Connection: keep-alive",
        ]
        if token is not None:
            headers.append(f"Authorization: Bearer {token}")
        if body is not None:
            headers.append("Content-Type: application/json")
            headers.append(f"Content-Length: {len(payload)}")

        req_bytes = ("\r\n".join(headers) + "\r\n\r\n").encode("ascii") + payload
        self.writer.write(req_bytes)
        await self.writer.drain()

        status_line = await self.reader.readline()
        status_code = int(status_line.decode("latin-1").split(" ")[1])
        resp_headers: dict[str, str] = {}
        while True:
            line = await self.reader.readline()
            if not line or line in (b"\r\n", b"\n"):
                break
            decoded = line.decode("latin-1").rstrip("\r\n")
            if ":" in decoded:
                k, v = decoded.split(":", 1)
                resp_headers[k.strip().lower()] = v.strip()

        length = int(resp_headers.get("content-length", "0") or "0")
        resp_bytes = await self.reader.readexactly(length) if length > 0 else b"{}"
        return status_code, json.loads(resp_bytes.decode("utf-8"))

    async def close(self) -> None:
        if self.writer is not None:
            self.writer.close()
            try:
                await self.writer.wait_closed()
            except Exception:
                pass


async def run_load_test(
    base_url: str = "http://127.0.0.1:8000",
    total_requests: int = 3000,
    concurrency: int = 80,
) -> int:
    parsed = urlparse(base_url)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 8000

    setup_client = KeepAliveHTTPClient(host, port)
    # Reset state sebelum pengujian agar selalu bersih & konsisten saat direkam live
    await setup_client.request("POST", "/api/v1/demo/reset", body={})

    tokens: list[str] = []
    for idx in range(50):
        status, data = await setup_client.request(
            "POST",
            "/api/v1/auth/sso-token",
            body={"user_id": f"LOAD-{idx:03d}", "role": "student", "full_name": f"Load {idx}"},
        )
        if status != 200:
            raise RuntimeError(f"Gagal menerbitkan token: {status} {data}")
        tokens.append(data["access_token"])

    queue: asyncio.Queue[int] = asyncio.Queue()
    for i in range(total_requests):
        queue.put_nowait(i)

    latencies_ms: list[float] = []
    status_counts: Counter[int] = Counter()

    async def worker_loop() -> None:
        client = KeepAliveHTTPClient(host, port)
        try:
            while not queue.empty():
                req_idx = queue.get_nowait()
                t0 = time.perf_counter()
                if req_idx % 5 == 0:
                    token = tokens[req_idx % len(tokens)]
                    sc, _ = await client.request(
                        "POST",
                        "/api/v1/krs/enroll",
                        body={"class_id": "TIF304-A"},
                        token=token,
                    )
                else:
                    sc, _ = await client.request("GET", "/api/v1/krs/catalog")
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                status_counts[sc] += 1
        finally:
            await client.close()

    start = time.perf_counter()
    await asyncio.gather(*(worker_loop() for _ in range(concurrency)))
    duration_s = time.perf_counter() - start

    _, cat_data = await setup_client.request("GET", "/api/v1/krs/catalog")
    await setup_client.close()
    tif304 = next(c for c in cat_data["classes"] if c["class_id"] == "TIF304-A")

    latencies_ms.sort()
    rps = total_requests / duration_s
    p50 = percentile(latencies_ms, 50)
    p95 = percentile(latencies_ms, 95)
    p99 = percentile(latencies_ms, 99)
    max_ms = latencies_ms[-1] if latencies_ms else 0.0

    print("=== SIAKAD NIFL Stress Test Report (Kelompok 2 ADPL) ===")
    print(f"Total Requests   : {total_requests}")
    print(f"Concurrency (VU) : {concurrency}")
    print(f"Total Duration   : {duration_s:.3f} s")
    print(f"Throughput       : {rps:.2f} RPS (Target >= 300 RPS)")
    print(f"Latency P50      : {p50:.2f} ms")
    print(f"Latency P95      : {p95:.2f} ms (Target <= 1500.00 ms)")
    print(f"Latency P99      : {p99:.2f} ms")
    print(f"Latency Max      : {max_ms:.2f} ms")
    print(f"HTTP Statuses    : {dict(status_counts)}")
    print(
        f"Race Guard Check : TIF304-A enrolled={tif304['enrolled']} / capacity={tif304['capacity']}"
    )

    passed = (
        rps >= 300.0
        and p95 <= 1500.0
        and status_counts.get(500, 0) == 0
        and status_counts.get(504, 0) == 0
        and tif304["enrolled"] <= tif304["capacity"]
    )
    print(f"NFR Verdict      : {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"
    raise SystemExit(asyncio.run(run_load_test(base_url=url)))
