"""Repository Pattern implementations hiding storage & concurrency internals."""

import asyncio
import sqlite3
from pathlib import Path

from poc_siakad.domain_models import (
    ConflictError,
    CourseClass,
    EnrollmentRecord,
    KRSStatus,
    NotFoundError,
)


def default_course_classes() -> list[CourseClass]:
    """Seed representative SIAKAD UNS course classes for PoC & stress testing."""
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
        ),
        CourseClass(
            class_id="TIF304-A",
            course_code="24TIF304",
            course_name="Keamanan Sistem Informasi",
            credits=3,
            day="Rabu",
            start_hour=13,
            end_hour=16,
            capacity=5,
            enrolled=0,
        ),
    ]


class InMemoryAtomicKRSRepository:
    """High-throughput repository using per-class asyncio locks to prevent race conditions."""

    def __init__(self, initial_classes: list[CourseClass] | None = None) -> None:
        seeds = initial_classes if initial_classes is not None else default_course_classes()
        self._classes: dict[str, CourseClass] = {c.class_id: c for c in seeds}
        self._class_locks: dict[str, asyncio.Lock] = {
            c.class_id: asyncio.Lock() for c in seeds
        }
        self._enrollments: dict[str, list[EnrollmentRecord]] = {}

    async def get_class(self, class_id: str) -> CourseClass | None:
        return self._classes.get(class_id)

    async def list_classes(self) -> list[CourseClass]:
        return list(self._classes.values())

    async def list_student_enrollments(self, student_id: str) -> list[EnrollmentRecord]:
        return list(self._enrollments.get(student_id, []))

    async def reserve_seat_atomic(self, student_id: str, class_id: str) -> CourseClass:
        """Atomically verify duplicate enrollment & remaining quota under class lock."""
        lock = self._class_locks.get(class_id)
        if lock is None:
            raise NotFoundError(f"Kelas {class_id} tidak ditemukan.")

        async with lock:
            target = self._classes.get(class_id)
            if target is None:
                raise NotFoundError(f"Kelas {class_id} tidak ditemukan.")

            student_rows = self._enrollments.setdefault(student_id, [])
            if any(row.class_id == class_id for row in student_rows):
                raise ConflictError(f"Mahasiswa sudah terdaftar di kelas {class_id}.")

            if target.enrolled >= target.capacity:
                raise ConflictError(f"Kuota kelas {class_id} sudah penuh.")

            updated = CourseClass(
                class_id=target.class_id,
                course_code=target.course_code,
                course_name=target.course_name,
                credits=target.credits,
                day=target.day,
                start_hour=target.start_hour,
                end_hour=target.end_hour,
                capacity=target.capacity,
                enrolled=target.enrolled + 1,
            )
            self._classes[class_id] = updated
            student_rows.append(EnrollmentRecord(student_id=student_id, class_id=class_id))
            return updated

    async def approve_student_krs(self, student_id: str) -> int:
        rows = self._enrollments.get(student_id, [])
        if not rows:
            raise NotFoundError(f"Belum ada KRS untuk mahasiswa {student_id}.")
        for row in rows:
            row.status = KRSStatus.APPROVED
        return len(rows)


class SQLiteKRSRepository:
    """SQLite-backed IKRSRepository proving Parnas Information Hiding & SQL atomic guard.

    Internal SQL table names and columns are completely hidden behind IKRSRepository.
    """

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = asyncio.Lock()
        self._init_schema()

    def _init_schema(self) -> None:
        cur = self._conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS course_classes (
                class_id TEXT PRIMARY KEY,
                course_code TEXT NOT NULL,
                course_name TEXT NOT NULL,
                credits INTEGER NOT NULL,
                day TEXT NOT NULL,
                start_hour INTEGER NOT NULL,
                end_hour INTEGER NOT NULL,
                capacity INTEGER NOT NULL,
                enrolled INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS krs_enrollments (
                student_id TEXT NOT NULL,
                class_id TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (student_id, class_id)
            );
            """
        )
        if cur.execute("SELECT COUNT(*) FROM course_classes").fetchone()[0] == 0:
            cur.executemany(
                """
                INSERT INTO course_classes
                (class_id, course_code, course_name, credits, day, start_hour, end_hour, capacity, enrolled)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        c.class_id,
                        c.course_code,
                        c.course_name,
                        c.credits,
                        c.day,
                        c.start_hour,
                        c.end_hour,
                        c.capacity,
                        c.enrolled,
                    )
                    for c in default_course_classes()
                ],
            )
        self._conn.commit()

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
        )

    async def get_class(self, class_id: str) -> CourseClass | None:
        row = self._conn.execute(
            "SELECT * FROM course_classes WHERE class_id = ?", (class_id,)
        ).fetchone()
        return self._row_to_class(row) if row else None

    async def list_classes(self) -> list[CourseClass]:
        rows = self._conn.execute("SELECT * FROM course_classes").fetchall()
        return [self._row_to_class(r) for r in rows]

    async def list_student_enrollments(self, student_id: str) -> list[EnrollmentRecord]:
        rows = self._conn.execute(
            "SELECT student_id, class_id, status, created_at FROM krs_enrollments WHERE student_id = ?",
            (student_id,),
        ).fetchall()
        return [
            EnrollmentRecord(
                student_id=r["student_id"],
                class_id=r["class_id"],
                status=KRSStatus(r["status"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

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
                raise ConflictError(f"Mahasiswa sudah terdaftar di kelas {class_id}.")

            # Atomic conditional update prevents over-enrollment even under contention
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
                raise ConflictError(f"Kuota kelas {class_id} sudah penuh.")

            record = EnrollmentRecord(student_id=student_id, class_id=class_id)
            cur.execute(
                """
                INSERT INTO krs_enrollments (student_id, class_id, status, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (record.student_id, record.class_id, record.status.value, record.created_at),
            )
            self._conn.commit()
            updated = cur.execute(
                "SELECT * FROM course_classes WHERE class_id = ?", (class_id,)
            ).fetchone()
            return self._row_to_class(updated)

    async def approve_student_krs(self, student_id: str) -> int:
        async with self._lock:
            cur = self._conn.cursor()
            cur.execute(
                "UPDATE krs_enrollments SET status = ? WHERE student_id = ?",
                (KRSStatus.APPROVED.value, student_id),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                raise NotFoundError(f"Belum ada KRS untuk mahasiswa {student_id}.")
            return cur.rowcount
