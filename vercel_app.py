"""Vercel service adapter; ordinary Uvicorn startup stays in backend/main.py."""
import os
from pathlib import Path
import sys

# Keep the shared root ml/ package available alongside backend/app imports.
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("APP_ENV", "production")
os.environ.setdefault("ADMIN_MFA_REQUIRED", "true")
os.environ.setdefault("BACKGROUND_JOBS_ENABLED", "false")
os.environ.setdefault("RESUME_MAX_FILE_BYTES", str(4 * 1024 * 1024))
os.environ["APP_DEMO_MODE"] = "false"

host = (
    os.getenv("VERCEL_PROJECT_PRODUCTION_URL")
    if os.getenv("VERCEL_ENV") == "production"
    else os.getenv("VERCEL_URL")
)
if host and all(character not in host for character in "/\\ \r\n\t"):
    origin = "https://" + host
    os.environ.setdefault("CLIENT_ORIGIN", origin)
    os.environ.setdefault("PUBLIC_APP_URL", origin)

from main import app  # noqa: E402,F401
