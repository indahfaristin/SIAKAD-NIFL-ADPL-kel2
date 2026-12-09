"""[VERIFIKASI OTOMATIS] Production Architecture, Auth, RBAC, & Concurrency Tests.

Jalankan: python -m unittest discover -s poc_siakad/tests -v
"""

import asyncio
import json
import unittest

from poc_siakad.api.container import ApplicationContainer
from poc_siakad.api.server import AsyncKRSHTTPApp
from poc_siakad.contracts.domain_models import CourseClass
from poc_siakad.domain.services import KRSService
from poc_siakad.observer.event_bus import AuditLogObserver, DomainEventBus
from poc_siakad.repository.krs_repository import InMemoryAtomicKRSRepository, SQLiteKRSRepository


class TestSIAKADArchitecture(unittest.TestCase):
    def setUp(self) -> None:
        # Gunakan SQLite in-memory terisolasi per test agar bersih dan cepat
        self.container = ApplicationContainer(use_sqlite=True, db_path=":memory:")
        self.http_app = AsyncKRSHTTPApp(container=self.container)

    def _call(
        self, method: str, path: str, body: dict | None = None, token: str | None = None
    ) -> tuple[int, dict]:
        headers = {"content-type": "application/json"}
        if token is not None:
            headers["authorization"] = f"Bearer {token}"
        raw = json.dumps(body).encode("utf-8") if body is not None else b""
        return asyncio.run(self.http_app.dispatch(method, path, headers, raw))

    def _login(self, username: str, password: str) -> str:
        status, data = self._call(
            "POST", "/api/v1/auth/login", {"username": username, "password": password}
        )
        self.assertEqual(status, 200)
        return data["access_token"]

    def test_1_pbkdf2_login_jwt_logout_and_rbac(self) -> None:
        """NFR-03: Login PBKDF2-SHA256, penolakan 401 sandi salah/logout, & RBAC 403."""
        bad_status, _ = self._call(
            "POST", "/api/v1/auth/login", {"username": "251240001661", "password": "salah"}
        )
        self.assertEqual(bad_status, 401)

        no_tok, _ = self._call("POST", "/api/v1/krs/enroll", {"class_id": "TIF301-A"})
        self.assertEqual(no_tok, 401)

        advisor_token = self._login("PA01", "dosen2026")
        status_forb, _ = self._call(
            "POST", "/api/v1/krs/enroll", {"class_id": "TIF301-A"}, token=advisor_token
        )
        self.assertEqual(status_forb, 403)

        # Logout mencabut sesi JWT
        out_status, _ = self._call("POST", "/api/v1/auth/logout", {}, token=advisor_token)
        self.assertEqual(out_status, 200)
        revoked_status, _ = self._call("GET", "/api/v1/auth/me", token=advisor_token)
        self.assertEqual(revoked_status, 401)

    def test_2_decoupled_ukt_va_payment_unlocks_student(self) -> None:
        """PROB-03 / FR-05: Mahasiswa belum UKT ditolak 403, lalu aktif via pembayaran VA (UKTPaidEvent)."""
        token = self._login("M0521002", "unisnu2026")
        blocked, _ = self._call("POST", "/api/v1/krs/enroll", {"class_id": "TIF301-A"}, token=token)
        self.assertEqual(blocked, 403)

        pay_status, pay_data = self._call("POST", "/api/v1/billing/pay", {}, token=token)
        self.assertEqual(pay_status, 200)
        self.assertEqual(pay_data["status"], "PAID")

        allowed, _ = self._call("POST", "/api/v1/krs/enroll", {"class_id": "TIF301-A"}, token=token)
        self.assertEqual(allowed, 201)

    def test_3_conflict_submit_revision_approve_and_admin_quota(self) -> None:
        """FR-03 & FR-04: Bentrok 409, Submit -> Revisi PA -> Approve, & Admin ubah kuota."""
        stu_token = self._login("251240001661", "unisnu2026")
        adv_token = self._login("PA01", "dosen2026")
        adm_token = self._login("ADM01", "admin2026")

        ok_status, _ = self._call("POST", "/api/v1/krs/enroll", {"class_id": "TIF301-A"}, token=stu_token)
        self.assertEqual(ok_status, 201)

        # TIF303-B (Senin 09-12) bentrok dengan TIF301-A (Senin 08-11)
        conflict_status, cdata = self._call(
            "POST", "/api/v1/krs/enroll", {"class_id": "TIF303-B"}, token=stu_token
        )
        self.assertEqual(conflict_status, 409)
        self.assertEqual(cdata.get("code"), "SCHEDULE_CONFLICT")

        sub_st, _ = self._call("POST", "/api/v1/krs/submit", {}, token=stu_token)
        self.assertEqual(sub_st, 200)

        rev_st, _ = self._call(
            "POST", "/api/v1/krs/251240001661/revision", {"note": "Tambahkan 1 MK wajib"}, token=adv_token
        )
        self.assertEqual(rev_st, 200)

        app_st, app_data = self._call(
            "POST", "/api/v1/krs/251240001661/approve", {"note": "Disetujui PA"}, token=adv_token
        )
        self.assertEqual(app_st, 200)
        self.assertEqual(app_data["status"], "APPROVED")

        # Admin tambah kuota kelas
        upd_st, upd_data = self._call(
            "PATCH", "/api/v1/admin/classes/TIF304-A", {"capacity": 10}, token=adm_token
        )
        self.assertEqual(upd_st, 200)
        self.assertEqual(upd_data["class"]["capacity"], 10)

    def test_4_zero_race_condition_50_students_for_5_seats(self) -> None:
        """PROB-02 / NFR-04: 50 mahasiswa paralel rebutan 5 kursi -> tepat 5 masuk, 45 ditolak 409."""

        async def run_race() -> tuple[int, int, int]:
            container = ApplicationContainer(
                use_sqlite=True,
                db_path=":memory:",
                initial_classes=[
                    CourseClass(
                        class_id="RACE-101",
                        course_code="24TIF999",
                        course_name="Kelas Uji Konkurensi",
                        credits=3,
                        day="Kamis",
                        start_hour=8,
                        end_hour=10,
                        capacity=5,
                        enrolled=0,
                    )
                ],
            )

            async def attempt(idx: int) -> str:
                token = container.auth.issue_token(f"MHS-{idx:03d}", "student", f"Mhs {idx}")
                claims = container.auth.verify_token(token)
                try:
                    await container.facade.enroll_class(claims, "RACE-101")
                    return "OK"
                except Exception:
                    return "CONFLICT"

            results = await asyncio.gather(*(attempt(i) for i in range(50)))
            cls = await container.repository.get_class("RACE-101")
            assert cls is not None
            return results.count("OK"), results.count("CONFLICT"), cls.enrolled

        ok_count, conflict_count, final_enrolled = asyncio.run(run_race())
        self.assertEqual(ok_count, 5)
        self.assertEqual(conflict_count, 45)
        self.assertEqual(final_enrolled, 5)

    def test_5_repository_swap_information_hiding(self) -> None:
        """Parnas Pillar #1: Menukar SQLite <-> InMemoryRepository tanpa ubah KRSService."""

        async def run_swap(repo) -> tuple[int, int]:
            bus = DomainEventBus()
            observer = AuditLogObserver()
            bus.subscribe("KRSEnrolledEvent", observer)
            service = KRSService(repository=repo, event_bus=bus)

            async def attempt(idx: int) -> bool:
                try:
                    await service.enroll_student(f"SWAP-{idx}", "TIF304-A")
                    return True
                except Exception:
                    return False

            outcomes = await asyncio.gather(*(attempt(i) for i in range(25)))
            return outcomes.count(True), len(observer.events)

        s1, e1 = asyncio.run(run_swap(SQLiteKRSRepository(":memory:")))
        s2, e2 = asyncio.run(run_swap(InMemoryAtomicKRSRepository()))
        self.assertEqual((s1, e1), (5, 5))
        self.assertEqual((s2, e2), (5, 5))


if __name__ == "__main__":
    unittest.main()
