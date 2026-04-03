from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from extensions import db
from models.guardian import Guardian
from models.notification import Notification
from models.user import User
from utils.responses import error, success
from utils.validators import validate_email

guardian_bp = Blueprint("guardian", __name__)


@guardian_bp.route("/add", methods=["POST"])
@jwt_required()
def add_guardian():
    try:
        user_id = get_jwt_identity()
        payload = request.get_json(silent=True) or {}

        required = ["name", "email"]
        missing = [k for k in required if not payload.get(k)]
        if missing:
            return error("Missing required fields", 400, {"missing": missing})

        if not validate_email(payload.get("email")):
            return error("Invalid guardian email", 400)

        current_count = Guardian.query.filter_by(user_id=user_id).count()
        if current_count >= 3:
            return error("Maximum 3 guardians allowed", 400)

        g = Guardian(
            user_id=user_id,
            name=payload.get("name"),
            email=payload.get("email").strip().lower(),
            phone=payload.get("phone"),
            relationship=payload.get("relationship"),
            notify_elevated=bool(payload.get("notify_elevated", True)),
            notify_high=bool(payload.get("notify_high", True)),
            notify_trend=bool(payload.get("notify_trend", True)),
        )
        g.generate_verification_token()

        db.session.add(g)
        db.session.commit()

        try:
            g.send_verification_email()
            db.session.commit()
        except Exception as exc:
            print(f"[ERROR] verification email failed: {exc}")

        return success(
            {
                "guardian_id": g.id,
                "name": g.name,
                "email": g.email,
                "verification_sent": True,
            },
            "Guardian added",
            201,
        )
    except Exception as exc:
        print(f"[ERROR] add guardian failed: {exc}")
        db.session.rollback()
        return error("Failed to add guardian", 500, str(exc))


@guardian_bp.route("/list", methods=["GET"])
@jwt_required()
def list_guardians():
    try:
        user_id = get_jwt_identity()
        items = Guardian.query.filter_by(user_id=user_id).order_by(Guardian.created_at.desc()).all()
        return success({"guardians": [g.to_dict() for g in items]})
    except Exception as exc:
        print(f"[ERROR] list guardians failed: {exc}")
        return error("Failed to list guardians", 500, str(exc))


@guardian_bp.route("/<guardian_id>", methods=["PUT"])
@jwt_required()
def update_guardian(guardian_id):
    try:
        user_id = get_jwt_identity()
        g = Guardian.query.filter_by(id=guardian_id, user_id=user_id).first()
        if not g:
            return error("Guardian not found", 404)

        payload = request.get_json(silent=True) or {}
        for key in ["name", "phone", "relationship"]:
            if key in payload:
                setattr(g, key, payload.get(key))

        for key in ["notify_elevated", "notify_high", "notify_trend"]:
            if key in payload:
                setattr(g, key, bool(payload.get(key)))

        db.session.commit()
        return success({"guardian": g.to_dict()}, "Guardian updated")
    except Exception as exc:
        print(f"[ERROR] update guardian failed: {exc}")
        db.session.rollback()
        return error("Failed to update guardian", 500, str(exc))


@guardian_bp.route("/<guardian_id>", methods=["DELETE"])
@jwt_required()
def delete_guardian(guardian_id):
    try:
        user_id = get_jwt_identity()
        g = Guardian.query.filter_by(id=guardian_id, user_id=user_id).first()
        if not g:
            return error("Guardian not found", 404)

        db.session.delete(g)
        db.session.commit()
        return success(message="Guardian removed")
    except Exception as exc:
        print(f"[ERROR] delete guardian failed: {exc}")
        db.session.rollback()
        return error("Failed to remove guardian", 500, str(exc))


@guardian_bp.route("/verify/<token>", methods=["GET"])
def verify_guardian(token):
    try:
        g = Guardian.query.filter_by(verification_token=token).first()
        if not g:
            return "Invalid or expired verification token.", 404

        g.is_verified = True
        g.verification_token = None
        db.session.commit()

        user = User.query.get(g.user_id)
        user_name = user.name if user else "the user"
        return (
            f"You are now set up to receive health alerts for {user_name}. "
            "You will be notified if their voice health requires attention.",
            200,
        )
    except Exception as exc:
        print(f"[ERROR] verify guardian failed: {exc}")
        db.session.rollback()
        return "Verification failed.", 500


@guardian_bp.route("/notifications", methods=["GET"])
@jwt_required()
def notifications_history():
    try:
        user_id = get_jwt_identity()
        rows = (
            Notification.query.filter_by(user_id=user_id)
            .order_by(Notification.sent_at.desc())
            .limit(200)
            .all()
        )
        return success({"notifications": [r.to_dict() for r in rows]})
    except Exception as exc:
        print(f"[ERROR] guardian notifications failed: {exc}")
        return error("Failed to fetch notifications", 500, str(exc))
