import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "salonhub-dev-secret-key-change-in-production")
    DATABASE_PATH = Path(os.environ.get("DATABASE_PATH", str(BASE_DIR / "database" / "salonhub.db")))
    UPLOAD_FOLDER = BASE_DIR / "static" / "images"
    ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "svg"}
    MAX_CONTENT_LENGTH = 4 * 1024 * 1024  # 4 MB max upload
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
    TIME_SLOTS = [
        "09:00", "09:30", "10:00", "10:30",
        "11:00", "11:30", "12:00", "12:30",
        "13:00", "13:30", "14:00", "14:30",
        "15:00", "15:30", "16:00", "16:30",
        "17:00", "17:30", "18:00", "18:30",
        "19:00", "19:30",
    ]
    CITIES = [
        "Jaitipur, Nalanda, Bihar",
        "Bihar Sharif, Nalanda, Bihar",
        "Rajgir, Nalanda, Bihar",
        "Nalanda, Bihar",
        "Harnaut, Nalanda, Bihar",
        "Hilsa, Nalanda, Bihar",
        "Chandi, Nalanda, Bihar",
        "Islampur, Nalanda, Bihar",
        "Ekangarsarai, Nalanda, Bihar",
        "Asthawan, Nalanda, Bihar",
        "Silao, Nalanda, Bihar",
        "Noorsarai, Nalanda, Bihar",
        "Rahui, Nalanda, Bihar",
        "Giriak, Nalanda, Bihar",
        "Sarmera, Nalanda, Bihar",
        "Bind, Nalanda, Bihar",
        "Parbalpur, Nalanda, Bihar",
        "Ben, Nalanda, Bihar",
        "Karai Parsurai, Nalanda, Bihar",
        "Tharthari, Nalanda, Bihar",
        "Katrisarai, Nalanda, Bihar",
        "Nagarnausa, Nalanda, Bihar",
        "Patna, Bihar",
        "Bakhtiyarpur, Patna, Bihar",
    ]
