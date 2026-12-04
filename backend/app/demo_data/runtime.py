"""Local demo environment; never changes the application's .env file."""
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import time

from dotenv import dotenv_values
from pymongo import MongoClient
from pymongo.errors import OperationFailure, PyMongoError

from app.demo_data import DEMO_DATABASE, DEMO_MONGODB_URL, ensure_demo_database

ROOT = Path(__file__).resolve().parents[3]
STATE = ROOT / "backend" / ".demo"


def demo_settings():
    values = dotenv_values(ROOT / "backend" / ".env")
    return (os.getenv("DEMO_MONGODB_URL") or values.get("DEMO_MONGODB_URL") or DEMO_MONGODB_URL,
            os.getenv("DEMO_DATABASE") or values.get("DEMO_DATABASE") or DEMO_DATABASE)


def local_port(preferred):
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("127.0.0.1", preferred))
        except OSError:
            probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def spawn(args, **kwargs):
    return subprocess.Popen(args, start_new_session=os.name != "nt",
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0, **kwargs)


def stop(process):
    if process is None or process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True)
    else:
        os.killpg(process.pid, signal.SIGTERM)
    try:
        process.wait(timeout=12)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
        process.wait(timeout=5)


def persistent_secret():
    STATE.mkdir(parents=True, exist_ok=True)
    STATE.chmod(0o700)
    path = STATE / "auth.key"
    try:
        with path.open("x", encoding="utf8") as handle:
            handle.write(secrets.token_urlsafe(48))
        path.chmod(0o600)
    except FileExistsError:
        pass
    return path.read_text(encoding="utf8").strip()


def persistent_mfa_key():
    from cryptography.fernet import Fernet
    STATE.mkdir(parents=True, exist_ok=True)
    path = STATE / "mfa.fernet.key"
    try:
        descriptor = os.open(path, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as output:
            output.write(Fernet.generate_key())
    except FileExistsError:
        pass
    return path.read_text().strip()


def environment(uri, database, origin="http://127.0.0.1:5174", runner=True):
    # Validate the database without opening or selecting the normal app database.
    class Target:
        name = database
    ensure_demo_database(Target())
    values = dotenv_values(ROOT / "backend" / ".env")
    result = {**os.environ, "MONGODB_URL": uri, "MONGODB_DATABASE": database,
              "JWT_SECRET": persistent_secret(), "CLIENT_ORIGIN": origin,
              "MFA_ENCRYPTION_KEY": persistent_mfa_key(), "ADMIN_MFA_REQUIRED": "false", "APP_ENV": "development",
              "APP_DEMO_MODE": "true", "VITE_DEMO_MODE": "true",
              "PUBLIC_APP_URL": origin, "SMTP_HOST": "", "SMTP_FROM": "",
              "SMTP_USERNAME": "", "SMTP_PASSWORD": "", "GROQ_API_KEY": "",
              "JUDGE0_API_URL": "", "JUDGE0_API_KEY": "", "JUDGE0_AUTH_HEADER": "X-Auth-Token",
              "JUDGE0_API_HOST": "",
              "POLICY_OPERATOR_NAME": "DEMO operator — fictional testing workspace",
              "POLICY_OPERATOR_ADDRESS": "Fictional local demo. No commercial service or real address.",
              "POLICY_SUPPORT_EMAIL": "demo.support@example.com", "POLICY_PRIVACY_EMAIL": "demo.privacy@example.com",
              "POLICY_GRIEVANCE_EMAIL": "demo.grievance@example.com",
              "POLICY_ELIGIBILITY_TEXT": "Fictional test accounts only. Do not enter real personal information.",
              "POLICY_RETENTION_TEXT": "Local demo records persist until you explicitly reset this demo workspace. This is not a production retention policy."}
    from urllib.parse import urlsplit
    endpoint = os.getenv("JUDGE0_API_URL") or values.get("JUDGE0_API_URL") or ""
    if runner and urlsplit(endpoint).hostname in {"127.0.0.1", "localhost", "::1"}:
        for name in ("JUDGE0_API_URL", "JUDGE0_API_KEY", "JUDGE0_AUTH_HEADER", "JUDGE0_API_HOST",
                     "JUDGE0_CASE_TIMEOUT_SECONDS", "JUDGE0_RUN_TIMEOUT_SECONDS"):
            if name in os.environ or values.get(name) is not None:
                result[name] = os.getenv(name, values.get(name) or "")
    return result


def ensure_mongo(uri):
    """Attach to configured demo Mongo, or start only our dedicated local instance."""
    probe = MongoClient(uri, serverSelectionTimeoutMS=1000, connectTimeoutMS=1000)
    try:
        probe.admin.command("ping")
        return None
    except PyMongoError:
        if uri != DEMO_MONGODB_URL:
            raise RuntimeError("The configured demo MongoDB is unavailable. Check DEMO_MONGODB_URL; normal application settings were not changed.") from None
    finally:
        probe.close()
    executable = shutil.which("mongod")
    if not executable:
        raise RuntimeError("MongoDB server (mongod) was not found. Install MongoDB Community or add its bin folder to PATH, reopen the terminal, then run this demo again. On Windows the folder is usually C:\\Program Files\\MongoDB\\Server\\<version>\\bin. You may also set DEMO_MONGODB_URL for a dedicated demo replica-set connection.")
    STATE.mkdir(parents=True, exist_ok=True)
    database_path = STATE / "mongo"
    database_path.mkdir(exist_ok=True)
    output = (STATE / "mongo.log").open("ab")
    process = spawn([executable, "--dbpath", str(database_path), "--replSet", "interviewspar_demo",
                     "--port", "27037", "--bind_ip", "127.0.0.1"], stdout=output, stderr=output)
    output.close()
    direct = MongoClient("mongodb://127.0.0.1:27037/?directConnection=true",
                         serverSelectionTimeoutMS=500, connectTimeoutMS=500)
    try:
        deadline = time.monotonic() + 40
        initialized = False
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError("Demo MongoDB could not start. See backend/.demo/mongo.log; existing services were not changed.")
            try:
                state = direct.admin.command("hello")
                if state.get("isWritablePrimary"):
                    return process
                if not initialized:
                    try:
                        direct.admin.command("replSetGetStatus")
                    except OperationFailure as error:
                        if error.code != 94:
                            raise
                        direct.admin.command("replSetInitiate", {"_id": "interviewspar_demo",
                            "members": [{"_id": 0, "host": "127.0.0.1:27037"}]})
                    initialized = True
            except PyMongoError:
                pass
            time.sleep(.2)
        raise RuntimeError("Demo MongoDB did not become ready. See backend/.demo/mongo.log.")
    except Exception:
        stop(process)
        raise
    finally:
        direct.close()
