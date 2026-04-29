import os
from pathlib import Path

from dotenv import load_dotenv


ROOT_DIR = Path(__file__).resolve().parents[2]
load_dotenv(ROOT_DIR / ".env")

SECRET_KEY = os.getenv("SECRET_KEY") or "fallback_secret"
ALGORITHM = os.getenv("ALGORITHM") or "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", 60))
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
TESSERACT_CMD = os.getenv("TESSERACT_CMD")
REDIS_URL = os.getenv("REDIS_URL") or "redis://localhost:6379/0"
REDIS_REQUIRED = os.getenv("REDIS_REQUIRED", "true").strip().lower() in {"1", "true", "yes"}
FREE_USER_DAILY_TOKEN_LIMIT = int(os.getenv("FREE_USER_DAILY_TOKEN_LIMIT", 10000))
TOKEN_USAGE_WARNING_THRESHOLD = float(os.getenv("TOKEN_USAGE_WARNING_THRESHOLD", 0.8))
FREE_USER_ROLES = set(
    role.strip() for role in os.getenv("FREE_USER_ROLES", "guest,viewer").split(",") if role.strip()
)
RATE_LIMIT_RULES = {
    "POST:/login": (
        int(os.getenv("RATE_LIMIT_LOGIN", 5)),
        int(os.getenv("RATE_LIMIT_LOGIN_WINDOW", 60)),
    ),
    "POST:/upload": (
        int(os.getenv("RATE_LIMIT_UPLOAD", 10)),
        int(os.getenv("RATE_LIMIT_UPLOAD_WINDOW", 60)),
    ),
    "POST:/query": (
        int(os.getenv("RATE_LIMIT_QUERY", 20)),
        int(os.getenv("RATE_LIMIT_QUERY_WINDOW", 60)),
    ),
}
CHAT_SUMMARY_THRESHOLD = int(os.getenv("CHAT_SUMMARY_THRESHOLD", 5))
IMAGE_OCR_MODEL = os.getenv("IMAGE_OCR_MODEL") or "llama-3.2-11b-vision-preview"
