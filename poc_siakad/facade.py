"""Facade Pattern orchestrating decoupled KRS, Schedule, and Billing checks."""

from dataclasses import asdict

from poc_siakad.domain_models import (
    ForbiddenError,
    NotFoundError,
    StudentEligibility,
    TokenClaims,
    UserRole,
)
from poc_siakad.interfaces import (
    IEligibilityCache,
    IEnrollmentService,
    IKRSRepository,
    IScheduleQuery,
)


class KRSOrchestrationFacade:
    """Single clean entry point for Web Portal & Mobile SIAKAD clients."""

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

    async def get_catalog(self) -> list[dict]:
        """Return course classes with computed remaining_quota for Web/Mobile UI."""
        classes = await self._schedule_service.get_catalog()
        result = []
        for item in classes:
            row = asdict(item)
            row["remaining_quota"] = item.remaining_quota
            result.append(row)
        return result

    async def enroll_class(self, claims: TokenClaims, class_id: str) -> dict:
        """Orchestrate RBAC check, UKT status cache check, schedule check, & atomic enroll."""
        if claims.role != UserRole.STUDENT:
            raise ForbiddenError("Hanya akun Mahasiswa yang dapat mengisi KRS.")

        eligibility = self._eligibility_cache.get_eligibility(claims.user_id)
        if eligibility is None:
            # Default active eligibility for PoC load-test virtual users unless flagged unpaid
            eligibility = StudentEligibility(
                student_id=claims.user_id,
                ukt_paid=True,
                max_credits=24,
            )
            self._eligibility_cache.upsert_eligibility(eligibility)

        if not eligibility.ukt_paid:
            raise ForbiddenError(
                "Status UKT / herregistrasi belum aktif. Silakan selesaikan pembayaran."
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

    async def approve_krs(self, claims: TokenClaims, student_id: str) -> dict:
        """Allow Dosen PA (advisor) to validate and approve a student's KRS."""
        if claims.role != UserRole.ADVISOR:
            raise ForbiddenError("Hanya Dosen Pembimbing Akademik (PA) yang dapat memvalidasi KRS.")
        return await self._krs_service.approve_krs(student_id=student_id, advisor_id=claims.user_id)
