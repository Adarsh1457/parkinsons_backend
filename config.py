import os
from datetime import timedelta


_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
_LOCAL_ARTIFACTS_DIR = os.path.join(_BACKEND_DIR, "artifacts")
_SIBLING_ARTIFACTS_DIR = os.path.abspath(
    os.path.join(_BACKEND_DIR, "..", "parkinson_voice_awareness", "artifacts")
)


class Config:
    # Core
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-change-in-production")
    DEBUG = False

    # Database
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///parkinsons.db")
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # JWT
    JWT_SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "jwt-secret-change-in-prod")
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=24)
    JWT_REFRESH_TOKEN_EXPIRES = timedelta(days=30)

    # File uploads
    UPLOAD_FOLDER = "uploads"
    MAX_AUDIO_SIZE_MB = 50
    ALLOWED_AUDIO_EXTENSIONS = {"wav", "mp3", "ogg", "flac", "m4a", "webm"}

    # ML Model path (point to existing trained model)
    MODEL_ARTIFACTS_PATH = os.environ.get(
        "MODEL_ARTIFACTS_PATH",
        _LOCAL_ARTIFACTS_DIR if os.path.isdir(_LOCAL_ARTIFACTS_DIR) else _SIBLING_ARTIFACTS_DIR,
    )

    # ElevenLabs live voice assistant
    ELEVENLABS_API_KEY = os.environ.get("ELEVENLABS_API_KEY", "")
    ELEVENLABS_VOICE_AGENT_ID = os.environ.get(
        "ELEVENLABS_VOICE_AGENT_ID",
        "agent_2501kna0hy7cf448jtsn68rk56zd",
    )

    # Email (for guardian alerts)
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "smtp.gmail.com")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 587))
    MAIL_USE_TLS = True
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "")

    # Risk thresholds for notifications
    NOTIFICATION_THRESHOLD_ELEVATED = 0.65
    NOTIFICATION_THRESHOLD_HIGH = 0.85
    CONSECUTIVE_SESSIONS_TO_ALERT = 2

    # Health score settings
    HEALTH_SCORE_WINDOW_DAYS = 7
    MIN_SESSIONS_FOR_TREND = 3
    SCHEDULER_ENABLED = os.environ.get("SCHEDULER_ENABLED", "true").lower() == "true"


class DevelopmentConfig(Config):
    DEBUG = True


class ProductionConfig(Config):
    DEBUG = False


config = {
    "development": DevelopmentConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}
