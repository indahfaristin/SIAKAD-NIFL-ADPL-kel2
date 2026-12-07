"""OAuth2 / JWT SSO Authentication adapter implementing IAuthVerifier.

Uses PyJWT when available and falls back to a standard RFC 7519 HS256
implementation via Python stdlib (hmac + hashlib) so PoC tests work offline too.
"""

import base64
import hashlib
import hmac
import json
import time

from poc_siakad.domain_models import TokenClaims, UnauthorizedError, UserRole


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


class JWTAuthSSOAdapter:
    """Issues and verifies JWT Bearer tokens simulating SIAKAD UNS SSO (NFR-03)."""

    def __init__(
        self,
        secret_key: str = "siakad-uns-adpl-poc-secret-key-2026",
        algorithm: str = "HS256",
        ttl_minutes: int = 120,
    ) -> None:
        if algorithm != "HS256":
            raise ValueError("Only HS256 is supported in this PoC.")
        self._secret_bytes = secret_key.encode("utf-8")
        self._algorithm = algorithm
        self._ttl_seconds = ttl_minutes * 60

    def _sign(self, signing_input: bytes) -> str:
        sig = hmac.new(self._secret_bytes, signing_input, hashlib.sha256).digest()
        return _b64url_encode(sig)

    def issue_token(self, user_id: str, role: str, full_name: str) -> str:
        """Create a signed RFC 7519 HS256 JWT containing user identity and RBAC role."""
        try:
            validated_role = UserRole(role)
        except ValueError as exc:
            raise UnauthorizedError(f"Role SSO tidak dikenal: {role}") from exc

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
        """Decode and validate a signed HS256 JWT Bearer token."""
        try:
            parts = token.split(".")
            if len(parts) != 3:
                raise ValueError("Malformed JWT")
            h_b64, p_b64, s_b64 = parts
            expected_sig = self._sign(f"{h_b64}.{p_b64}".encode("ascii"))
            if not hmac.compare_digest(s_b64, expected_sig):
                raise ValueError("Invalid JWT signature")

            payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
            if int(payload["exp"]) < int(time.time()):
                raise ValueError("Expired JWT")

            return TokenClaims(
                user_id=str(payload["sub"]),
                role=UserRole(payload["role"]),
                full_name=str(payload.get("name", "")),
            )
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            raise UnauthorizedError("Token SSO tidak valid atau kedaluwarsa.") from exc
