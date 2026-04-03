from datetime import datetime, timedelta

import requests
from flask import current_app
from flask_mail import Message

from extensions import db, mail
from models.guardian import Guardian
from models.health_profile import HealthProfile
from models.notification import Notification
from models.session import Session
from models.user import User


def _log_notification(user_id, session_id, guardian_id, notif_type, channel, message, success_flag, error_message=None):
    notif = Notification(
        user_id=user_id,
        guardian_id=guardian_id,
        session_id=session_id,
        notification_type=notif_type,
        channel=channel,
        message=message,
        success=bool(success_flag),
        error_message=error_message,
    )
    db.session.add(notif)
    db.session.commit()
    return notif


def _recent_notification_exists(user_id, notif_type, within_hours):
    cutoff = datetime.utcnow() - timedelta(hours=within_hours)
    return (
        Notification.query.filter(
            Notification.user_id == user_id,
            Notification.notification_type == notif_type,
            Notification.sent_at >= cutoff,
            Notification.success.is_(True),
        ).count()
        > 0
    )


def send_guardian_email(user, guardian, session, notif_type):
    subject = f"Health Alert: {user.name}'s voice health needs attention"
    message = (
        f"Dear {guardian.name},\n\n"
        "This is an automated alert from the Parkinson's Voice Health Monitor app.\n\n"
        f"ALERT TYPE: {notif_type}\n"
        f"Date and Time: {session.created_at}\n"
        f"Session Type: {session.game_type}\n"
        f"Risk Level: {session.risk_label}\n"
        f"Health Score: {session.health_score}/100\n"
        f"Key Voice Signals: {', '.join(session.top_features or [])}\n\n"
        "IMPORTANT: This app is an awareness tool only.\n"
        "It does NOT provide a medical diagnosis.\n"
    )
    try:
        msg = Message(subject=subject, recipients=[guardian.email], body=message)
        mail.send(msg)
        _log_notification(user.id, session.id, guardian.id, notif_type, "email", message, True)
        return True
    except Exception as exc:
        print(f"[ERROR] Guardian email send failed: {exc}")
        _log_notification(user.id, session.id, guardian.id, notif_type, "email", message, False, str(exc))
        return False


def send_push_to_user(user, session, notif_type):
    if not user.push_token:
        return False

    title = "Voice Health Alert"
    body = f"Your recent session showed {session.risk_label}. Tap to view your health report."
    payload = {
        "to": user.push_token,
        "title": title,
        "body": body,
        "data": {"screen": "Profile", "session_id": session.id, "type": notif_type},
    }
    try:
        resp = requests.post("https://exp.host/--/api/v2/push/send", json=payload, timeout=8)
        ok = resp.status_code < 400
        _log_notification(user.id, session.id, None, notif_type, "push", body, ok, None if ok else resp.text)
        return ok
    except Exception as exc:
        print(f"[ERROR] Push send failed: {exc}")
        _log_notification(user.id, session.id, None, notif_type, "push", body, False, str(exc))
        return False


def _should_send_consecutive_alert(user_id):
    threshold = float(current_app.config["NOTIFICATION_THRESHOLD_ELEVATED"])
    n = int(current_app.config["CONSECUTIVE_SESSIONS_TO_ALERT"])
    recent = (
        Session.query.filter_by(user_id=user_id, deleted=False)
        .order_by(Session.created_at.desc())
        .limit(n)
        .all()
    )
    if len(recent) < n:
        return False
    return all(float(s.risk_score) >= threshold for s in recent)


def check_and_notify(session):
    try:
        user = User.query.get(session.user_id)
        if not user:
            return False

        if not user.notifications_enabled:
            return False

        profile = HealthProfile.query.filter_by(user_id=user.id).first()
        if not profile or profile.total_sessions < 3:
            return False

        guardians = Guardian.query.filter_by(user_id=user.id, is_verified=True).all()
        if not guardians and not user.push_token:
            return False

        any_sent = False
        risk_score = float(session.risk_score)
        high_threshold = float(current_app.config["NOTIFICATION_THRESHOLD_HIGH"])

        if session.risk_label == "High Risk" and risk_score >= high_threshold:
            if not _recent_notification_exists(user.id, "high_risk", 6):
                for g in guardians:
                    if g.notify_high:
                        any_sent = send_guardian_email(user, g, session, "high_risk") or any_sent
                any_sent = send_push_to_user(user, session, "high_risk") or any_sent

        if _should_send_consecutive_alert(user.id):
            if not _recent_notification_exists(user.id, "consecutive_alert", 24):
                for g in guardians:
                    if g.notify_elevated:
                        any_sent = send_guardian_email(user, g, session, "consecutive_alert") or any_sent
                any_sent = send_push_to_user(user, session, "consecutive_alert") or any_sent

        if profile.trend == "declining":
            if not _recent_notification_exists(user.id, "trend_declining", 48):
                for g in guardians:
                    if g.notify_trend:
                        any_sent = send_guardian_email(user, g, session, "trend_declining") or any_sent
                any_sent = send_push_to_user(user, session, "trend_declining") or any_sent

        session.notification_sent = bool(any_sent)
        db.session.commit()
        return bool(any_sent)
    except Exception as exc:
        print(f"[ERROR] check_and_notify failed: {exc}")
        return False


def send_weekly_summaries(app):
    with app.app_context():
        print("[INFO] Running weekly summaries")
        users = User.query.filter_by(is_active=True).all()
        for user in users:
            try:
                cutoff = datetime.utcnow() - timedelta(days=7)
                sessions = (
                    Session.query.filter(
                        Session.user_id == user.id,
                        Session.deleted.is_(False),
                        Session.created_at >= cutoff,
                    )
                    .order_by(Session.created_at.desc())
                    .all()
                )
                if not sessions:
                    continue

                avg_score = round(sum(s.health_score for s in sessions) / len(sessions), 2)
                body = f"Your week in review: {len(sessions)} sessions, avg score {avg_score}/100"

                if user.push_token:
                    try:
                        requests.post(
                            "https://exp.host/--/api/v2/push/send",
                            json={
                                "to": user.push_token,
                                "title": "Weekly Voice Health Summary",
                                "body": body,
                                "data": {"screen": "Profile"},
                            },
                            timeout=8,
                        )
                        _log_notification(user.id, None, None, "weekly_summary", "push", body, True)
                    except Exception as exc:
                        _log_notification(user.id, None, None, "weekly_summary", "push", body, False, str(exc))

                guardians = Guardian.query.filter_by(user_id=user.id, is_verified=True, notify_trend=True).all()
                for g in guardians:
                    try:
                        msg = Message(
                            subject=f"Weekly Summary: {user.name}",
                            recipients=[g.email],
                            body=(
                                f"Hello {g.name},\n\n"
                                f"{user.name}'s weekly summary:\n"
                                f"Sessions: {len(sessions)}\n"
                                f"Average health score: {avg_score}/100\n"
                            ),
                        )
                        mail.send(msg)
                        _log_notification(user.id, None, g.id, "weekly_summary", "email", body, True)
                    except Exception as exc:
                        _log_notification(user.id, None, g.id, "weekly_summary", "email", body, False, str(exc))
            except Exception as exc:
                print(f"[ERROR] Weekly summary failed for user {user.id}: {exc}")
