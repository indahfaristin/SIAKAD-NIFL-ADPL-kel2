"""Domain models and structured exceptions for the SIAKAD KRS PoC."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class UserRole(str, Enum):
    """Supported SSO roles for RBAC authorization."""

    STUDENT = "student"
    ADVISOR = "advisor"


class KRSStatus(str, Enum):
    """Lifecycle states of a student's KRS submission."""

    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"


@dataclass(frozen=True)
class TokenClaims:
    """Verified OAuth2/JWT claims extracted from an SSO token."""

    user_id: str
    role: UserRole
    full_name: str


@dataclass(frozen=True)
class CourseClass:
    """Course class schedule and capacity metadata."""

    class_id: str
    course_code: str
    course_name: str
    credits: int
    day: str
    start_hour: int
    end_hour: int
    capacity: int
    enrolled: int = 0

    @property
    def remaining_quota(self) -> int:
        return max(0, self.capacity - self.enrolled)

    def overlaps_with(self, other: "CourseClass") -> bool:
        """Return True when two classes occur on the same day with overlapping hours."""
        return (
            self.day == other.day
            and self.start_hour < other.end_hour
            and other.start_hour < self.end_hour
        )


@dataclass(frozen=True)
class StudentEligibility:
    """Cached academic & UKT herregistrasi eligibility (decoupled from Billing DB)."""

    student_id: str
    ukt_paid: bool
    max_credits: int


@dataclass
class EnrollmentRecord:
    """Persisted KRS enrollment entry for a student and class."""

    student_id: str
    class_id: str
    status: KRSStatus = KRSStatus.DRAFT
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass(frozen=True)
class DomainEvent:
    """Event payload dispatched through the Observer Pattern event bus."""

    event_name: str
    payload: dict[str, Any]
    occurred_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class DomainError(Exception):
    """Base domain exception mapped cleanly to HTTP status codes."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class UnauthorizedError(DomainError):
    def __init__(self, message: str = "Token SSO tidak valid atau kedaluwarsa.") -> None:
        super().__init__(message, status_code=401)


class ForbiddenError(DomainError):
    def __init__(self, message: str = "Akses ditolak atau UKT belum herregistrasi.") -> None:
        super().__init__(message, status_code=403)


class NotFoundError(DomainError):
    def __init__(self, message: str = "Data kelas atau mahasiswa tidak ditemukan.") -> None:
        super().__init__(message, status_code=404)


class ConflictError(DomainError):
    def __init__(self, message: str = "Kuota kelas penuh atau jadwal bentrok.") -> None:
        super().__init__(message, status_code=409)
