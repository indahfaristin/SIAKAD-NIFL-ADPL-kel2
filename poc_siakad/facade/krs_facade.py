"""[LAYER 3 — FACADE] KRSOrchestrationFacade (Facade Pattern).

Design Pattern     : Facade Pattern — pintu masuk tunggal Web Desktop & Mobile.
Provided Interface : IKRSFacade
Required Interface : IAuthVerifier, IKRSRepository, IScheduleQuery, IEnrollmentService, IEligibilityCache
"""

from dataclasses import asdict
import hashlib

from poc_siakad.contracts.domain_models import (
    CourseClass,
    DomainEvent,
    ForbiddenError,
    KRSStatus,
    NotFoundError,
    StudentEligibility,
    TokenClaims,
    UnauthorizedError,
    UserRole,
)
from poc_siakad.contracts.interfaces import (
    IAuthVerifier,
    IEligibilityCache,
    IEnrollmentService,
    IEventPublisher,
    IKRSRepository,
    IScheduleQuery,
)


class KRSOrchestrationFacade:
    """Mengorkestrasi autentikasi SSO, RBAC, cache UKT, jadwal, KRS atomik, PA, & Admin."""

    def __init__(
        self,
        auth: IAuthVerifier,
        repository: IKRSRepository,
        schedule_service: IScheduleQuery,
        krs_service: IEnrollmentService,
        eligibility_cache: IEligibilityCache,
        event_bus: IEventPublisher,
    ) -> None:
        self._auth = auth
        self._repository = repository
        self._schedule_service = schedule_service
        self._krs_service = krs_service
        self._eligibility_cache = eligibility_cache
        self._event_bus = event_bus

    async def authenticate(self, identifier: str, password: str) -> dict:
        """Autentikasi SSO nyata menggunakan PBKDF2-SHA256 & penerbitan JWT HS256."""
        user = await self._repository.get_user_by_login(identifier)
        if user is None or not self._auth.verify_password(password, user.password_hash):
            raise UnauthorizedError("NIM/NIDN atau kata sandi salah.")

        token = self._auth.issue_token(
            user_id=user.user_id, role=user.role.value, full_name=user.full_name
        )
        return {
            "access_token": token,
            "token_type": "bearer",
            "user": self._public_user(user),
        }

    @staticmethod
    def _public_user(user) -> dict:
        return {
            "user_id": user.user_id,
            "username": user.username,
            "full_name": user.full_name,
            "role": user.role.value,
            "program_study": user.program_study,
            "semester": user.semester,
            "gpa": user.gpa,
            "last_ips": user.last_ips,
            "completed_credits": user.completed_credits,
            "advisor_id": user.advisor_id,
            "advisor_name": user.advisor_name,
        }

    async def get_profile(self, claims: TokenClaims) -> dict:
        user = await self._repository.get_user_by_id(claims.user_id)
        if user is None:
            return {
                "user_id": claims.user_id,
                "full_name": claims.full_name,
                "role": claims.role.value,
                "program_study": "Teknik Informatika",
                "semester": 5,
                "gpa": 3.85,
                "last_ips": 3.90,
                "completed_credits": 90,
                "advisor_name": "Teguh Tamrin, S.Kom., M.Kom.",
            }
        return self._public_user(user)

    async def get_catalog(self) -> dict:
        classes, cache_status = await self._schedule_service.get_catalog()
        result = []
        for item in classes:
            row = asdict(item)
            row["remaining_quota"] = item.remaining_quota
            row["schedule_label"] = item.schedule_label
            result.append(row)
        return {"cache_status": cache_status, "classes": result}

    async def _resolve_eligibility(self, student_id: str) -> StudentEligibility:
        eligibility = self._eligibility_cache.get_eligibility(student_id)
        if eligibility is not None:
            return eligibility
        inv = await self._repository.get_student_invoice(student_id)
        ukt_paid = True if inv is None else (inv.status == "PAID")
        eligibility = StudentEligibility(student_id=student_id, ukt_paid=ukt_paid, max_credits=24)
        self._eligibility_cache.upsert_eligibility(eligibility)
        return eligibility

    async def get_student_krs(self, student_id: str) -> dict:
        eligibility = await self._resolve_eligibility(student_id)
        invoice = await self._repository.get_student_invoice(student_id)
        rows = await self._repository.list_student_enrollments(student_id)

        items = []
        total_sks = 0
        overall_status = KRSStatus.DRAFT.value
        advisor_note = ""
        for rec in rows:
            cls = await self._repository.get_class(rec.class_id)
            if cls is None:
                continue
            total_sks += cls.credits
            overall_status = rec.status.value
            if rec.advisor_note:
                advisor_note = rec.advisor_note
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

        sig_src = f"{student_id}:{overall_status}:{','.join(i['class_id'] for i in items)}"
        verify_hash = hashlib.sha256(sig_src.encode("utf-8")).hexdigest()[:16].upper()
        return {
            "student_id": student_id,
            "ukt_paid": eligibility.ukt_paid,
            "max_credits": eligibility.max_credits,
            "total_credits": total_sks,
            "krs_status": overall_status if items else "EMPTY",
            "advisor_note": advisor_note,
            "verification_hash": f"NIFL-{verify_hash}",
            "invoice": asdict(invoice) if invoice else None,
            "enrollments": items,
        }

    async def pay_ukt_invoice(self, claims: TokenClaims) -> dict:
        """Memproses konfirmasi pembayaran VA UKT & memancarkan UKTPaidEvent asinkron."""
        if claims.role != UserRole.STUDENT:
            raise ForbiddenError("Pembayaran tagihan UKT hanya tersedia untuk akun Mahasiswa.")
        invoice = await self._repository.mark_invoice_paid(claims.user_id)
        await self._event_bus.publish(
            DomainEvent(
                event_name="UKTPaidEvent",
                payload={
                    "student_id": claims.user_id,
                    "invoice_id": invoice.invoice_id,
                    "ukt_paid": True,
                    "max_credits": 24,
                },
            )
        )
        return {"status": "PAID", "invoice": asdict(invoice)}

    async def enroll_class(self, claims: TokenClaims, class_id: str) -> dict:
        if claims.role != UserRole.STUDENT:
            raise ForbiddenError("Hanya akun Mahasiswa yang dapat mengisi KRS.")

        eligibility = await self._resolve_eligibility(claims.user_id)
        if not eligibility.ukt_paid:
            raise ForbiddenError(
                "Status UKT / herregistrasi belum lunas. Selesaikan pembayaran pada menu Tagihan UKT."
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
        if claims.role != UserRole.STUDENT:
            raise ForbiddenError("Hanya akun Mahasiswa yang dapat membatalkan mata kuliah KRS.")
        return await self._krs_service.drop_student(claims.user_id, class_id)

    async def submit_krs(self, claims: TokenClaims) -> dict:
        if claims.role != UserRole.STUDENT:
            raise ForbiddenError("Hanya akun Mahasiswa yang dapat mengajukan validasi KRS.")
        return await self._krs_service.submit_krs(claims.user_id)

    async def list_advisees_krs(self, claims: TokenClaims) -> dict:
        if claims.role not in (UserRole.ADVISOR, UserRole.ADMIN):
            raise ForbiddenError("Menu bimbingan hanya dapat diakses oleh Dosen PA atau Admin.")
        students = await self._repository.list_students()
        rows = []
        for stu in students:
            krs = await self.get_student_krs(stu.user_id)
            rows.append(
                {
                    "student_id": stu.user_id,
                    "full_name": stu.full_name,
                    "semester": stu.semester,
                    "gpa": stu.gpa,
                    **krs,
                }
            )
        return {"students": rows}

    async def approve_krs(self, claims: TokenClaims, student_id: str, note: str = "") -> dict:
        if claims.role != UserRole.ADVISOR:
            raise ForbiddenError("Hanya Dosen Pembimbing Akademik (PA) yang berwenang menyetujui KRS.")
        return await self._krs_service.approve_krs(
            student_id=student_id, advisor_id=claims.user_id, note=note
        )

    async def request_revision(self, claims: TokenClaims, student_id: str, note: str) -> dict:
        if claims.role != UserRole.ADVISOR:
            raise ForbiddenError("Hanya Dosen Pembimbing Akademik (PA) yang berwenang meminta revisi.")
        return await self._krs_service.request_revision(
            student_id=student_id, advisor_id=claims.user_id, note=note
        )

    async def admin_create_class(self, claims: TokenClaims, payload: dict) -> dict:
        if claims.role != UserRole.ADMIN:
            raise ForbiddenError("Hanya Admin Akademik / Kaprodi yang dapat membuka kelas baru.")
        course = CourseClass(
            class_id=str(payload["class_id"]).strip().upper(),
            course_code=str(payload["course_code"]).strip().upper(),
            course_name=str(payload["course_name"]).strip(),
            credits=int(payload["credits"]),
            day=str(payload["day"]).strip(),
            start_hour=int(payload["start_hour"]),
            end_hour=int(payload["end_hour"]),
            capacity=int(payload["capacity"]),
            enrolled=0,
            lecturer=str(payload.get("lecturer", "Tim Dosen Informatika")).strip(),
            room=str(payload.get("room", "Ruang FST-101")).strip(),
            semester_offer=int(payload.get("semester_offer", 5)),
        )
        created = await self._repository.create_class(course)
        self._schedule_service.invalidate_cache()
        await self._event_bus.publish(
            DomainEvent(
                event_name="ClassOpenedEvent",
                payload={"class_id": created.class_id, "capacity": created.capacity, "by": claims.user_id},
            )
        )
        return {"status": "CREATED", "class": asdict(created)}

    async def admin_update_capacity(self, claims: TokenClaims, class_id: str, new_capacity: int) -> dict:
        if claims.role != UserRole.ADMIN:
            raise ForbiddenError("Hanya Admin Akademik / Kaprodi yang dapat mengubah kuota kelas.")
        updated = await self._repository.update_class_capacity(class_id, int(new_capacity))
        self._schedule_service.invalidate_cache()
        await self._event_bus.publish(
            DomainEvent(
                event_name="ClassQuotaUpdatedEvent",
                payload={"class_id": updated.class_id, "capacity": updated.capacity, "by": claims.user_id},
            )
        )
        return {"status": "UPDATED", "class": asdict(updated)}
