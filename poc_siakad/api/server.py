"""[LAYER 7 — API SERVER] Production Async HTTP/1.1 Server + SIAKAD NIFL Web App.

Fitur Produksi:
  - Persistensi SQLite WAL (poc_siakad/data/siakad_nifl.db) tahan restart & anti-race
  - Autentikasi SSO PBKDF2-SHA256 + JWT HS256 + Token Revocation saat Logout
  - HTTP Security Headers (X-Content-Type-Options, X-Frame-Options, Referrer-Policy)
  - Keep-alive berkecepatan ribuan RPS tanpa dependensi eksternal
"""

import asyncio
from dataclasses import asdict
from http import HTTPStatus
import json
from pathlib import Path
import sys

from poc_siakad.api.container import ApplicationContainer
from poc_siakad.contracts.domain_models import (
    DomainError,
    DomainEvent,
    ForbiddenError,
    TokenClaims,
    UnauthorizedError,
    UserRole,
)

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}


class AsyncKRSHTTPApp:
    """Router HTTP/1.1 keep-alive produksi di atas ApplicationContainer."""

    def __init__(self, container: ApplicationContainer | None = None) -> None:
        self.container = container or ApplicationContainer(use_sqlite=True)

    def _extract_raw_token(self, headers: dict[str, str]) -> str:
        auth_header = headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            raise UnauthorizedError("Header Authorization: Bearer <token> wajib disertakan.")
        return auth_header.split(" ", 1)[1].strip()

    def _extract_claims(self, headers: dict[str, str]) -> TokenClaims:
        return self.container.auth.verify_token(self._extract_raw_token(headers))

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
                    "service": "siakad-nifl-production",
                    "storage": self.container.repository.__class__.__name__,
                    "architecture": "IEEE 42010 + 3 Pilar David Parnas",
                }

            # --- AUTHENTICATION (PBKDF2 + JWT HS256) ---
            if method == "POST" and path == "/api/v1/auth/login":
                res = await self.container.facade.authenticate(
                    identifier=str(body["username"]),
                    password=str(body["password"]),
                )
                return 200, res

            if method == "POST" and path == "/api/v1/auth/logout":
                token = self._extract_raw_token(headers)
                self.container.auth.revoke_token(token)
                return 200, {"status": "LOGGED_OUT"}

            if method == "GET" and path == "/api/v1/auth/me":
                claims = self._extract_claims(headers)
                profile = await self.container.facade.get_profile(claims)
                return 200, {"user": profile}

            # Endpoint penerbit token SSO internal (untuk integrasi k6 / stress test otomatis)
            if method == "POST" and path == "/api/v1/auth/sso-token":
                token = self.container.auth.issue_token(
                    user_id=str(body["user_id"]),
                    role=str(body.get("role", "student")),
                    full_name=str(body.get("full_name", "Pengguna SSO SIAKAD NIFL")),
                )
                return 200, {"access_token": token, "token_type": "bearer"}

            # --- BILLING / UKT ---
            if method == "POST" and path == "/api/v1/billing/pay":
                claims = self._extract_claims(headers)
                return 200, await self.container.facade.pay_ukt_invoice(claims)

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

            # --- KRS & CATALOG ---
            if method == "GET" and path == "/api/v1/krs/catalog":
                return 200, await self.container.facade.get_catalog()

            if method == "GET" and path == "/api/v1/krs/my":
                claims = self._extract_claims(headers)
                return 200, await self.container.facade.get_student_krs(claims.user_id)

            if method == "POST" and path == "/api/v1/krs/enroll":
                claims = self._extract_claims(headers)
                return 201, await self.container.facade.enroll_class(
                    claims=claims, class_id=str(body["class_id"])
                )

            if method == "POST" and path == "/api/v1/krs/drop":
                claims = self._extract_claims(headers)
                return 200, await self.container.facade.drop_class(
                    claims=claims, class_id=str(body["class_id"])
                )

            if method == "POST" and path == "/api/v1/krs/submit":
                claims = self._extract_claims(headers)
                return 200, await self.container.facade.submit_krs(claims)

            # --- ADVISOR (DOSEN PA) ---
            if method == "GET" and path == "/api/v1/advisor/students":
                claims = self._extract_claims(headers)
                return 200, await self.container.facade.list_advisees_krs(claims)

            if method == "POST" and path.startswith("/api/v1/krs/") and path.endswith("/approve"):
                parts = path.strip("/").split("/")
                if len(parts) == 5:
                    claims = self._extract_claims(headers)
                    return 200, await self.container.facade.approve_krs(
                        claims=claims,
                        student_id=parts[3],
                        note=str(body.get("note", "")),
                    )

            if method == "POST" and path.startswith("/api/v1/krs/") and path.endswith("/revision"):
                parts = path.strip("/").split("/")
                if len(parts) == 5:
                    claims = self._extract_claims(headers)
                    return 200, await self.container.facade.request_revision(
                        claims=claims,
                        student_id=parts[3],
                        note=str(body.get("note", "")),
                    )

            # --- ADMIN / KAPRODI ---
            if method == "POST" and path == "/api/v1/admin/classes":
                claims = self._extract_claims(headers)
                return 201, await self.container.facade.admin_create_class(claims, body)

            if method == "PATCH" and path.startswith("/api/v1/admin/classes/"):
                parts = path.strip("/").split("/")
                if len(parts) == 5:
                    claims = self._extract_claims(headers)
                    return 200, await self.container.facade.admin_update_capacity(
                        claims=claims,
                        class_id=parts[4],
                        new_capacity=int(body["capacity"]),
                    )

            if method == "POST" and path == "/api/v1/admin/cache/flush":
                claims = self._extract_claims(headers)
                if claims.role != UserRole.ADMIN:
                    raise ForbiddenError("Hanya Admin yang dapat membersihkan Read-Cache.")
                self.container.schedule_service.invalidate_cache()
                return 200, {"status": "CACHE_FLUSHED"}

            if method == "GET" and path == "/api/v1/system/events":
                claims = self._extract_claims(headers)
                if claims.role not in (UserRole.ADMIN, UserRole.ADVISOR):
                    raise ForbiddenError("Log audit sistem hanya tersedia untuk Admin & Dosen PA.")
                events = await self.container.repository.list_recent_events(limit=35)
                return 200, {"events": [asdict(ev) for ev in events]}

            return 404, {"detail": "Endpoint tidak ditemukan."}
        except KeyError as exc:
            return 422, {"detail": f"Field wajib belum diisi: {exc}"}
        except ValueError as exc:
            return 422, {"detail": f"Format nilai tidak valid: {exc}"}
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

                cache_hdr = "no-store"
                if method == "GET" and path in STATIC_FILES:
                    fname, content_type = STATIC_FILES[path]
                    fpath = FRONTEND_DIR / fname
                    if fpath.exists():
                        resp_body = fpath.read_bytes()
                        status_code = 200
                        cache_hdr = "no-cache"
                    else:
                        resp_body = b"Asset not found"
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
                    f"Cache-Control: {cache_hdr}\r\n"
                    f"X-Content-Type-Options: nosniff\r\n"
                    f"X-Frame-Options: DENY\r\n"
                    f"Referrer-Policy: no-referrer\r\n"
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


async def serve(host: str = "127.0.0.1", port: int = 8000, use_sqlite: bool = True) -> None:
    app = AsyncKRSHTTPApp(ApplicationContainer(use_sqlite=use_sqlite))
    server = await asyncio.start_server(app.handle_client, host, port, backlog=512)
    print("=" * 68, flush=True)
    print("  SIAKAD NIFL — Portal Akademik & KRS Serentak (UNISNU Jepara)", flush=True)
    print(f"  Alamat Aplikasi : http://{host}:{port}", flush=True)
    print(f"  Basis Data      : {'SQLite WAL Persisten (data/siakad_nifl.db)' if use_sqlite else 'InMemory'}", flush=True)
    print(f"  Health Check    : http://{host}:{port}/api/v1/health", flush=True)
    print("  Tekan Ctrl+C untuk menghentikan server dengan aman.", flush=True)
    print("=" * 68, flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    p = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    asyncio.run(serve(port=p))
