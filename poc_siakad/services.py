"""High-cohesion domain services separated by responsibility (Parnas Pillar #2)."""

import time

from poc_siakad.domain_models import (
    ConflictError,
    CourseClass,
    DomainEvent,
    NotFoundError,
    StudentEligibility,
)
from poc_siakad.interfaces import IEventPublisher, IKRSRepository


class BillingEligibilityCache:
    """Decoupled read-projection of student UKT/herregistrasi status.

    Prevents synchronous hard dependency on the Billing UKT database during KRS peak load.
    """

    def __init__(self, default_max_credits: int = 24) -> None:
        self._records: dict[str, StudentEligibility] = {}
        self._default_max_credits = default_max_credits

    def get_eligibility(self, student_id: str) -> StudentEligibility | None:
        return self._records.get(student_id)

    def upsert_eligibility(self, eligibility: StudentEligibility) -> None:
        self._records[eligibility.student_id] = eligibility

    def seed_paid_student(self, student_id: str, max_credits: int | None = None) -> None:
        self.upsert_eligibility(
            StudentEligibility(
                student_id=student_id,
                ukt_paid=True,
                max_credits=max_credits or self._default_max_credits,
            )
        )


class ScheduleService:
    """Cohesive service for course catalog read-cache & schedule/credit validation."""

    def __init__(
        self,
        repository: IKRSRepository,
        catalog_cache: dict[str, list | float],
        cache_ttl_seconds: float = 2.0,
    ) -> None:
        self._repository = repository
        self._catalog_cache = catalog_cache
        self._cache_ttl_seconds = cache_ttl_seconds

    async def get_catalog(self) -> list[CourseClass]:
        """Serve read-heavy catalog queries from short-TTL cache to avoid DB saturation."""
        now = time.monotonic()
        cached_items = self._catalog_cache.get("items")
        expires_at = float(self._catalog_cache.get("expires_at", 0.0))
        if cached_items is not None and now < expires_at:
            return cached_items

        classes = await self._repository.list_classes()
        self._catalog_cache["items"] = classes
        self._catalog_cache["expires_at"] = now + self._cache_ttl_seconds
        return classes

    async def ensure_no_conflict(
        self, student_id: str, target_class: CourseClass, max_credits: int
    ) -> None:
        """Verify SKS limit and schedule time conflict before atomic seat reservation."""
        enrollments = await self._repository.list_student_enrollments(student_id)
        total_credits = target_class.credits
        for item in enrollments:
            existing = await self._repository.get_class(item.class_id)
            if existing is None:
                continue
            if existing.class_id == target_class.class_id:
                raise ConflictError(f"Mahasiswa sudah terdaftar di kelas {target_class.class_id}.")
            if existing.overlaps_with(target_class):
                raise ConflictError(
                    f"Jadwal {target_class.class_id} bentrok dengan {existing.class_id}."
                )
            total_credits += existing.credits

        if total_credits > max_credits:
            raise ConflictError(
                f"Total SKS ({total_credits}) melebihi batas maksimal ({max_credits})."
            )


class KRSService:
    """Cohesive service owning atomic KRS enrollment and advisor approval."""

    def __init__(self, repository: IKRSRepository, event_bus: IEventPublisher) -> None:
        self._repository = repository
        self._event_bus = event_bus

    async def enroll_student(self, student_id: str, class_id: str) -> dict:
        target = await self._repository.get_class(class_id)
        if target is None:
            raise NotFoundError(f"Kelas {class_id} tidak ditemukan.")

        updated_class = await self._repository.reserve_seat_atomic(student_id, class_id)
        await self._event_bus.publish(
            DomainEvent(
                event_name="KRSEnrolledEvent",
                payload={
                    "student_id": student_id,
                    "class_id": class_id,
                    "remaining_quota": updated_class.remaining_quota,
                },
            )
        )
        return {
            "status": "ENROLLED",
            "student_id": student_id,
            "class_id": updated_class.class_id,
            "course_name": updated_class.course_name,
            "enrolled": updated_class.enrolled,
            "capacity": updated_class.capacity,
            "remaining_quota": updated_class.remaining_quota,
        }

    async def approve_krs(self, student_id: str, advisor_id: str) -> dict:
        approved_count = await self._repository.approve_student_krs(student_id)
        await self._event_bus.publish(
            DomainEvent(
                event_name="KRSApprovedEvent",
                payload={
                    "student_id": student_id,
                    "advisor_id": advisor_id,
                    "approved_classes": approved_count,
                },
            )
        )
        return {
            "status": "APPROVED",
            "student_id": student_id,
            "advisor_id": advisor_id,
            "approved_classes": approved_count,
        }
