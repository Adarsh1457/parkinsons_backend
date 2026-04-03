from datetime import date, datetime, timedelta

from extensions import db
from models import generate_uuid


class HealthProfile(db.Model):
    __tablename__ = "health_profiles"

    id = db.Column(db.String(36), primary_key=True, default=generate_uuid)
    user_id = db.Column(db.String(36), db.ForeignKey("users.id"), nullable=False, unique=True, index=True)
    overall_score = db.Column(db.Float, default=0.0, nullable=False)
    trend = db.Column(db.String(20), default="stable", nullable=False)
    total_sessions = db.Column(db.Integer, default=0, nullable=False)
    total_minutes = db.Column(db.Float, default=0.0, nullable=False)
    current_streak = db.Column(db.Integer, default=0, nullable=False)
    longest_streak = db.Column(db.Integer, default=0, nullable=False)
    last_session_at = db.Column(db.DateTime, nullable=True)
    low_risk_count = db.Column(db.Integer, default=0, nullable=False)
    moderate_risk_count = db.Column(db.Integer, default=0, nullable=False)
    elevated_risk_count = db.Column(db.Integer, default=0, nullable=False)
    high_risk_count = db.Column(db.Integer, default=0, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "overall_score": self.overall_score,
            "trend": self.trend,
            "total_sessions": self.total_sessions,
            "total_minutes": self.total_minutes,
            "current_streak": self.current_streak,
            "longest_streak": self.longest_streak,
            "last_session_at": self.last_session_at.isoformat() if self.last_session_at else None,
            "low_risk_count": self.low_risk_count,
            "moderate_risk_count": self.moderate_risk_count,
            "elevated_risk_count": self.elevated_risk_count,
            "high_risk_count": self.high_risk_count,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }

    def calculate_trend(self):
        from models.session import Session

        sessions = (
            Session.query.filter_by(user_id=self.user_id, deleted=False)
            .order_by(Session.created_at.desc())
            .limit(7)
            .all()
        )
        if len(sessions) < 3:
            self.trend = "stable"
            return self.trend

        recent = sessions[:3]
        older = sessions[3:]
        if not older:
            self.trend = "stable"
            return self.trend

        recent_avg = sum(s.health_score for s in recent) / len(recent)
        older_avg = sum(s.health_score for s in older) / len(older)
        diff = recent_avg - older_avg

        if diff > 5:
            self.trend = "improving"
        elif diff < -5:
            self.trend = "declining"
        else:
            self.trend = "stable"
        return self.trend

    def update_from_session(self, session):
        from models.session import Session

        self.total_sessions += 1
        self.total_minutes += float((session.duration_sec or 0.0) / 60.0)
        self.last_session_at = session.created_at

        label = session.risk_label
        if label == "Low Risk":
            self.low_risk_count += 1
        elif label == "Moderate Risk":
            self.moderate_risk_count += 1
        elif label == "Elevated Risk":
            self.elevated_risk_count += 1
        elif label == "High Risk":
            self.high_risk_count += 1

        cutoff = datetime.utcnow() - timedelta(days=7)
        recent = (
            Session.query.filter(
                Session.user_id == self.user_id,
                Session.deleted.is_(False),
                Session.created_at >= cutoff,
            )
            .order_by(Session.created_at.desc())
            .all()
        )
        if recent:
            self.overall_score = round(sum(s.health_score for s in recent) / len(recent), 2)

        self.calculate_trend()

        yesterday = date.today() - timedelta(days=1)
        had_session_yesterday = (
            Session.query.filter(
                Session.user_id == self.user_id,
                Session.deleted.is_(False),
                db.func.date(Session.created_at) == yesterday,
            ).count()
            > 0
        )
        if had_session_yesterday:
            self.current_streak += 1
        else:
            self.current_streak = 1

        if self.current_streak > self.longest_streak:
            self.longest_streak = self.current_streak

        db.session.commit()
