"""Abstract Provided/Required Interfaces enforcing David Parnas's Information Hiding.

Each module exposes only these stable contracts so internal schemas (SQL tables,
cache structure, or token library details) can evolve without breaking consumers.
"""

from typing import Protocol

from poc_siakad.domain_models import (
    CourseClass,
    DomainEvent,
    EnrollmentRecord,
    StudentEligibility,
    TokenClaims,
)


class IAuthVerifier(Protocol):
    """Provided by AuthSSOAdapter; Required by API Gateway."""

    def issue_token(self, user_id: str, role: str, full_name: str) -> str: ...

    def verify_token(self, token: str) -> TokenClaims: ...


class IEventSubscriber(Protocol):
    """Observer contract for decoupled domain event consumers."""

    async def handle(self, event: DomainEvent) -> None: ...


class IEventPublisher(Protocol):
    """Provided by DomainEventBus; Required by KRSService & BillingUKTService."""

    def subscribe(self, event_name: str, subscriber: IEventSubscriber) -> None: ...

    async def publish(self, event: DomainEvent) -> None: ...


class IKRSRepository(Protocol):
    """Repository contract hiding internal DB tables/locking details."""

    async def get_class(self, class_id: str) -> CourseClass | None: ...

    async def list_classes(self) -> list[CourseClass]: ...

    async def list_student_enrollments(self, student_id: str) -> list[EnrollmentRecord]: ...

    async def reserve_seat_atomic(self, student_id: str, class_id: str) -> CourseClass: ...

    async def approve_student_krs(self, student_id: str) -> int: ...


class IEligibilityCache(Protocol):
    """Provided by BillingEligibilityCache; Required by KRSOrchestrationFacade."""

    def get_eligibility(self, student_id: str) -> StudentEligibility | None: ...

    def upsert_eligibility(self, eligibility: StudentEligibility) -> None: ...


class IScheduleQuery(Protocol):
    """Provided by ScheduleService; Required by KRSOrchestrationFacade."""

    async def get_catalog(self) -> list[CourseClass]: ...

    async def ensure_no_conflict(
        self, student_id: str, target_class: CourseClass, max_credits: int
    ) -> None: ...


class IEnrollmentService(Protocol):
    """Provided by KRSService; Required by KRSOrchestrationFacade."""

    async def enroll_student(self, student_id: str, class_id: str) -> dict: ...

    async def approve_krs(self, student_id: str, advisor_id: str) -> dict: ...


class IKRSFacade(Protocol):
    """Single entry-point contract consumed by Web & Mobile clients via API Gateway."""

    async def get_catalog(self) -> list[dict]: ...

    async def enroll_class(self, claims: TokenClaims, class_id: str) -> dict: ...

    async def approve_krs(self, claims: TokenClaims, student_id: str) -> dict: ...
