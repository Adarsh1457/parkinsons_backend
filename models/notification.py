from datetime import datetime

from extensions import db
from models import generate_uuid


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.String(36), primary_key=True, default=generate_uuid)
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False, index=True)
    guardian_id = db.Column(db.String(36), db.ForeignKey("guardians.id"), nullable=True, index=True)
    session_id = db.Column(db.String(36), db.ForeignKey("sessions.id"), nullable=True, index=True)
    notification_type = db.Column(db.String(30), nullable=False)
    channel = db.Column(db.String(20), nullable=False)
    message = db.Column(db.Text, nullable=False)
    sent_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    read_at = db.Column(db.DateTime, nullable=True)
    success = db.Column(db.Boolean, default=True, nullable=False)
    error_message = db.Column(db.Text, nullable=True)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "guardian_id": self.guardian_id,
            "session_id": self.session_id,
            "notification_type": self.notification_type,
            "channel": self.channel,
            "message": self.message,
            "sent_at": self.sent_at.isoformat() if self.sent_at else None,
            "is_read": self.is_read,
            "read_at": self.read_at.isoformat() if self.read_at else None,
            "success": self.success,
            "error_message": self.error_message,
        }
