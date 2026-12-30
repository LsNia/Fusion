"""Run a private E2E API. The database exists only for this process's lifetime."""
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

def loopback_port(name: str, fallback: int) -> int:
    raw = os.getenv(name, str(fallback))
    if not raw.isascii() or not raw.isdecimal() or not 1024 <= int(raw) <= 65535:
        raise ValueError(f"{name} must name a numeric TCP port between 1024 and 65535")
    return int(raw)


api_port = loopback_port("FUSION_TEST_API_PORT", 18641)
web_port = loopback_port("FUSION_TEST_WEB_PORT", 18642)
if api_port == web_port:
    raise ValueError("E2E API and web ports must differ")

BACKEND = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(BACKEND))
uri = "file:velvet_e2e?mode=memory&cache=shared"
# Force a transient database, even if the caller has a real DATABASE_URL.
os.environ.update(
    DATABASE_URL="sqlite:///" + uri + "&uri=true",
    ALLOWED_ORIGINS=f"http://127.0.0.1:{web_port}",
    COOKIE_SECURE="false",
)

if __name__ == "__main__":
    import uvicorn
    from alembic import command
    from alembic.config import Config
    from app.db import SessionLocal
    from app.main import app
    from app.seed import seed

    with closing(sqlite3.connect(uri, uri=True)) as anchor:
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
        with SessionLocal.begin() as session:
            # Match the release's explicit all-or-nothing thirteen-edition import.
            # All calls must share this process and transaction: the SQLite
            # memory database cannot be initialized by a separate subprocess.
            seed(session, edition="p5r")
            if os.getenv("FUSION_TEST_SMT5") == "1":
                seed(session, edition="smt5")
                seed(session, edition="smt5v")
            elif os.getenv("FUSION_TEST_SMT5_ORIGINAL") == "1":
                seed(session, edition="smt5")
            elif os.getenv("FUSION_TEST_SMT5V") == "1":
                seed(session, edition="smt5v")
            elif os.getenv("FUSION_TEST_SMT4") == "1":
                seed(session, edition="smt4")
                seed(session, edition="smt4a")
            elif os.getenv("FUSION_TEST_SMT3") == "1":
                seed(session, edition="smt3")
            else:
                seed(session, edition="p5")
                seed(session, edition="p3r")
                seed(session, edition="p4g")
                seed(session, edition="p4")
                seed(session, edition="p3")
                seed(session, edition="p3-fes")
                seed(session, edition="p3p")
                seed(session, edition="p2-is")
                seed(session, edition="p2-ep")
                seed(session, edition="p1-ps1")
                seed(session, edition="p1-psp")
                seed(session, edition="p5s")
        uvicorn.run(app, host="127.0.0.1", port=api_port, access_log=False)


