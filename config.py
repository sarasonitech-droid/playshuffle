"""Configuration for PlayShuffle MITS Gwalior Campus Portal."""

import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

_raw_db_path = os.environ.get("PLAYSHUFFLE_DB", str(DATA_DIR / "playshuffle.db")).strip()
_db_path_obj = Path(_raw_db_path)
if not _db_path_obj.is_absolute():
    _db_path_obj = BASE_DIR / _db_path_obj
_db_path_obj.parent.mkdir(parents=True, exist_ok=True)
DB_PATH = str(_db_path_obj)


def _load_jwt_secret() -> str:
    env_secret = os.environ.get("PLAYSHUFFLE_JWT_SECRET") or os.environ.get("SECRET_KEY")
    if env_secret and env_secret.strip():
        return env_secret.strip()
    runtime_file = DATA_DIR / ".runtime_jwt_secret"
    if runtime_file.exists():
        return runtime_file.read_text(encoding="utf-8").strip()
    generated = secrets.token_urlsafe(48)
    runtime_file.write_text(generated, encoding="utf-8")
    return generated


JWT_SECRET = _load_jwt_secret()
JWT_ALGORITHM = "HS256"
JWT_EXPIRY_HOURS = 24 * 7

ALLOWED_EMAIL_DOMAIN = "mitsgwl.ac.in"
OTP_EXPIRY_MINUTES = 10

# Optional SMTP configuration read from environment / .env
SMTP_HOST = os.environ.get("SMTP_HOST", "").strip()
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587") or "587")
SMTP_USER = os.environ.get("SMTP_USER", "").strip()
SMTP_PASS = os.environ.get("SMTP_PASS", "").strip()
SMTP_FROM = os.environ.get("SMTP_FROM", "noreply@mitsgwl.ac.in").strip()

INTEREST_CATALOG = [
    "AI & ML",
    "Competitive Coding",
    "Web Dev",
    "Cybersecurity",
    "Robotics & IoT",
    "Chess",
    "Music & Jamming",
    "Photography",
    "Gaming & Esports",
    "Basketball & Sports",
    "Design & UI/UX",
    "Startups & Finance",
    "Anime & Sci-Fi",
    "Debate & Quiz",
]

BRANCH_OPTIONS = [
    "CSE",
    "IT",
    "AI & DS",
    "CSE (IoT)",
    "ECE",
    "EE",
    "ME",
    "CE",
    "Chemical",
    "Architecture",
]

YEAR_OPTIONS = ["1st Year", "2nd Year", "3rd Year", "4th Year", "M.Tech / PG"]
