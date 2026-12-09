"""[LAYER 1 — CONTRACTS] Provided & Required Interfaces (IEEE 42010 & David Parnas).

Pilar David Parnas : Information Hiding (Pilar #1) & Dependency Inversion
Fungsi             : Memisahkan kontrak antarmuka (Lollipop/Socket) dari implementasi konkret.
                     Perubahan database SQLite/PostgreSQL atau algoritma cache tidak merusak servis.
"""

from typing import Protocol

from poc_siakad.contracts.domain_models import (
    CourseClass,
    DomainEvent,
    EnrollmentRecord,
    StudentEligibility,
    TokenClaims,
)


class IAuthVerifier(Protocol):
    """Provided oleh middleware/auth_sso.py | Required oleh API Gateway."""

    def issue_token(self, user_id: str, role: str, full_name: str) -> str: ...

    def verify_token(self, token: str) -> TokenClaims: ...


class IEventSubscriber(Protocol):
    """Kontrak Observer untuk penerima event asinkron (Low Coupling)."""

    async def handle(self, event: DomainEvent) -> None: ...


class IEventPublisher(Protocol):
    """Provided oleh observer/event_bus.py | Required oleh KRSService & Billing."""

    def subscribe(self, event_name: str, subscriber: IEventSubscriber) -> None: ...

    async def publish(self, event: DomainEvent) -> None: ...


class IKRSRepository(Protocol):
    """Provided oleh repository/krs_repository.py | Menyembunyikan tabel SQL & Lock."""

    async def get_class(self, class_id: str) -> CourseClass | None: ...

    async def list_classes(self) -> list[CourseClass]: ...

    async def list_student_enrollments(self, student_id: str) -> list[EnrollmentRecord]: ...

    async def list_all_enrollments(self) -> dict[str, list[EnrollmentRecord]]: ...

    async def reserve_seat_atomic(self, student_id: str, class_id: str) -> CourseClass: ...

    async def release_seat_atomic(self, student_id: str, class_id: str) -> CourseClass: ...

    async def approve_student_krs(self, student_id: str) -> int: ...


class IEligibilityCache(Protocol):
    """Provided oleh BillingEligibilityCache | Required oleh KRSOrchestrationFacade."""

    def get_eligibility(self, student_id: str) -> StudentEligibility | None: ...

    def upsert_eligibility(self, eligibility: StudentEligibility) -> None: ...


class IScheduleQuery(Protocol):
    """Provided oleh ScheduleService | Required oleh KRSOrchestrationFacade."""

    async def get_catalog(self) -> tuple[list[CourseClass], str]: ...

    async def ensure_no_conflict(
        self, student_id: str, target_class: CourseClass, max_credits: int
    ) -> None: ...


class IEnrollmentService(Protocol):
    """Provided oleh KRSService | Required oleh KRSOrchestrationFacade."""

    async def enroll_student(self, student_id: str, class_id: str) -> dict: ...

    async def drop_student(self, student_id: str, class_id: str) -> dict: ...

    async def approve_krs(self, student_id: str, advisor_id: str) -> dict: ...


class IKRSFacade(Protocol):
    """Pintu masuk tunggal (Facade Pattern) bagi klien Web Desktop & Mobile."""

    async def get_catalog(self) -> dict: ...

    async def get_student_krs(self, student_id: str) -> dict: ...

    async def enroll_class(self, claims: TokenClaims, class_id: str) -> dict: ...

    async def drop_class(self, claims: TokenClaims, class_id: str) -> dict: ...

    async def approve_krs(self, claims: TokenClaims, student_id: str) -> dict: ...
