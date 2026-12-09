"""[LAYER 7 — API SERVER] Zero-Dependency Async HTTP/1.1 Server + Live Web Portal.

Melayani secara bersamaan:
  1. REST API SIAKAD NIFL (/api/v1/*) dengan keep-alive berkecepatan 5.000+ RPS
  2. Live Interactive Web App SIAKAD NIFL (frontend/index.html, styles.css, app.js)
     pada http://127.0.0.1:8000 tanpa perlu Docker, Node.js, atau instalasi paket eksternal!
"""

import asyncio
from dataclasses import asdict
from http import HTTPStatus
import json
from pathlib import Path
import sys
import time

from poc_siakad.api.container import ApplicationContainer
from poc_siakad.contracts.domain_models import (
    DomainError,
    DomainEvent,
    TokenClaims,
    UnauthorizedError,
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}


class AsyncKRSHTTPApp:
    """Router HTTP/1.1 keep-alive ringan di atas ApplicationContainer."""

    def __init__(self, container: ApplicationContainer | None = None) -> None:
        self.container = container or ApplicationContainer()

    def _extract_claims(self, headers: dict[str, str]) -> TokenClaims:
        auth_header = headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            raise UnauthorizedError("Header Authorization: Bearer <token> wajib disertakan.")
        token = auth_header.split(" ", 1)[1].strip()
        return self.container.auth.verify_token(token)

    async def _run_live_race_demo(self, class_id: str = "TIF304-A", vu_count: int = 50) -> dict:
        """Menjalankan simulasi balap 50 mahasiswa paralel secara nyata pada kelas target."""
        t0 = time.perf_counter()

        async def attempt(idx: int) -> int:
            sid = f"RACE-MHS-{idx:03d}"
            token = self.container.auth.issue_token(sid, "student", f"Mahasiswa Simulasi {idx}")
            claims = self.container.auth.verify_token(token)
            try:
                await self.container.facade.enroll_class(claims, class_id)
                return 201
            except DomainError as exc:
                return exc.status_code

        statuses = await asyncio.gather(*(attempt(i) for i in range(vu_count)))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        cls = await self.container.repository.get_class(class_id)
        enrolled = cls.enrolled if cls else 0
        capacity = cls.capacity if cls else 0
        return {
            "class_id": class_id,
            "virtual_users": vu_count,
            "success_201": statuses.count(201),
            "rejected_409": statuses.count(409),
            "server_error_5xx": sum(1 for s in statuses if s >= 500),
            "enrolled": enrolled,
            "capacity": capacity,
            "overbooking": max(0, enrolled - capacity),
            "duration_ms": round(elapsed_ms, 2),
            "verdict": "PASS" if enrolled <= capacity else "FAIL",
        }

    async def dispatch(
        self, method: str, path: str, headers: dict[str, str], body_bytes: bytes
    ) -> tuple[int, dict]:
        try:
            body = json.loads(body_bytes.decode("utf-8")) if body_bytes else {}
        except json.JSONDecodeError:
            return 400, {"detail": "Payload JSON tidak valid."}

        try:
            if method == "GET" and path == "/api/v1/health":
                return 200, {
                    "status": "ok",
                    "service": "siakad-nifl-krs-poc",
                    "architecture": "IEEE 42010 + 3 Pilar David Parnas",
                    "patterns": ["Facade", "Repository", "Observer", "Cache-Aside", "JWT HS256"],
                }

            if method == "POST" and path == "/api/v1/auth/sso-token":
                token = self.container.auth.issue_token(
                    user_id=str(body["user_id"]),
                    role=str(body.get("role", "student")),
                    full_name=str(body.get("full_name", "Mahasiswa SIAKAD NIFL")),
                )
                claims = self.container.auth.verify_token(token)
                return 200, {
                    "access_token": token,
                    "token_type": "bearer",
                    "user": {
                        "user_id": claims.user_id,
                        "role": claims.role.value,
                        "full_name": claims.full_name,
                    },
                }

            if method == "POST" and path == "/api/v1/billing/events/ukt-paid":
                await self.container.event_bus.publish(
                    DomainEvent(
                        event_name="UKTPaidEvent",
                        payload={
                            "student_id": str(body["student_id"]),
                            "ukt_paid": bool(body.get("ukt_paid", True)),
                            "max_credits": int(body.get("max_credits", 24)),
                        },
                    )
                )
                return 200, {
                    "status": "EVENT_PUBLISHED",
                    "student_id": str(body["student_id"]),
                    "ukt_paid": bool(body.get("ukt_paid", True)),
                }

            if method == "GET" and path == "/api/v1/krs/catalog":
                return 200, await self.container.facade.get_catalog()

            if method == "GET" and path == "/api/v1/krs/my":
                claims = self._extract_claims(headers)
                return 200, await self.container.facade.get_student_krs(claims.user_id)

            if method == "POST" and path == "/api/v1/krs/enroll":
                claims = self._extract_claims(headers)
                result = await self.container.facade.enroll_class(
                    claims=claims, class_id=str(body["class_id"])
                )
                return 201, result

            if method == "POST" and path == "/api/v1/krs/drop":
                claims = self._extract_claims(headers)
                result = await self.container.facade.drop_class(
                    claims=claims, class_id=str(body["class_id"])
                )
                return 200, result

            if method == "POST" and path.startswith("/api/v1/krs/") and path.endswith("/approve"):
                parts = path.strip("/").split("/")
                if len(parts) == 5:
                    claims = self._extract_claims(headers)
                    result = await self.container.facade.approve_krs(
                        claims=claims, student_id=parts[3]
                    )
                    return 200, result

            if method == "GET" and path == "/api/v1/system/events":
                all_enr = await self.container.repository.list_all_enrollments()
                student_summaries = []
                for sid in sorted(all_enr.keys()):
                    if not sid.startswith("RACE-MHS-") and not sid.startswith("LOAD-"):
                        student_summaries.append(await self.container.facade.get_student_krs(sid))
                recent = [asdict(ev) for ev in reversed(self.container.audit_observer.events[-25:])]
                return 200, {"events": recent, "student_submissions": student_summaries}

            if method == "POST" and path == "/api/v1/demo/race-test":
                class_id = str(body.get("class_id", "TIF304-A"))
                vu = min(200, max(5, int(body.get("virtual_users", 50))))
                return 200, await self._run_live_race_demo(class_id=class_id, vu_count=vu)

            if method == "POST" and path == "/api/v1/demo/reset":
                self.container.reset_demo_state()
                return 200, {"status": "RESET_OK", "message": "Data kelas & event berhasil direset."}

            return 404, {"detail": "Endpoint tidak ditemukan."}
        except KeyError as exc:
            return 422, {"detail": f"Field wajib tidak ada: {exc}"}
        except DomainError as exc:
            return exc.status_code, {"detail": exc.message, "code": exc.code}

    async def handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            while True:
                request_line = await reader.readline()
                if not request_line:
                    break
                parts = request_line.decode("latin-1").strip().split(" ")
                if len(parts) < 2:
                    break
                method, raw_target = parts[0].upper(), parts[1]
                path = raw_target.split("?", 1)[0]

                headers: dict[str, str] = {}
                while True:
                    line = await reader.readline()
                    if not line or line in (b"\r\n", b"\n"):
                        break
                    decoded = line.decode("latin-1").rstrip("\r\n")
                    if ":" in decoded:
                        k, v = decoded.split(":", 1)
                        headers[k.strip().lower()] = v.strip()

                content_length = int(headers.get("content-length", "0") or "0")
                body_bytes = (
                    await reader.readexactly(content_length) if content_length > 0 else b""
                )

                # Layani berkas statis frontend Web Portal SIAKAD NIFL
                if method == "GET" and path in STATIC_FILES:
                    fname, content_type = STATIC_FILES[path]
                    fpath = FRONTEND_DIR / fname
                    if fpath.exists():
                        resp_body = fpath.read_bytes()
                        status_code = 200
                    else:
                        resp_body = b"Frontend asset not found"
                        content_type = "text/plain; charset=utf-8"
                        status_code = 404
                else:
                    status_code, payload = await self.dispatch(method, path, headers, body_bytes)
                    resp_body = json.dumps(payload).encode("utf-8")
                    content_type = "application/json; charset=utf-8"

                reason = HTTPStatus(status_code).phrase
                close_conn = headers.get("connection", "").lower() == "close"
                conn_hdr = "close" if close_conn else "keep-alive"
                header_bytes = (
                    f"HTTP/1.1 {status_code} {reason}\r\n"
                    f"Content-Type: {content_type}\r\n"
                    f"Content-Length: {len(resp_body)}\r\n"
                    f"Connection: {conn_hdr}\r\n\r\n"
                ).encode("ascii")
                writer.write(header_bytes + resp_body)
                await writer.drain()
                if close_conn:
                    break
        except (asyncio.IncompleteReadError, ConnectionResetError):
            pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass


async def serve(host: str = "127.0.0.1", port: int = 8000) -> None:
    app = AsyncKRSHTTPApp()
    server = await asyncio.start_server(app.handle_client, host, port, backlog=512)
    print("=" * 66, flush=True)
    print("  SIAKAD NIFL — Portal Pengisian KRS Serentak (Kelompok 2 ADPL)", flush=True)
    print(f"  Live Web Portal : http://{host}:{port}", flush=True)
    print(f"  REST API Health : http://{host}:{port}/api/v1/health", flush=True)
    print("  Tekan Ctrl+C untuk menghentikan server.", flush=True)
    print("=" * 66, flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    p = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    asyncio.run(serve(port=p))
