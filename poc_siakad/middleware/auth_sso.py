"""[LAYER 2 — MIDDLEWARE] OAuth2 / JWT HS256 SSO Authentication & RBAC Guard.

Kebutuhan SRS      : FR-01 & NFR-03 (Security — OAuth2/JWT + Role-Based Access Control)
Provided Interface : IAuthVerifier
Pilar David Parnas : High Cohesion & Information Hiding (rahasia kriptografi terisolasi di sini)
"""

import base64
import hashlib
import hmac
import json
import time

from poc_siakad.contracts.domain_models import TokenClaims, UnauthorizedError, UserRole


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


class JWTAuthSSOAdapter:
    """Menerbitkan dan memverifikasi JWT Bearer Token standar RFC 7519 (HS256)."""

    def __init__(
        self,
        secret_key: str = "siakad-nifl-adpl-kelompok2-secret-2026",
        algorithm: str = "HS256",
        ttl_minutes: int = 120,
    ) -> None:
        if algorithm != "HS256":
            raise ValueError("PoC ini menggunakan tanda tangan standar HS256.")
        self._secret_bytes = secret_key.encode("utf-8")
        self._algorithm = algorithm
        self._ttl_seconds = ttl_minutes * 60

    def _sign(self, signing_input: bytes) -> str:
        signature = hmac.new(self._secret_bytes, signing_input, hashlib.sha256).digest()
        return _b64url_encode(signature)

    def issue_token(self, user_id: str, role: str, full_name: str) -> str:
        """Membuat token JWT HS256 berisi identitas pengguna dan peran RBAC."""
        try:
            validated_role = UserRole(role)
        except ValueError as exc:
            raise UnauthorizedError(f"Peran SSO tidak dikenal: {role}") from exc

        now = int(time.time())
        header = {"alg": self._algorithm, "typ": "JWT"}
        payload = {
            "sub": user_id,
            "role": validated_role.value,
            "name": full_name,
            "iat": now,
            "exp": now + self._ttl_seconds,
        }
        h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
        p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        return f"{h_b64}.{p_b64}.{self._sign(signing_input)}"

    def verify_token(self, token: str) -> TokenClaims:
        """Memvalidasi tanda tangan kriptografis dan masa berlaku token JWT."""
        try:
            parts = token.split(".")
            if len(parts) != 3:
                raise ValueError("Format JWT tidak valid")
            h_b64, p_b64, s_b64 = parts
            expected_sig = self._sign(f"{h_b64}.{p_b64}".encode("ascii"))
            if not hmac.compare_digest(s_b64, expected_sig):
                raise ValueError("Tanda tangan JWT tidak cocok")

            payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
            if int(payload["exp"]) < int(time.time()):
                raise ValueError("Token JWT kedaluwarsa")

            return TokenClaims(
                user_id=str(payload["sub"]),
                role=UserRole(payload["role"]),
                full_name=str(payload.get("name", "")),
            )
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            raise UnauthorizedError("Token SSO tidak valid atau kedaluwarsa.") from exc
