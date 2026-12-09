"""[LAYER 5 — REPOSITORY] Production Persistent SQLite (WAL) & InMemory Repositories.

Pilar David Parnas : Information Hiding (Pilar #1) — Skema SQL & Lock tersembunyi penuh di sini!
Kebutuhan SRS      : PROB-02 & NFR-04 (Zero Race Condition: UPDATE ... WHERE enrolled < capacity)
Provided Interface : IKRSRepository
"""

import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from poc_siakad.contracts.domain_models import (
    ConflictError,
    CourseClass,
    DomainEvent,
    EnrollmentRecord,
    KRSStatus,
    NotFoundError,
    UKTInvoice,
    UserAccount,
    UserRole,
)
from poc_siakad.middleware.auth_sso import hash_password_pbkdf2

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "siakad_nifl.db"


def default_course_classes() -> list[CourseClass]:
    """Katalog mata kuliah resmi Program Studi Teknik Informatika — UNISNU Jepara."""
    return [
        CourseClass(
            class_id="TIF301-A",
            course_code="24TIF301",
            course_name="Analisis dan Desain Perangkat Lunak",
            credits=3,
            day="Senin",
            start_hour=8,
            end_hour=11,
            capacity=40,
            enrolled=0,
            lecturer="Teguh Tamrin, S.Kom., M.Kom.",
            room="Lab RPL-1",
            semester_offer=5,
        ),
        CourseClass(
            class_id="TIF302-A",
            course_code="24TIF302",
            course_name="Arsitektur & Komputasi Awan",
            credits=3,
            day="Selasa",
            start_hour=9,
            end_hour=12,
            capacity=40,
            enrolled=0,
            lecturer="Dr. Rendra Pratama, M.Kom.",
            room="Ruang FST-302",
            semester_offer=5,
        ),
        CourseClass(
            class_id="TIF303-B",
            course_code="24TIF303",
            course_name="Basis Data Terdistribusi",
            credits=3,
            day="Senin",
            start_hour=9,
            end_hour=12,
            capacity=35,
            enrolled=0,
            lecturer="Arif Budiman, M.Kom.",
            room="Lab Basis Data-2",
            semester_offer=5,
        ),
        CourseClass(
            class_id="TIF304-A",
            course_code="24TIF304",
            course_name="Keamanan Sistem Informasi (Kelas A)",
            credits=3,
            day="Rabu",
            start_hour=13,
            end_hour=16,
            capacity=5,
            enrolled=0,
            lecturer="Dr. Sinta Wijaya, M.T.",
            room="Lab Keamanan-1",
            semester_offer=5,
        ),
        CourseClass(
            class_id="TIF304-B",
            course_code="24TIF304",
            course_name="Keamanan Sistem Informasi (Kelas B)",
            credits=3,
            day="Kamis",
            start_hour=13,
            end_hour=16,
            capacity=35,
            enrolled=0,
            lecturer="Dr. Sinta Wijaya, M.T.",
            room="Ruang FST-204",
            semester_offer=5,
        ),
        CourseClass(
            class_id="TIF305-A",
            course_code="24TIF305",
            course_name="Pemrograman Mobile Multi-Platform",
            credits=3,
            day="Jumat",
            start_hour=8,
            end_hour=11,
            capacity=40,
            enrolled=0,
            lecturer="Hendra Kusuma, M.T.",
            room="Lab Mobile-1",
            semester_offer=5,
        ),
        CourseClass(
            class_id="TIF306-A",
            course_code="24TIF306",
            course_name="Interaksi Manusia dan Komputer",
            credits=3,
            day="Selasa",
            start_hour=13,
            end_hour=16,
            capacity=40,
            enrolled=0,
            lecturer="Rina Marlina, M.Kom.",
            room="Ruang FST-201",
            semester_offer=5,
        ),
        CourseClass(
            class_id="TIF307-A",
            course_code="24TIF307",
            course_name="Pembelajaran Mesin & Analitik Data",
            credits=3,
            day="Rabu",
            start_hour=8,
            end_hour=11,
            capacity=35,
            enrolled=0,
            lecturer="Dr. Bagus Santoso, M.Cs.",
            room="Lab AI-1",
            semester_offer=5,
        ),
        CourseClass(
            class_id="TIF308-A",
            course_code="24TIF308",
            course_name="Rekayasa Perangkat Lunak Lanjut",
            credits=3,
            day="Kamis",
            start_hour=8,
            end_hour=11,
            capacity=40,
            enrolled=0,
            lecturer="Teguh Tamrin, S.Kom., M.Kom.",
            room="Ruang FST-305",
            semester_offer=5,
        ),
    ]


