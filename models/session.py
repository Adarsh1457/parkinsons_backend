from datetime import datetime

from extensions import db
from models import generate_uuid


VALID_GAME_TYPES = {
    "fappy_bird",
    "ai_chatter",
    "call_recorder",
    "voice_task_aah",
    "voice_task_pitch",
    "voice_task_volume",
    "voice_task_syllables",
    "voice_task_hum",
    "manual_input",
    "direct_upload",
}


class Session(db.Model):
    __tablename__ = "sessions"

    id = db.Column(db.String(36), primary_key=True, default=generate_uuid)
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False, index=True)
    game_type = db.Column(db.String(50), nullable=False)
    duration_sec = db.Column(db.Float, nullable=True)
    risk_score = db.Column(db.Float, nullable=False)
    risk_label = db.Column(db.String(30), nullable=False)
    health_score = db.Column(db.Float, nullable=False)
    features = db.Column(db.JSON, nullable=True)
    top_features = db.Column(db.JSON, nullable=True)
    audio_path = db.Column(db.String(256), nullable=True)
    notification_sent = db.Column(db.Boolean, default=False, nullable=False)
    game_meta = db.Column(db.JSON, nullable=True)
    deleted = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    notifications = db.relationship("Notification", backref="session", lazy=True)

    @staticmethod
    def compute_health_score(risk_score):
        return round((1.0 - float(risk_score)) * 100.0, 1)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "game_type": self.game_type,
            "duration_sec": self.duration_sec,
            "risk_score": self.risk_score,
            "risk_label": self.risk_label,
            "health_score": self.health_score,
            "features": self.features,
            "top_features": self.top_features,
            "audio_path": self.audio_path,
            "notification_sent": self.notification_sent,
            "game_meta": self.game_meta,
            "deleted": self.deleted,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }

    def to_summary(self):
        return {
            "id": self.id,
            "game_type": self.game_type,
            "duration_sec": self.duration_sec,
            "risk_score": self.risk_score,
            "risk_label": self.risk_label,
            "health_score": self.health_score,
            "top_features": self.top_features,
            "notification_sent": self.notification_sent,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
