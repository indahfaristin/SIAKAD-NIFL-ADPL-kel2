"""Zero-dependency async HTTP/1.1 REST API server exposing the exact same PoC endpoints.

Allows running & stress-testing the exact same Facade/Repository/Observer/JWT modules
even when FastAPI/Uvicorn cannot be downloaded from PyPI.
"""

import asyncio
import json
import sys
from http import HTTPStatus

from poc_siakad.container import ApplicationContainer
from poc_siakad.domain_models import DomainError, DomainEvent, TokenClaims, UnauthorizedError


class AsyncKRSHTTPApp:
    """Lightweight HTTP/1.1 keep-alive router wrapping ApplicationContainer."""

    def __init__(self, container: ApplicationContainer | None = None) -> None:
        self.container = container or ApplicationContainer()

    def _extract_claims(self, headers: dict[str, str]) -> TokenClaims:
        auth_header = headers.get("authorization", "")
        if not auth_header.lower().startswith("bearer "):
            raise UnauthorizedError("Header Authorization: Bearer <token> wajib disertakan.")
        token = auth_header.split(" ", 1)[1].strip()
        return self.container.auth.verify_token(token)

    async def dispatch(
        self, method: str, path: str, headers: dict[str, str], body_bytes: bytes
    ) -> tuple[int, dict]:
        try:
            body = json.loads(body_bytes.decode("utf-8")) if body_bytes else {}
        except json.JSONDecodeError:
            return 400, {"detail": "Payload JSON tidak valid."}

        try:
            if method == "GET" and path == "/api/v1/health":
                return 200, {"status": "ok", "service": "siakad-krs-poc"}

            if method == "POST" and path == "/api/v1/auth/sso-token":
                token = self.container.auth.issue_token(
                    user_id=str(body["user_id"]),
                    role=str(body.get("role", "student")),
                    full_name=str(body.get("full_name", "Mahasiswa UNS")),
                )
                return 200, {"access_token": token, "token_type": "bearer"}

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
                return 200, {"classes": await self.container.facade.get_catalog()}

            if method == "POST" and path == "/api/v1/krs/enroll":
                claims = self._extract_claims(headers)
                result = await self.container.facade.enroll_class(
                    claims=claims, class_id=str(body["class_id"])
                )
                return 201, result

            if method == "POST" and path.startswith("/api/v1/krs/") and path.endswith("/approve"):
                parts = path.strip("/").split("/")
                if len(parts) == 5:
                    claims = self._extract_claims(headers)
                    result = await self.container.facade.approve_krs(
                        claims=claims, student_id=parts[3]
                    )
                    return 200, result

            return 404, {"detail": "Endpoint tidak ditemukan."}
        except KeyError as exc:
            return 422, {"detail": f"Field wajib tidak ada: {exc}"}
        except DomainError as exc:
            return exc.status_code, {"detail": exc.message}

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

                status_code, payload = await self.dispatch(method, path, headers, body_bytes)
                resp_body = json.dumps(payload).encode("utf-8")
                reason = HTTPStatus(status_code).phrase
                close_conn = headers.get("connection", "").lower() == "close"
                conn_hdr = "close" if close_conn else "keep-alive"
                header_bytes = (
                    f"HTTP/1.1 {status_code} {reason}\r\n"
                    f"Content-Type: application/json\r\n"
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
    print(f"SIAKAD KRS PoC HTTP server listening on http://{host}:{port}", flush=True)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    p = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    asyncio.run(serve(port=p))
