"""[LAYER 4 — DOMAIN] High-Cohesion Business Services (Parnas Pillar #2).

Tiga servis kohesif yang terpisah tegas tanggung jawabnya:
  1. BillingEligibilityCache : Proyeksi lokal status UKT (tanpa query sinkron DB Billing)
  2. ScheduleService         : Katalog Read-Through Cache + Cek Bentrok Jadwal & Batas SKS
  3. KRSService              : Transaksi reservasi kursi atomik, ajukan PA, revisi, & persetujuan
"""

import time

from poc_siakad.contracts.domain_models import (
    ConflictError,
    CourseClass,
    DomainEvent,
    KRSStatus,
    NotFoundError,
    StudentEligibility,
)
from poc_siakad.contracts.interfaces import IEventPublisher, IKRSRepository


class BillingEligibilityCache:
    """Proyeksi baca status herregistrasi/UKT agar modul KRS bebas gangguan Billing."""

    def __init__(self, default_max_credits: int = 24) -> None:
        self._records: dict[str, StudentEligibility] = {}
        self._default_max_credits = default_max_credits

    def get_eligibility(self, student_id: str) -> StudentEligibility | None:
        return self._records.get(student_id)

    def upsert_eligibility(self, eligibility: StudentEligibility) -> None:
        self._records[eligibility.student_id] = eligibility

    def seed_student(self, student_id: str, ukt_paid: bool = True, max_credits: int = 24) -> None:
        self.upsert_eligibility(
            StudentEligibility(
                student_id=student_id,
                ukt_paid=ukt_paid,
                max_credits=max_credits or self._default_max_credits,
            )
        )


class ScheduleService:
    """Servis kohesif untuk Cache-Aside katalog mata kuliah & validasi bentrok jadwal."""

    def __init__(
        self,
        repository: IKRSRepository,
        catalog_cache: dict[str, list | float],
        cache_ttl_seconds: float = 2.0,
    ) -> None:
        self._repository = repository
        self._catalog_cache = catalog_cache
        self._cache_ttl_seconds = cache_ttl_seconds

    def invalidate_cache(self) -> None:
        self._catalog_cache["expires_at"] = 0.0

    async def get_catalog(self) -> tuple[list[CourseClass], str]:
        now = time.monotonic()
        cached_items = self._catalog_cache.get("items")
        expires_at = float(self._catalog_cache.get("expires_at", 0.0))
        if cached_items is not None and now < expires_at:
            return cached_items, "CACHE_HIT"

        classes = await self._repository.list_classes()
        self._catalog_cache["items"] = classes
        self._catalog_cache["expires_at"] = now + self._cache_ttl_seconds
        return classes, "CACHE_MISS"

    async def ensure_no_conflict(
        self, student_id: str, target_class: CourseClass, max_credits: int
    ) -> None:
        enrollments = await self._repository.list_student_enrollments(student_id)
        if enrollments and enrollments[0].status == KRSStatus.APPROVED:
            raise ConflictError(
                "KRS Anda sudah disetujui Dosen PA dan terkunci. Hubungi Dosen PA jika perlu revisi.",
                code="KRS_LOCKED",
            )
        total_credits = target_class.credits
        for item in enrollments:
            existing = await self._repository.get_class(item.class_id)
            if existing is None:
                continue
            if existing.class_id == target_class.class_id:
                raise ConflictError(
                    f"Anda sudah mengambil kelas {target_class.class_id}.",
                    code="ALREADY_ENROLLED",
                )
            if existing.overlaps_with(target_class):
                raise ConflictError(
                    f"Jadwal {target_class.class_id} ({target_class.schedule_label}) "
                    f"bentrok dengan {existing.class_id} ({existing.schedule_label}).",
                    code="SCHEDULE_CONFLICT",
                )
            total_credits += existing.credits

        if total_credits > max_credits:
            raise ConflictError(
                f"Total SKS ({total_credits}) melampaui batas maksimal ({max_credits} SKS).",
                code="MAX_SKS_EXCEEDED",
            )


class KRSService:
    """Servis kohesif pemilik transaksi KRS atomik & pemancar domain events."""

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
                    "course_name": updated_class.course_name,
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

    async def drop_student(self, student_id: str, class_id: str) -> dict:
        updated_class = await self._repository.release_seat_atomic(student_id, class_id)
        await self._event_bus.publish(
            DomainEvent(
                event_name="KRSDroppedEvent",
                payload={
                    "student_id": student_id,
                    "class_id": class_id,
                    "remaining_quota": updated_class.remaining_quota,
                },
            )
        )
        return {
            "status": "DROPPED",
            "student_id": student_id,
            "class_id": updated_class.class_id,
            "enrolled": updated_class.enrolled,
            "capacity": updated_class.capacity,
            "remaining_quota": updated_class.remaining_quota,
        }

    async def submit_krs(self, student_id: str) -> dict:
        count = await self._repository.update_student_krs_status(
            student_id=student_id, status=KRSStatus.SUBMITTED
        )
        await self._event_bus.publish(
            DomainEvent(
                event_name="KRSSubmittedEvent",
                payload={"student_id": student_id, "submitted_classes": count},
            )
        )
        return {
            "status": KRSStatus.SUBMITTED.value,
            "student_id": student_id,
            "submitted_classes": count,
        }

    async def approve_krs(self, student_id: str, advisor_id: str, note: str = "") -> dict:
        approved_count = await self._repository.approve_student_krs(
            student_id=student_id, advisor_note=note or "KRS disetujui. Selamat menempuh perkuliahan."
        )
        await self._event_bus.publish(
            DomainEvent(
                event_name="KRSApprovedEvent",
                payload={
                    "student_id": student_id,
                    "advisor_id": advisor_id,
                    "approved_classes": approved_count,
                    "note": note,
                },
            )
        )
        return {
            "status": KRSStatus.APPROVED.value,
            "student_id": student_id,
            "advisor_id": advisor_id,
            "approved_classes": approved_count,
        }

    async def request_revision(self, student_id: str, advisor_id: str, note: str) -> dict:
        rev_note = note.strip() or "Mohon tinjau kembali beban SKS dan jadwal mata kuliah."
        count = await self._repository.update_student_krs_status(
            student_id=student_id, status=KRSStatus.REVISION, advisor_note=rev_note
        )
        await self._event_bus.publish(
            DomainEvent(
                event_name="KRSRevisionRequestedEvent",
                payload={
                    "student_id": student_id,
                    "advisor_id": advisor_id,
                    "classes": count,
                    "note": rev_note,
                },
            )
        )
        return {
            "status": KRSStatus.REVISION.value,
            "student_id": student_id,
            "advisor_id": advisor_id,
            "note": rev_note,
        }
