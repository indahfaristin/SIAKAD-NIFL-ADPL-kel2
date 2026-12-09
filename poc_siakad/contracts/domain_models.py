"""[LAYER 1 — CONTRACTS] Entitas Domain & Exception Terstruktur SIAKAD NIFL.

Pilar David Parnas : Information Hiding & High Cohesion
Ketergantungan     : 0 (Murni standar library Python — Zero Internal Coupling)
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class UserRole(str, Enum):
    """Peran RBAC yang diizinkan pada SSO SIAKAD NIFL (NFR-03)."""

    STUDENT = "student"
    ADVISOR = "advisor"


class KRSStatus(str, Enum):
    """Siklus hidup pengisian KRS mahasiswa."""

    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"


@dataclass(frozen=True)
class TokenClaims:
    """Klaim identitas terverifikasi dari token OAuth2 / JWT HS256."""

    user_id: str
    role: UserRole
    full_name: str


@dataclass(frozen=True)
class CourseClass:
    """Entitas mata kuliah, jadwal perkuliahan, dan kapasitas kuota kelas."""

    class_id: str
    course_code: str
    course_name: str
    credits: int
    day: str
    start_hour: int
    end_hour: int
    capacity: int
    enrolled: int = 0
    lecturer: str = "Tim Dosen Informatika"
    room: str = "Gedung FST"

    @property
    def remaining_quota(self) -> int:
        return max(0, self.capacity - self.enrolled)

    @property
    def schedule_label(self) -> str:
        return f"{self.day}, {self.start_hour:02d}:00–{self.end_hour:02d}:00"

    def overlaps_with(self, other: "CourseClass") -> bool:
        """Bernilai True jika dua kelas berada pada hari sama dengan jam bertabrakan."""
        return (
            self.day == other.day
            and self.start_hour < other.end_hour
            and other.start_hour < self.end_hour
        )


@dataclass(frozen=True)
class StudentEligibility:
    """Proyeksi lokal status UKT & batas SKS (terpisah penuh dari DB Billing)."""

    student_id: str
    ukt_paid: bool
    max_credits: int


@dataclass
class EnrollmentRecord:
    """Catatan kelas yang diambil mahasiswa pada semester berjalan."""

    student_id: str
    class_id: str
    status: KRSStatus = KRSStatus.DRAFT
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass(frozen=True)
class DomainEvent:
    """Payload event asinkron untuk Observer Pattern (DomainEventBus)."""

    event_name: str
    payload: dict[str, Any]
    occurred_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


# ---------------------------------------------------------------------------
# Exception Domain Terstruktur (Dipetakan Otomatis ke Kode Status HTTP)
# ---------------------------------------------------------------------------
class DomainError(Exception):
    """Induk exception domain yang dipetakan bersih ke HTTP status code."""

    def __init__(self, message: str, status_code: int = 400, code: str = "DOMAIN_ERROR") -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code


class UnauthorizedError(DomainError):
    def __init__(self, message: str = "Token SSO tidak valid atau kedaluwarsa.") -> None:
        super().__init__(message, status_code=401, code="UNAUTHORIZED")


class ForbiddenError(DomainError):
    def __init__(self, message: str = "Akses ditolak atau UKT belum herregistrasi.") -> None:
        super().__init__(message, status_code=403, code="FORBIDDEN")


class NotFoundError(DomainError):
    def __init__(self, message: str = "Data kelas atau mahasiswa tidak ditemukan.") -> None:
        super().__init__(message, status_code=404, code="NOT_FOUND")


class ConflictError(DomainError):
    def __init__(
        self,
        message: str = "Kuota kelas penuh atau jadwal bentrok.",
        code: str = "CONFLICT",
    ) -> None:
        super().__init__(message, status_code=409, code=code)
