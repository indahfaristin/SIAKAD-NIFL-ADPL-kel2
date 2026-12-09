# SIAKAD NIFL — Redesain Arsitektur Portal Pengisian KRS Serentak (PjBL ADPL)

Proyek Akhir *Project-Based Learning (PjBL)* mata kuliah **Analisis dan Desain Perangkat Lunak (ADPL / 24TIF301)** — Program Studi Teknik Informatika, **Universitas Islam Nahdlatul Ulama (UNISNU) Jepara**.

- **Dosen Pengampu:** Teguh Tamrin, S.Kom., M.Kom.
- **Studi Kasus:** Opsi A — SIAKAD Mobile Multi-Platform & Portal Pengisian KRS Serentak (`15.000 concurrent users`)
- **Skema Pengerjaan:** Skema 2 — Minimal Backend + Proof of Concept (PoC) + Stress Test Empiris
- **Prototipe Figma v3.0 (40 Layar + 45 Variables + 8 Flows):** [Buka Prototipe SIAKAD NIFL di Figma](https://www.figma.com/design/dugdpKgsXNcktzqGIcC0Mh/SIAKAD-NIFL---Redesain-KRS--ADPL-)

---

## Tim Penyusun — Kelompok 2

| No | Nama Lengkap | NIM | Peran |
| :--- | :--- | :--- | :--- |
| 1 | **Indah Fitri Faristin** | `251240001661` | Ketua / Business Analyst (SRS, RTM & Paper IEEE) |
| 2 | **Fajar Suseno** | `251240001700` | Software Architect (IEEE 42010, StarUML & 3 Pilar Parnas) |
| 3 | **Cholifia Kartika Putri** | `251240001581` | UI/UX Designer (Figma Multi-Platform 40 Layar & Design System) |
| 4 | **Nur Afaanin Aliyah Arianti** | `251240001611` | Backend & QA Engineer (PoC Python, Race Guard & Stress Test) |

---

## Ringkasan Arsitektur (IEEE 42010 & 3 Pilar David Parnas)

Proyek ini menyelesaikan tiga kegagalan arsitektural pada portal KRS konvensional:
1. **`PROB-01` (Lag & `HTTP 504 Gateway Timeout` pada 15.000 VU):** Diselesaikan melalui *API Gateway*, *Read-Through Cache* pada katalog mata kuliah (`ScheduleService`), dan *async HTTP/1.1 keep-alive*.
2. **`PROB-02` (*Race Condition* Kuota Kelas):** Diselesaikan melalui *per-class atomic lock* (`InMemoryAtomicKRSRepository`) dan *conditional atomic SQL update* (`UPDATE classes SET enrolled = enrolled + 1 WHERE id = ? AND enrolled < capacity` pada `SQLiteKRSRepository`).
3. **`PROB-03` (*Tight Coupling* Akademik–Billing UKT–Jadwal):** Diselesaikan melalui **3 Pilar Modularitas David Parnas** (*Information Hiding*, *High Cohesion*, *Low Coupling*), kontrak abstrak (`poc_siakad/interfaces.py`), dan **Observer Pattern** (`DomainEventBus`).

![IEEE 42010 Component Diagram](diagrams/fig1_component.png)

### Struktur Folder Arsitektur (`poc_siakad/` — 1:1 Component Diagram + Live Web Portal)

```text
poc_siakad/
├── contracts/       # Provided & Required Interfaces + Domain Models (Parnas Information Hiding)
├── middleware/      # OAuth2 / JWT HS256 & RBAC Guard (NFR-03)
├── facade/          # Facade Pattern — KRSOrchestrationFacade (Pintu tunggal Web & Mobile)
├── domain/          # High Cohesion — ScheduleService (Cache), KRSService, BillingEligibilityCache
├── repository/      # Repository Pattern — Per-Class Atomic Lock & SQLite SQL Atomic Update
├── observer/        # Observer Pattern — DomainEventBus & 3 Subscriber asinkron (Low Coupling)
├── api/             # DI Composition Root (container.py) + Async HTTP/1.1 & FastAPI Server
├── frontend/        # Live Interactive Web Portal SIAKAD NIFL (Desktop/Mobile + Dark Mode!)
├── tests/           # 5 Automated Unit & Concurrency Tests (termasuk SQLite Swap & 50-VU Race)
├── scripts/         # Stress Test Runner (3.000 Req / 80 VU), Grafana k6, & AST Coupling Audit
└── run_demo.py      # 1-Perintah Launcher -> http://127.0.0.1:8000
```

| Layer / File | Peran Arsitektur & Design Pattern | Coupling |
| :--- | :--- | :---: |
| `contracts/domain_models.py` | Entitas domain & exception HTTP terstruktur (`401`, `403`, `404`, `409`) | `0` |
| `contracts/interfaces.py` | Kontrak abstrak **Provided/Required Interfaces** (*Information Hiding*) | `1` |
| `middleware/auth_sso.py` | **OAuth2 / JWT HS256** & otorisasi RBAC (`student`, `advisor`) | `1` |
| `repository/krs_repository.py` | **Repository Pattern** (`InMemoryAtomicKRSRepository` & `SQLiteKRSRepository`) | `1` |
| `observer/event_bus.py` | **Observer Pattern** (`DomainEventBus` + 3 subscriber asinkron) | `2` |
| `domain/services.py` | **High Cohesion**: `BillingEligibilityCache`, `ScheduleService`, `KRSService` | `2` |
| `facade/krs_facade.py` | **Facade Pattern**: `KRSOrchestrationFacade` (pintu tunggal Web & Mobile) | `2` |
| `api/server.py` & `main_fastapi.py` | Adapter REST API Async HTTP/1.1 (+ Web Portal) & FastAPI | `2` |
| `api/container.py` | *Dependency Injection Composition Root* | `6` |

---

## Daftar Endpoint REST API & Live Web Portal

| Method | Endpoint | Auth / Role | Deskripsi |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Public | **Live Web Portal SIAKAD NIFL** (Desktop/Mobile Responsive + Dark Mode) |
| `POST` | `/api/v1/auth/sso-token` | Public | Menerbitkan token `JWT HS256` SSO |
| `GET` | `/api/v1/krs/catalog` | Public / JWT | Mengambil katalog MK & sisa kuota dari *Read-Cache* |
| `GET` | `/api/v1/krs/my` | Bearer JWT | Mengambil draft KRS, total SKS, & status UKT mahasiswa |
| `POST` | `/api/v1/krs/enroll` | Bearer JWT (`student`) | Mengambil kelas KRS dengan *Atomic Seat Guard* (`201` / `403` / `409`) |
| `POST` | `/api/v1/krs/drop` | Bearer JWT (`student`) | Membatalkan kelas & mengembalikan 1 kursi atomik (`200`) |
| `POST` | `/api/v1/krs/{student_id}/approve` | Bearer JWT (`advisor`) | Persetujuan KRS oleh Dosen PA (`KRSApprovedEvent`) |
| `POST` | `/api/v1/billing/events/ukt-paid` | Event Hook | Simulasi event pelunasan UKT asinkron (`UKTPaidEvent`) |
| `POST` | `/api/v1/demo/race-test` | Public Demo | Simulasi live 50 VU berebut 5 kursi `TIF304-A` |

---

## Cara Menjalankan & Mereproduksi Pengujian (Zero Docker / Zero Dependency!)

Cukup menggunakan **Python 3.10+**:

```bash
# 1. Jalankan Server Produksi SQLite WAL + Aplikasi Web SIAKAD NIFL (Terminal 1)
python -m poc_siakad.run_app
# -> Buka browser ke: http://127.0.0.1:8000
# Akun SSO Bawaan (PBKDF2-SHA256):
#   Mahasiswa (Lunas UKT) : 251240001661 / unisnu2026
#   Mahasiswa (Belum UKT) : M0521002     / unisnu2026
#   Dosen PA (Validasi)   : PA01         / dosen2026
#   Admin BAAK / Kaprodi  : ADM01        / admin2026

# 2. Jalankan Unit Test (PBKDF2 Auth, UKT VA, Bentrok 409, Race 50 VU, SQLite Swap)
python -m unittest discover -s poc_siakad/tests -v

# 3. Jalankan Stress Test 3.000 Request / 80 Concurrent VU (Terminal 2 saat server aktif)
python -m poc_siakad.scripts.stress_test_runner http://127.0.0.1:8000

# 4. Jalankan Audit Kualitas & Coupling Statis AST (3 Pilar Parnas)
python -m poc_siakad.scripts.audit_code

# (Opsional) Jika Grafana k6 terpasang:
k6 run poc_siakad/scripts/stress_test_k6.js
```

---

## Hasil Verifikasi Empiris

![Stress Test & Audit Benchmark](diagrams/fig6_stress_test_benchmark.png)

| Metrik | Target NFR | Hasil Empiris PoC | Status |
| :--- | :---: | :---: | :---: |
| **Throughput (`NFR-01`)** | `>= 300 RPS` | **5.742,22 RPS** *(19,1x target)* | **PASS** |
| **Latency P95 (`NFR-02`)** | `<= 1.500 ms` | **17,94 ms** *(83,6x lebih cepat)* | **PASS** |
| **HTTP `500 / 504` Error** | `0%` | **0 request (0,00%)** | **PASS** |
| **Race Guard (`TIF304-A`)** | `enrolled <= 5` | **5 / 5 enrolled** (595 ditolak `409 Conflict`) | **PASS** |
| **Unit Test & SQLite Swap** | `5/5 PASS` | **5/5 OK (`0,036s`)** | **PASS** |

---

## Berkas Diagram Sumber
- **StarUML (`.mdj`):** `diagrams/02_Arsitektur_SIAKAD_NIFL.mdj`
- **Draw.io (`.drawio`):** `diagrams/02_Diagram_Arsitektur_SIAKAD_NIFL.drawio`
