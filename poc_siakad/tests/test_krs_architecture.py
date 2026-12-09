"""[VERIFIKASI OTOMATIS] Unit & Concurrency Tests Arsitektur SIAKAD NIFL.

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
from poc_siakad.repository.krs_repository import SQLiteKRSRepository


class TestSIAKADArchitecture(unittest.TestCase):
    def setUp(self) -> None:
        self.http_app = AsyncKRSHTTPApp()

    def _call(
        self, method: str, path: str, body: dict | None = None, token: str | None = None
    ) -> tuple[int, dict]:
        headers = {"content-type": "application/json"}
        if token is not None:
            headers["authorization"] = f"Bearer {token}"
        raw = json.dumps(body).encode("utf-8") if body is not None else b""
        return asyncio.run(self.http_app.dispatch(method, path, headers, raw))

    def _get_token(self, user_id: str, role: str = "student") -> str:
        status, data = self._call(
            "POST",
            "/api/v1/auth/sso-token",
            {"user_id": user_id, "role": role, "full_name": f"User {user_id}"},
        )
        self.assertEqual(status, 200)
        return data["access_token"]

    def test_1_auth_jwt_required_and_rbac(self) -> None:
        """NFR-03: Tanpa token -> 401; Dosen mencoba enroll mahasiswa -> 403."""
        status, _ = self._call("POST", "/api/v1/krs/enroll", {"class_id": "TIF301-A"})
        self.assertEqual(status, 401)

        advisor_token = self._get_token("PA01", role="advisor")
        status_forb, _ = self._call(
            "POST", "/api/v1/krs/enroll", {"class_id": "TIF301-A"}, token=advisor_token
        )
        self.assertEqual(status_forb, 403)

    def test_2_decoupled_billing_event_unlocks_student(self) -> None:
        """PROB-03 / FR-05: Mahasiswa belum UKT diblokir 403, lalu aktif via UKTPaidEvent."""
        token = self._get_token("M0521002", role="student")
        blocked, _ = self._call("POST", "/api/v1/krs/enroll", {"class_id": "TIF301-A"}, token=token)
        self.assertEqual(blocked, 403)

        ev_status, _ = self._call(
            "POST",
            "/api/v1/billing/events/ukt-paid",
            {"student_id": "M0521002", "ukt_paid": True, "max_credits": 24},
        )
        self.assertEqual(ev_status, 200)

        allowed, _ = self._call("POST", "/api/v1/krs/enroll", {"class_id": "TIF301-A"}, token=token)
        self.assertEqual(allowed, 201)

    def test_3_schedule_conflict_drop_and_advisor_approval(self) -> None:
        """FR-03 & FR-04: Bentrok Senin 08-11 vs 09-12 -> 409; Drop & Validasi PA -> APPROVED."""
        student_token = self._get_token("M0521001", role="student")
        advisor_token = self._get_token("PA01", role="advisor")

        ok_status, _ = self._call(
            "POST", "/api/v1/krs/enroll", {"class_id": "TIF301-A"}, token=student_token
        )
        self.assertEqual(ok_status, 201)

        # TIF303-B (Senin 09-12) bentrok dengan TIF301-A (Senin 08-11)
        conflict_status, conflict_data = self._call(
            "POST", "/api/v1/krs/enroll", {"class_id": "TIF303-B"}, token=student_token
        )
        self.assertEqual(conflict_status, 409)
        self.assertEqual(conflict_data.get("code"), "SCHEDULE_CONFLICT")

        # Uji Drop kelas & ambil ulang
        drop_status, _ = self._call(
            "POST", "/api/v1/krs/drop", {"class_id": "TIF301-A"}, token=student_token
        )
        self.assertEqual(drop_status, 200)
        re_ok, _ = self._call(
            "POST", "/api/v1/krs/enroll", {"class_id": "TIF302-A"}, token=student_token
        )
        self.assertEqual(re_ok, 201)

        app_status, app_data = self._call(
            "POST", "/api/v1/krs/M0521001/approve", token=advisor_token
        )
        self.assertEqual(app_status, 200)
        self.assertEqual(app_data["status"], "APPROVED")

    def test_4_zero_race_condition_50_students_for_5_seats(self) -> None:
        """PROB-02 / NFR-04: 50 mahasiswa paralel rebutan 5 kursi -> tepat 5 masuk, 45 ditolak 409."""

        async def run_race() -> tuple[int, int, int]:
            container = ApplicationContainer(
                initial_classes=[
                    CourseClass(
                        class_id="RACE-101",
                        course_code="24TIF999",
                        course_name="Kelas Rebutan Kuota",
                        credits=3,
                        day="Kamis",
                        start_hour=8,
                        end_hour=10,
                        capacity=5,
                        enrolled=0,
                    )
                ]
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

    def test_5_sqlite_repository_swap_information_hiding(self) -> None:
        """Parnas Pillar #1: Menukar InMemory -> SQLiteKRSRepository tanpa ubah KRSService."""

        async def run_sqlite_race() -> tuple[int, int]:
            repo = SQLiteKRSRepository(":memory:")
            bus = DomainEventBus()
            observer = AuditLogObserver()
            bus.subscribe("KRSEnrolledEvent", observer)
            service = KRSService(repository=repo, event_bus=bus)

            async def attempt(idx: int) -> bool:
                try:
                    await service.enroll_student(f"SQLMHS-{idx}", "TIF304-A")
                    return True
                except Exception:
                    return False

            outcomes = await asyncio.gather(*(attempt(i) for i in range(25)))
            cls = await repo.get_class("TIF304-A")
            assert cls is not None
            return outcomes.count(True), len(observer.events)

        successes, emitted_events = asyncio.run(run_sqlite_race())
        self.assertEqual(successes, 5)
        self.assertEqual(emitted_events, 5)


if __name__ == "__main__":
    unittest.main()
