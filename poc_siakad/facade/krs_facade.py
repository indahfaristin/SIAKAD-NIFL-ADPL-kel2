"""[LAYER 3 — FACADE] KRSOrchestrationFacade (Facade Pattern).

Design Pattern     : Facade Pattern — pintu masuk tunggal bagi klien Web Desktop & Mobile.
Provided Interface : IKRSFacade
Required Interface : IKRSRepository, IScheduleQuery, IEnrollmentService, IEligibilityCache
"""

from dataclasses import asdict

from poc_siakad.contracts.domain_models import (
    ForbiddenError,
    KRSStatus,
    NotFoundError,
    StudentEligibility,
    TokenClaims,
    UserRole,
)
from poc_siakad.contracts.interfaces import (
    IEligibilityCache,
    IEnrollmentService,
    IKRSRepository,
    IScheduleQuery,
)


class KRSOrchestrationFacade:
    """Mengorkestrasi cek RBAC, cache UKT, cek bentrok jadwal, & reservasi kursi atomik."""

    def __init__(
        self,
        repository: IKRSRepository,
        schedule_service: IScheduleQuery,
        krs_service: IEnrollmentService,
        eligibility_cache: IEligibilityCache,
    ) -> None:
        self._repository = repository
        self._schedule_service = schedule_service
        self._krs_service = krs_service
        self._eligibility_cache = eligibility_cache

    async def get_catalog(self) -> dict:
        """Mengembalikan daftar kelas beserta sisa kuota dan status Read-Cache."""
        classes, cache_status = await self._schedule_service.get_catalog()
        result = []
        for item in classes:
            row = asdict(item)
            row["remaining_quota"] = item.remaining_quota
            row["schedule_label"] = item.schedule_label
            result.append(row)
        return {"cache_status": cache_status, "classes": result}

    async def get_student_krs(self, student_id: str) -> dict:
        """Mengembalikan ringkasan KRS, total SKS, dan status UKT seorang mahasiswa."""
        eligibility = self._eligibility_cache.get_eligibility(student_id)
        if eligibility is None:
            eligibility = StudentEligibility(student_id=student_id, ukt_paid=True, max_credits=24)

        rows = await self._repository.list_student_enrollments(student_id)
        items = []
        total_sks = 0
        overall_status = KRSStatus.DRAFT.value
        for rec in rows:
            cls = await self._repository.get_class(rec.class_id)
            if cls is None:
                continue
            total_sks += cls.credits
            overall_status = rec.status.value
            items.append(
                {
                    "class_id": cls.class_id,
                    "course_code": cls.course_code,
                    "course_name": cls.course_name,
                    "credits": cls.credits,
                    "schedule_label": cls.schedule_label,
                    "lecturer": cls.lecturer,
                    "room": cls.room,
                    "status": rec.status.value,
                    "created_at": rec.created_at,
                }
            )
        return {
            "student_id": student_id,
            "ukt_paid": eligibility.ukt_paid,
            "max_credits": eligibility.max_credits,
            "total_credits": total_sks,
            "krs_status": overall_status if items else "EMPTY",
            "enrollments": items,
        }

    async def enroll_class(self, claims: TokenClaims, class_id: str) -> dict:
        """Alur terorkestrasi: RBAC -> Cache UKT -> Cek Bentrok/SKS -> Lock Atomik."""
        if claims.role != UserRole.STUDENT:
            raise ForbiddenError("Hanya akun Mahasiswa yang dapat mengisi KRS.")

        eligibility = self._eligibility_cache.get_eligibility(claims.user_id)
        if eligibility is None:
            eligibility = StudentEligibility(
                student_id=claims.user_id, ukt_paid=True, max_credits=24
            )
            self._eligibility_cache.upsert_eligibility(eligibility)

        if not eligibility.ukt_paid:
            raise ForbiddenError(
                "Status UKT / herregistrasi belum aktif (HTTP 403). "
                "Lakukan pembayaran atau kirim UKTPaidEvent terlebih dahulu."
            )

        target_class = await self._repository.get_class(class_id)
        if target_class is None:
            raise NotFoundError(f"Kelas {class_id} tidak ditemukan.")

        await self._schedule_service.ensure_no_conflict(
            student_id=claims.user_id,
            target_class=target_class,
            max_credits=eligibility.max_credits,
        )
        return await self._krs_service.enroll_student(claims.user_id, class_id)

    async def drop_class(self, claims: TokenClaims, class_id: str) -> dict:
        """Membatalkan kelas dari draft KRS mahasiswa secara atomik."""
        if claims.role != UserRole.STUDENT:
            raise ForbiddenError("Hanya akun Mahasiswa yang dapat membatalkan kelas KRS.")
        return await self._krs_service.drop_student(claims.user_id, class_id)

    async def approve_krs(self, claims: TokenClaims, student_id: str) -> dict:
        """Persetujuan KRS oleh Dosen Pembimbing Akademik (RBAC role=advisor)."""
        if claims.role != UserRole.ADVISOR:
            raise ForbiddenError("Hanya Dosen Pembimbing Akademik (PA) yang dapat memvalidasi KRS.")
        return await self._krs_service.approve_krs(
            student_id=student_id, advisor_id=claims.user_id
        )
