"""[LAYER 2 — MIDDLEWARE] Production OAuth2/JWT HS256 & PBKDF2-SHA256 Auth Guard.

Kebutuhan SRS      : FR-01 & NFR-03 (Security — PBKDF2 Password Hashing, JWT HS256, RBAC, Revocation)
Provided Interface : IAuthVerifier
Pilar David Parnas : High Cohesion & Information Hiding
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time

from poc_siakad.contracts.domain_models import TokenClaims, UnauthorizedError, UserRole

PBKDF2_ITERATIONS = 100_000


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def hash_password_pbkdf2(plain_password: str, salt_hex: str | None = None) -> str:
    """Menghasilkan hash kata sandi aman PBKDF2-HMAC-SHA256 dengan salt unik per pengguna."""
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"


def verify_password_pbkdf2(plain_password: str, stored_hash: str) -> bool:
    """Memverifikasi kata sandi secara constant-time terhadap hash PBKDF2 tersimpan."""
    try:
        algo, iter_str, salt_hex, expected_hex = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            plain_password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iter_str),
        )
        return hmac.compare_digest(dk.hex(), expected_hex)
    except (ValueError, TypeError):
        return False


class JWTAuthSSOAdapter:
    """Menerbitkan, memverifikasi, dan mencabut JWT Bearer Token standar RFC 7519 (HS256)."""

    def __init__(
        self,
        secret_key: str | None = None,
        algorithm: str = "HS256",
        ttl_minutes: int = 180,
    ) -> None:
        if algorithm != "HS256":
            raise ValueError("SIAKAD NIFL menggunakan tanda tangan kriptografis HS256.")
        effective_secret = secret_key or os.environ.get(
            "SIAKAD_JWT_SECRET", "siakad-nifl-unisnu-production-jwt-secret-2026"
        )
        self._secret_bytes = effective_secret.encode("utf-8")
        self._algorithm = algorithm
        self._ttl_seconds = ttl_minutes * 60
        self._revoked_jtis: set[str] = set()

    def hash_password(self, plain_password: str) -> str:
        return hash_password_pbkdf2(plain_password)

    def verify_password(self, plain_password: str, stored_hash: str) -> bool:
        return verify_password_pbkdf2(plain_password, stored_hash)

    def _sign(self, signing_input: bytes) -> str:
        signature = hmac.new(self._secret_bytes, signing_input, hashlib.sha256).digest()
        return _b64url_encode(signature)

    def issue_token(self, user_id: str, role: str, full_name: str) -> str:
        """Membuat token JWT HS256 berisi identitas pengguna, peran RBAC, dan ID sesi (jti)."""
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
            "jti": secrets.token_hex(8),
            "iat": now,
            "exp": now + self._ttl_seconds,
        }
        h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
        p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
        signing_input = f"{h_b64}.{p_b64}".encode("ascii")
        return f"{h_b64}.{p_b64}.{self._sign(signing_input)}"

    def verify_token(self, token: str) -> TokenClaims:
        """Memvalidasi tanda tangan, masa berlaku, dan daftar cabut (revocation) JWT."""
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

            jti = str(payload.get("jti", ""))
            if jti and jti in self._revoked_jtis:
                raise ValueError("Sesi token telah keluar (revoked)")

            return TokenClaims(
                user_id=str(payload["sub"]),
                role=UserRole(payload["role"]),
                full_name=str(payload.get("name", "")),
                jti=jti,
            )
        except (ValueError, KeyError, json.JSONDecodeError) as exc:
            raise UnauthorizedError("Sesi SSO tidak valid atau telah berakhir. Silakan masuk kembali.") from exc

    def revoke_token(self, token: str) -> None:
        """Mencabut sesi JWT saat pengguna klik Keluar (Logout)."""
        try:
            claims = self.verify_token(token)
            if claims.jti:
                self._revoked_jtis.add(claims.jti)
        except UnauthorizedError:
            pass