def default_seed_users() -> list[UserAccount]:
    """Akun bawaan terenkripsi PBKDF2-HMAC-SHA256 (Mahasiswa, Dosen PA, & Admin)."""
    stu_pw = hash_password_pbkdf2("unisnu2026", salt_hex="a1b2c3d4e5f60718293a4b5c6d7e8f90")
    adv_pw = hash_password_pbkdf2("dosen2026", salt_hex="102030405060708090a0b0c0d0e0f001")
    adm_pw = hash_password_pbkdf2("admin2026", salt_hex="ffeeddccbbaa99887766554433221100")
    return [
        UserAccount(
            user_id="251240001661",
            username="251240001661",
            full_name="Indah Fitri Faristin",
            role=UserRole.STUDENT,
            password_hash=stu_pw,
            semester=5,
            gpa=3.89,
            last_ips=3.94,
            completed_credits=92,
        ),
        UserAccount(
            user_id="251240001700",
            username="251240001700",
            full_name="Fajar Suseno",
            role=UserRole.STUDENT,
            password_hash=stu_pw,
            semester=5,
            gpa=3.84,
            last_ips=3.88,
            completed_credits=90,
        ),
        UserAccount(
            user_id="251240001581",
            username="251240001581",
            full_name="Cholifia Kartika Putri",
            role=UserRole.STUDENT,
            password_hash=stu_pw,
            semester=5,
            gpa=3.87,
            last_ips=3.91,
            completed_credits=92,
        ),
        UserAccount(
            user_id="251240001611",
            username="251240001611",
            full_name="Nur Afaanin Aliyah Arianti",
            role=UserRole.STUDENT,
            password_hash=stu_pw,
            semester=5,
            gpa=3.90,
            last_ips=3.95,
            completed_credits=92,
        ),
        UserAccount(
            user_id="M0521001",
            username="M0521001",
            full_name="Nadia Kusuma Putri",
            role=UserRole.STUDENT,
            password_hash=stu_pw,
            semester=5,
            gpa=3.86,
            last_ips=3.91,
            completed_credits=92,
        ),
        UserAccount(
            user_id="M0521002",
            username="M0521002",
            full_name="Budi Santoso",
            role=UserRole.STUDENT,
            password_hash=stu_pw,
            semester=5,
            gpa=3.54,
            last_ips=3.60,
            completed_credits=88,
        ),
        UserAccount(
            user_id="PA01",
            username="PA01",
            full_name="Teguh Tamrin, S.Kom., M.Kom.",
            role=UserRole.ADVISOR,
            password_hash=adv_pw,
            program_study="Teknik Informatika (Dosen PA)",
            semester=0,
            gpa=0.0,
            last_ips=0.0,
            completed_credits=0,
        ),
        UserAccount(
            user_id="ADM01",
            username="ADM01",
            full_name="Admin BAAK FST UNISNU",
            role=UserRole.ADMIN,
            password_hash=adm_pw,
            program_study="Biro Administrasi Akademik",
            semester=0,
            gpa=0.0,
            last_ips=0.0,
            completed_credits=0,
        ),
    ]


def default_seed_invoices() -> list[UKTInvoice]:
    paid_ts = "2026-08-18T09:15:00+07:00"
    paid_ids = ["251240001661", "251240001700", "251240001581", "251240001611", "M0521001"]
    invoices = [
        UKTInvoice(
            invoice_id=f"INV-20261-{sid[-4:]}",
            student_id=sid,
            semester_label="Gasal 2026/2027",
            amount_idr=4_250_000,
            va_number=f"8801-2410-{sid[-4:]}",
            bank_name="Bank Jateng Syariah",
            status="PAID",
            paid_at=paid_ts,
        )
        for sid in paid_ids
    ]
    invoices.append(
        UKTInvoice(
            invoice_id="INV-20261-0002",
            student_id="M0521002",
            semester_label="Gasal 2026/2027",
            amount_idr=4_250_000,
            va_number="8801-2410-0002",
            bank_name="Bank Jateng Syariah",
            status="UNPAID",
            paid_at=None,
        )
    )
    return invoices


