"""Launcher Aplikasi SIAKAD NIFL (Production Mode — SQLite WAL Persisten).

Jalankan dari folder root proyek:
    python -m poc_siakad.run_app
Lalu buka browser ke:
    http://127.0.0.1:8000
"""

import asyncio
import sys

from poc_siakad.api.server import serve


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    try:
        asyncio.run(serve(host="127.0.0.1", port=port, use_sqlite=True))
    except KeyboardInterrupt:
        print("\nServer SIAKAD NIFL berhenti dengan aman.")


if __name__ == "__main__":
    main()
