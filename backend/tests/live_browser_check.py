"""Run six-role browser acceptance in a disposable local demo, then clean it up."""

import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from cryptography.fernet import Fernet
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
URI = os.getenv(
    "MONGODB_URL", "mongodb://127.0.0.1:27037/?replicaSet=interviewspar_demo"
)
assert urlsplit(URI).hostname in {"localhost", "127.0.0.1", "::1"}, (
    "Browser checks require loopback MongoDB."
)
RUN_ID = uuid4().hex
DATABASE = "interviewspar_demo_ci_check_" + RUN_ID[:16]
assert DATABASE != "interviewspar_demo" and DATABASE.startswith(
    "interviewspar_demo_ci_check_"
)
# The URI's replicaSet value names the MongoDB replica set, never the test database.
# Every read/write below selects DATABASE explicitly; the persistent demo is untouched.


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def run():
    api_port, web_port = free_port(), free_port()
    origin = f"http://127.0.0.1:{web_port}"
    env = {
        **os.environ,
        "MONGODB_URL": URI,
        "MONGODB_DATABASE": DATABASE,
        "JWT_SECRET": "ci-synthetic-auth-key-for-disposable-test-only",
        "MFA_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        "ADMIN_MFA_REQUIRED": "false",
        "APP_ENV": "test",
        "SMTP_HOST": "",
        "SMTP_FROM": "",
        "SMTP_USERNAME": "",
        "SMTP_PASSWORD": "",
        "GROQ_API_KEY": "",
        "JUDGE0_API_URL": "",
        "JUDGE0_API_KEY": "",
        "CLIENT_ORIGIN": origin,
        "PUBLIC_APP_URL": origin,
        "APP_DEMO_MODE": "true",
        "VITE_DEMO_MODE": "true",
        "API_PROXY_TARGET": f"http://127.0.0.1:{api_port}",
        "CI_BASE_URL": origin,
    }
    os.environ.update(env)
    from app.database import init_db, db
    from app.demo_data import seed_demo

    init_db()
    seed_demo(db)
    db.ci_run_owner.insert_one({"_id": "current", "run_id": RUN_ID})
    processes = []
    try:
        with tempfile.TemporaryDirectory() as directory:
            with (Path(directory) / "services.log").open("w+") as log:
                for command, cwd in (
                    (
                        [
                            sys.executable,
                            "-m",
                            "uvicorn",
                            "main:app",
                            "--host",
                            "127.0.0.1",
                            "--port",
                            str(api_port),
                            "--no-access-log",
                        ],
                        ROOT / "backend",
                    ),
                    (
                        [
                            shutil.which("npm"),
                            "run",
                            "dev",
                            "--",
                            "--host",
                            "127.0.0.1",
                            "--port",
                            str(web_port),
                            "--strictPort",
                        ],
                        ROOT / "frontend",
                    ),
                ):
                    processes.append(
                        subprocess.Popen(
                            command,
                            cwd=cwd,
                            env=env,
                            stdout=log,
                            stderr=log,
                            start_new_session=os.name != "nt",
                        )
                    )
                deadline = time.monotonic() + 45
                with httpx.Client(timeout=2) as probe:
                    while time.monotonic() < deadline:
                        if any(p.poll() is not None for p in processes):
                            raise RuntimeError(
                                "A disposable test service failed to start."
                            )
                        try:
                            if probe.get(origin + "/api/ready").status_code == 200:
                                break
                        except httpx.HTTPError:
                            pass
                        time.sleep(0.25)
                    else:
                        raise RuntimeError("Disposable test startup timed out.")
                result = subprocess.run(
                    [shutil.which("npm"), "run", "test:browser", "--", *sys.argv[1:]],
                    cwd=ROOT / "frontend",
                    env=env,
                )
                return result.returncode
    finally:
        for process in reversed(processes):
            if process.poll() is None:
                if os.name != "nt":
                    os.killpg(process.pid, signal.SIGTERM)
                else:
                    process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
        cleanup = MongoClient(URI, serverSelectionTimeoutMS=5000)
        try:
            marker = cleanup[DATABASE].ci_run_owner.find_one(
                {"_id": "current", "run_id": RUN_ID}
            )
            if (
                DATABASE == "interviewspar_demo"
                or not DATABASE.startswith("interviewspar_demo_ci_check_")
                or not marker
            ):
                raise RuntimeError(
                    "Cleanup refused: target is not this run's disposable database."
                )
            cleanup.drop_database(DATABASE)
        finally:
            cleanup.close()


if __name__ == "__main__":
    raise SystemExit(run())