class SQLiteKRSRepository:
    """Repositori Produksi Persisten berbasis SQLite WAL + Atomic Conditional SQL Update.

    Menyembunyikan seluruh struktur tabel SQL di balik kontrak IKRSRepository (Parnas #1).
    """

    def __init__(
        self,
        db_path: str | Path = DEFAULT_DB_PATH,
        initial_classes: list[CourseClass] | None = None,
    ) -> None:
        self._db_path = str(db_path)
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._conn.execute("PRAGMA busy_timeout=5000;")
        self._lock = asyncio.Lock()
        self._init_schema(initial_classes)

    def _init_schema(self, initial_classes: list[CourseClass] | None) -> None:
        cur = self._conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id TEXT PRIMARY KEY,
                username TEXT UNIQUE NOT NULL,
                full_name TEXT NOT NULL,
                role TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                program_study TEXT NOT NULL,
                semester INTEGER NOT NULL,
                gpa REAL NOT NULL,
                last_ips REAL NOT NULL,
                completed_credits INTEGER NOT NULL,
                advisor_id TEXT NOT NULL,
                advisor_name TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS ukt_invoices (
                invoice_id TEXT PRIMARY KEY,
                student_id TEXT UNIQUE NOT NULL,
                semester_label TEXT NOT NULL,
                amount_idr INTEGER NOT NULL,
                va_number TEXT NOT NULL,
                bank_name TEXT NOT NULL,
                status TEXT NOT NULL,
                paid_at TEXT
            );
            CREATE TABLE IF NOT EXISTS course_classes (
                class_id TEXT PRIMARY KEY,
                course_code TEXT NOT NULL,
                course_name TEXT NOT NULL,
                credits INTEGER NOT NULL,
                day TEXT NOT NULL,
                start_hour INTEGER NOT NULL,
                end_hour INTEGER NOT NULL,
                capacity INTEGER NOT NULL,
                enrolled INTEGER NOT NULL DEFAULT 0,
                lecturer TEXT NOT NULL,
                room TEXT NOT NULL,
                semester_offer INTEGER NOT NULL DEFAULT 5
            );
            CREATE TABLE IF NOT EXISTS krs_enrollments (
                student_id TEXT NOT NULL,
                class_id TEXT NOT NULL,
                status TEXT NOT NULL,
                advisor_note TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                PRIMARY KEY (student_id, class_id)
            );
            CREATE TABLE IF NOT EXISTS domain_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_name TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                occurred_at TEXT NOT NULL
            );
            """
        )

        if cur.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            cur.executemany(
                """
                INSERT INTO users (
                    user_id, username, full_name, role, password_hash,
                    program_study, semester, gpa, last_ips, completed_credits,
                    advisor_id, advisor_name
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        u.user_id, u.username, u.full_name, u.role.value, u.password_hash,
                        u.program_study, u.semester, u.gpa, u.last_ips, u.completed_credits,
                        u.advisor_id, u.advisor_name,
                    )
                    for u in default_seed_users()
                ],
            )

        if cur.execute("SELECT COUNT(*) FROM ukt_invoices").fetchone()[0] == 0:
            cur.executemany(
                """
                INSERT INTO ukt_invoices (
                    invoice_id, student_id, semester_label, amount_idr,
                    va_number, bank_name, status, paid_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        inv.invoice_id, inv.student_id, inv.semester_label, inv.amount_idr,
                        inv.va_number, inv.bank_name, inv.status, inv.paid_at,
                    )
                    for inv in default_seed_invoices()
                ],
            )

        if cur.execute("SELECT COUNT(*) FROM course_classes").fetchone()[0] == 0:
            seeds = initial_classes if initial_classes is not None else default_course_classes()
            cur.executemany(
                """
                INSERT INTO course_classes (
                    class_id, course_code, course_name, credits, day,
                    start_hour, end_hour, capacity, enrolled, lecturer, room, semester_offer
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        c.class_id, c.course_code, c.course_name, c.credits, c.day,
                        c.start_hour, c.end_hour, c.capacity, c.enrolled,
                        c.lecturer, c.room, c.semester_offer,
                    )
                    for c in seeds
                ],
            )
        self._conn.commit()

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> UserAccount:
        return UserAccount(
            user_id=row["user_id"],
            username=row["username"],
            full_name=row["full_name"],
            role=UserRole(row["role"]),
            password_hash=row["password_hash"],
            program_study=row["program_study"],
            semester=row["semester"],
            gpa=row["gpa"],
            last_ips=row["last_ips"],
            completed_credits=row["completed_credits"],
            advisor_id=row["advisor_id"],
            advisor_name=row["advisor_name"],
        )

    @staticmethod
    def _row_to_invoice(row: sqlite3.Row) -> UKTInvoice:
        return UKTInvoice(
            invoice_id=row["invoice_id"],
            student_id=row["student_id"],
            semester_label=row["semester_label"],
            amount_idr=row["amount_idr"],
            va_number=row["va_number"],
            bank_name=row["bank_name"],
            status=row["status"],
            paid_at=row["paid_at"],
        )

    @staticmethod
    def _row_to_class(row: sqlite3.Row) -> CourseClass:
        return CourseClass(
            class_id=row["class_id"],
            course_code=row["course_code"],
            course_name=row["course_name"],
            credits=row["credits"],
            day=row["day"],
            start_hour=row["start_hour"],
            end_hour=row["end_hour"],
            capacity=row["capacity"],
            enrolled=row["enrolled"],
            lecturer=row["lecturer"],
            room=row["room"],
            semester_offer=row["semester_offer"],
        )

    async def get_user_by_login(self, identifier: str) -> UserAccount | None:
        row = self._conn.execute(
            "SELECT * FROM users WHERE LOWER(username) = LOWER(?) OR LOWER(user_id) = LOWER(?)",
            (identifier.strip(), identifier.strip()),
        ).fetchone()
        return self._row_to_user(row) if row else None

    async def get_user_by_id(self, user_id: str) -> UserAccount | None:
        row = self._conn.execute("SELECT * FROM users WHERE user_id = ?", (user_id,)).fetchone()
        return self._row_to_user(row) if row else None

    async def list_students(self) -> list[UserAccount]:
        rows = self._conn.execute(
            "SELECT * FROM users WHERE role = 'student' ORDER BY user_id"
        ).fetchall()
        return [self._row_to_user(r) for r in rows]

    async def get_student_invoice(self, student_id: str) -> UKTInvoice | None:
        row = self._conn.execute(
            "SELECT * FROM ukt_invoices WHERE student_id = ?", (student_id,)
        ).fetchone()
        return self._row_to_invoice(row) if row else None

    async def mark_invoice_paid(self, student_id: str) -> UKTInvoice:
        async with self._lock:
            now_iso = datetime.now(timezone.utc).isoformat()
            cur = self._conn.cursor()
            existing = cur.execute(
                "SELECT * FROM ukt_invoices WHERE student_id = ?", (student_id,)
            ).fetchone()
            if existing is None:
                inv_id = f"INV-20261-{student_id[-4:]}"
                cur.execute(
                    """
                    INSERT INTO ukt_invoices (
                        invoice_id, student_id, semester_label, amount_idr,
                        va_number, bank_name, status, paid_at
                    ) VALUES (?, ?, 'Gasal 2026/2027', 4250000, ?, 'Bank Jateng Syariah', 'PAID', ?)
                    """,
                    (inv_id, student_id, f"8801-2410-{student_id[-4:]}", now_iso),
                )
            else:
                cur.execute(
                    "UPDATE ukt_invoices SET status = 'PAID', paid_at = ? WHERE student_id = ?",
                    (now_iso, student_id),
                )
            self._conn.commit()
            updated = cur.execute(
                "SELECT * FROM ukt_invoices WHERE student_id = ?", (student_id,)
            ).fetchone()
            return self._row_to_invoice(updated)

    async def get_class(self, class_id: str) -> CourseClass | None:
        row = self._conn.execute(
            "SELECT * FROM course_classes WHERE class_id = ?", (class_id,)
        ).fetchone()
        return self._row_to_class(row) if row else None

    async def list_classes(self) -> list[CourseClass]:
        rows = self._conn.execute("SELECT * FROM course_classes ORDER BY class_id").fetchall()
        return [self._row_to_class(r) for r in rows]

    async def create_class(self, course: CourseClass) -> CourseClass:
        async with self._lock:
            cur = self._conn.cursor()
            exists = cur.execute(
                "SELECT 1 FROM course_classes WHERE class_id = ?", (course.class_id,)
            ).fetchone()
            if exists:
                raise ConflictError(f"Kode kelas {course.class_id} sudah terdaftar.", code="CLASS_EXISTS")
            cur.execute(
                """
                INSERT INTO course_classes (
                    class_id, course_code, course_name, credits, day,
                    start_hour, end_hour, capacity, enrolled, lecturer, room, semester_offer
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    course.class_id, course.course_code, course.course_name, course.credits,
                    course.day, course.start_hour, course.end_hour, course.capacity,
                    course.enrolled, course.lecturer, course.room, course.semester_offer,
                ),
            )
            self._conn.commit()
            return course

    async def update_class_capacity(self, class_id: str, new_capacity: int) -> CourseClass:
        async with self._lock:
            cur = self._conn.cursor()
            target = cur.execute(
                "SELECT * FROM course_classes WHERE class_id = ?", (class_id,)
            ).fetchone()
            if target is None:
                raise NotFoundError(f"Kelas {class_id} tidak ditemukan.")
            if new_capacity < int(target["enrolled"]):
                raise ConflictError(
                    f"Kapasitas baru ({new_capacity}) tidak boleh lebih kecil dari pendaftar saat ini ({target['enrolled']}).",
                    code="CAPACITY_BELOW_ENROLLED",
                )
            cur.execute(
                "UPDATE course_classes SET capacity = ? WHERE class_id = ?",
                (new_capacity, class_id),
            )
            self._conn.commit()
            updated = cur.execute(
                "SELECT * FROM course_classes WHERE class_id = ?", (class_id,)
            ).fetchone()
            return self._row_to_class(updated)

    async def list_student_enrollments(self, student_id: str) -> list[EnrollmentRecord]:
        rows = self._conn.execute(
            "SELECT student_id, class_id, status, advisor_note, created_at FROM krs_enrollments WHERE student_id = ? ORDER BY class_id",
            (student_id,),
        ).fetchall()
        return [
            EnrollmentRecord(
                student_id=r["student_id"],
                class_id=r["class_id"],
                status=KRSStatus(r["status"]),
                advisor_note=r["advisor_note"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    async def list_all_enrollments(self) -> dict[str, list[EnrollmentRecord]]:
        rows = self._conn.execute(
            "SELECT student_id, class_id, status, advisor_note, created_at FROM krs_enrollments ORDER BY student_id, class_id"
        ).fetchall()
        grouped: dict[str, list[EnrollmentRecord]] = {}
        for r in rows:
            grouped.setdefault(r["student_id"], []).append(
                EnrollmentRecord(
                    student_id=r["student_id"],
                    class_id=r["class_id"],
                    status=KRSStatus(r["status"]),
                    advisor_note=r["advisor_note"],
                    created_at=r["created_at"],
                )
            )
        return grouped

    async def reserve_seat_atomic(self, student_id: str, class_id: str) -> CourseClass:
        async with self._lock:
            cur = self._conn.cursor()
            target = cur.execute(
                "SELECT * FROM course_classes WHERE class_id = ?", (class_id,)
            ).fetchone()
            if target is None:
                raise NotFoundError(f"Kelas {class_id} tidak ditemukan.")

            existing = cur.execute(
                "SELECT 1 FROM krs_enrollments WHERE student_id = ? AND class_id = ?",
                (student_id, class_id),
            ).fetchone()
            if existing is not None:
                raise ConflictError(
                    f"Mahasiswa sudah terdaftar di kelas {class_id}.",
                    code="ALREADY_ENROLLED",
                )

            cur.execute(
                """
                UPDATE course_classes
                SET enrolled = enrolled + 1
                WHERE class_id = ? AND enrolled < capacity
                """,
                (class_id,),
            )
            if cur.rowcount == 0:
                self._conn.rollback()
                raise ConflictError(
                    f"Kuota kelas {class_id} sudah penuh ({target['enrolled']}/{target['capacity']}).",
                    code="QUOTA_FULL",
                )

            record = EnrollmentRecord(student_id=student_id, class_id=class_id)
            cur.execute(
                """
                INSERT INTO krs_enrollments (student_id, class_id, status, advisor_note, created_at)
                VALUES (?, ?, ?, '', ?)
                """,
                (record.student_id, record.class_id, record.status.value, record.created_at),
            )
            self._conn.commit()
            updated = cur.execute(
                "SELECT * FROM course_classes WHERE class_id = ?", (class_id,)
            ).fetchone()
            return self._row_to_class(updated)

    async def release_seat_atomic(self, student_id: str, class_id: str) -> CourseClass:
        async with self._lock:
            cur = self._conn.cursor()
            row = cur.execute(
                "SELECT status FROM krs_enrollments WHERE student_id = ? AND class_id = ?",
                (student_id, class_id),
            ).fetchone()
            if row is None:
                raise NotFoundError(f"Kelas {class_id} tidak ditemukan pada KRS Anda.")
            if row["status"] == KRSStatus.APPROVED.value:
                raise ConflictError(
                    "KRS yang sudah disetujui Dosen PA terkunci. Hubungi PA untuk pembukaan revisi.",
                    code="KRS_LOCKED",
                )
            cur.execute(
                "DELETE FROM krs_enrollments WHERE student_id = ? AND class_id = ?",
                (student_id, class_id),
            )
            cur.execute(
                "UPDATE course_classes SET enrolled = MAX(0, enrolled - 1) WHERE class_id = ?",
                (class_id,),
            )
            self._conn.commit()
            updated = cur.execute(
                "SELECT * FROM course_classes WHERE class_id = ?", (class_id,)
            ).fetchone()
            return self._row_to_class(updated)

    async def update_student_krs_status(
        self, student_id: str, status: KRSStatus, advisor_note: str = ""
    ) -> int:
        async with self._lock:
            cur = self._conn.cursor()
            cur.execute(
                "UPDATE krs_enrollments SET status = ?, advisor_note = ? WHERE student_id = ?",
                (status.value, advisor_note, student_id),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                raise NotFoundError(f"Belum ada mata kuliah KRS untuk mahasiswa {student_id}.")
            return cur.rowcount

    async def approve_student_krs(self, student_id: str, advisor_note: str = "") -> int:
        return await self.update_student_krs_status(
            student_id=student_id, status=KRSStatus.APPROVED, advisor_note=advisor_note
        )

    async def record_event(self, event: DomainEvent) -> None:
        async with self._lock:
            self._conn.execute(
                "INSERT INTO domain_events (event_name, payload_json, occurred_at) VALUES (?, ?, ?)",
                (event.event_name, json.dumps(event.payload), event.occurred_at),
            )
            self._conn.commit()

    async def list_recent_events(self, limit: int = 30) -> list[DomainEvent]:
        rows = self._conn.execute(
            "SELECT event_name, payload_json, occurred_at FROM domain_events ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            DomainEvent(
                event_name=r["event_name"],
                payload=json.loads(r["payload_json"]),
                occurred_at=r["occurred_at"],
            )
            for r in rows
        ]


class InMemoryAtomicKRSRepository:
    """Repositori alternatif berbasis RAM dengan asyncio.Lock per-kelas (Swappable via IKRSRepository)."""

    def __init__(self, initial_classes: list[CourseClass] | None = None) -> None:
        seeds = initial_classes if initial_classes is not None else default_course_classes()
        self._users: dict[str, UserAccount] = {u.user_id: u for u in default_seed_users()}
        self._invoices: dict[str, UKTInvoice] = {inv.student_id: inv for inv in default_seed_invoices()}
        self._classes: dict[str, CourseClass] = {c.class_id: c for c in seeds}
        self._class_locks: dict[str, asyncio.Lock] = {c.class_id: asyncio.Lock() for c in seeds}
        self._enrollments: dict[str, list[EnrollmentRecord]] = {}
        self._events: list[DomainEvent] = []

    async def get_user_by_login(self, identifier: str) -> UserAccount | None:
        low = identifier.strip().lower()
        for u in self._users.values():
            if u.username.lower() == low or u.user_id.lower() == low:
                return u
        return None

    async def get_user_by_id(self, user_id: str) -> UserAccount | None:
        return self._users.get(user_id)

    async def list_students(self) -> list[UserAccount]:
        return [u for u in self._users.values() if u.role == UserRole.STUDENT]

    async def get_student_invoice(self, student_id: str) -> UKTInvoice | None:
        return self._invoices.get(student_id)

    async def mark_invoice_paid(self, student_id: str) -> UKTInvoice:
        now_iso = datetime.now(timezone.utc).isoformat()
        existing = self._invoices.get(student_id)
        inv = UKTInvoice(
            invoice_id=existing.invoice_id if existing else f"INV-20261-{student_id[-4:]}",
            student_id=student_id,
            semester_label="Gasal 2026/2027",
            amount_idr=existing.amount_idr if existing else 4_250_000,
            va_number=existing.va_number if existing else f"8801-2410-{student_id[-4:]}",
            bank_name="Bank Jateng Syariah",
            status="PAID",
            paid_at=now_iso,
        )
        self._invoices[student_id] = inv
        return inv

    async def get_class(self, class_id: str) -> CourseClass | None:
        return self._classes.get(class_id)

    async def list_classes(self) -> list[CourseClass]:
        return list(self._classes.values())

    async def create_class(self, course: CourseClass) -> CourseClass:
        if course.class_id in self._classes:
            raise ConflictError(f"Kode kelas {course.class_id} sudah terdaftar.", code="CLASS_EXISTS")
        self._classes[course.class_id] = course
        self._class_locks[course.class_id] = asyncio.Lock()
        return course

    async def update_class_capacity(self, class_id: str, new_capacity: int) -> CourseClass:
        target = self._classes.get(class_id)
        if target is None:
            raise NotFoundError(f"Kelas {class_id} tidak ditemukan.")
        if new_capacity < target.enrolled:
            raise ConflictError("Kapasitas baru lebih kecil dari jumlah pendaftar.", code="CAPACITY_BELOW_ENROLLED")
        updated = CourseClass(**{**target.__dict__, "capacity": new_capacity})
        self._classes[class_id] = updated
        return updated

    async def list_student_enrollments(self, student_id: str) -> list[EnrollmentRecord]:
        return list(self._enrollments.get(student_id, []))

    async def list_all_enrollments(self) -> dict[str, list[EnrollmentRecord]]:
        return {sid: list(rows) for sid, rows in self._enrollments.items()}

    async def reserve_seat_atomic(self, student_id: str, class_id: str) -> CourseClass:
        lock = self._class_locks.get(class_id)
        if lock is None:
            raise NotFoundError(f"Kelas {class_id} tidak ditemukan.")
        async with lock:
            target = self._classes.get(class_id)
            if target is None:
                raise NotFoundError(f"Kelas {class_id} tidak ditemukan.")
            student_rows = self._enrollments.setdefault(student_id, [])
            if any(row.class_id == class_id for row in student_rows):
                raise ConflictError(f"Mahasiswa sudah terdaftar di kelas {class_id}.", code="ALREADY_ENROLLED")
            if target.enrolled >= target.capacity:
                raise ConflictError(f"Kuota kelas {class_id} sudah penuh.", code="QUOTA_FULL")
            updated = CourseClass(**{**target.__dict__, "enrolled": target.enrolled + 1})
            self._classes[class_id] = updated
            student_rows.append(EnrollmentRecord(student_id=student_id, class_id=class_id))
            return updated

    async def release_seat_atomic(self, student_id: str, class_id: str) -> CourseClass:
        lock = self._class_locks.get(class_id)
        if lock is None:
            raise NotFoundError(f"Kelas {class_id} tidak ditemukan.")
        async with lock:
            rows = self._enrollments.get(student_id, [])
            remaining = [r for r in rows if r.class_id != class_id]
            if len(remaining) == len(rows):
                raise NotFoundError(f"Kelas {class_id} tidak ditemukan pada KRS.")
            self._enrollments[student_id] = remaining
            target = self._classes[class_id]
            updated = CourseClass(**{**target.__dict__, "enrolled": max(0, target.enrolled - 1)})
            self._classes[class_id] = updated
            return updated

    async def update_student_krs_status(
        self, student_id: str, status: KRSStatus, advisor_note: str = ""
    ) -> int:
        rows = self._enrollments.get(student_id, [])
        if not rows:
            raise NotFoundError(f"Belum ada KRS untuk mahasiswa {student_id}.")
        for r in rows:
            r.status = status
            r.advisor_note = advisor_note
        return len(rows)

    async def approve_student_krs(self, student_id: str, advisor_note: str = "") -> int:
        return await self.update_student_krs_status(student_id, KRSStatus.APPROVED, advisor_note)

    async def record_event(self, event: DomainEvent) -> None:
        self._events.append(event)
        if len(self._events) > 200:
            self._events = self._events[-200:]

    async def list_recent_events(self, limit: int = 30) -> list[DomainEvent]:
        return list(reversed(self._events[-limit:]))
