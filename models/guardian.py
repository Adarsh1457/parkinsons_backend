import secrets
from datetime import datetime

from flask import current_app
from flask_mail import Message

from extensions import db, mail
from models import generate_uuid


class Guardian(db.Model):
    __tablename__ = "guardians"

    id = db.Column(db.String(36), primary_key=True, default=generate_uuid)
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(20), nullable=True)
    relationship = db.Column(db.String(50), nullable=True)
    is_verified = db.Column(db.Boolean, default=False, nullable=False)
    verification_token = db.Column(db.String(100), nullable=True, index=True)
    notify_elevated = db.Column(db.Boolean, default=True, nullable=False)
    notify_high = db.Column(db.Boolean, default=True, nullable=False)
    notify_trend = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    notifications = db.relationship("Notification", backref="guardian", lazy=True)

    def generate_verification_token(self):
        token = secrets.token_urlsafe(32)
        self.verification_token = token
        return token

    def send_verification_email(self):
        token = self.verification_token or self.generate_verification_token()
        base_url = current_app.config.get("PUBLIC_BASE_URL", "http://localhost:5000")
        verify_url = f"{base_url}/api/guardians/verify/{token}"

        subject = "Verify Guardian Email - Parkinson's Voice Health Monitor"
        body = (
            f"Hello {self.name},\n\n"
            f"You were added as a guardian for health alerts.\n"
            f"Please verify your email by visiting:\n{verify_url}\n\n"
            "If you did not expect this, ignore this message."
        )
        html = (
            f"<p>Hello {self.name},</p>"
            "<p>You were added as a guardian for health alerts.</p>"
            f"<p><a href=\"{verify_url}\">Click here to verify your email</a></p>"
            "<p>If you did not expect this, ignore this message.</p>"
        )

        msg = Message(subject=subject, recipients=[self.email], body=body, html=html)
        mail.send(msg)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "name": self.name,
            "email": self.email,
            "phone": self.phone,
            "relationship": self.relationship,
            "is_verified": self.is_verified,
            "notify_elevated": self.notify_elevated,
            "notify_high": self.notify_high,
            "notify_trend": self.notify_trend,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
