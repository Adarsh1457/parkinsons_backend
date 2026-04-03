import os
import uuid
from datetime import datetime

from flask import Blueprint, current_app, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from werkzeug.utils import secure_filename

from extensions import db
from models.health_profile import HealthProfile
from models.session import Session, VALID_GAME_TYPES
from services import health_service, notification_service, predictor_service
from services.feature_service import extract_features
from utils.responses import error, success
from utils.validators import validate_audio_file, validate_features

sessions_bp = Blueprint("sessions", __name__)


def _save_temp_audio(file_obj):
    ext = os.path.splitext(file_obj.filename)[1].lower() or ".wav"
    name = f"temp_{uuid.uuid4().hex}{ext}"
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], secure_filename(name))
    file_obj.save(path)
    return path


@sessions_bp.route("/upload", methods=["POST"])
@jwt_required()
def upload_session():
    temp_path = None
    try:
        user_id = get_jwt_identity()

        file_obj = request.files.get("file")
        ok, reason = validate_audio_file(
            file_obj,
            current_app.config["ALLOWED_AUDIO_EXTENSIONS"],
            current_app.config["MAX_AUDIO_SIZE_MB"],
        )
        if not ok:
            return error("Invalid audio file", 400, reason)

        game_type = request.form.get("game_type", "direct_upload")
        if game_type not in VALID_GAME_TYPES:
            return error("Invalid game_type", 400, {"allowed": sorted(list(VALID_GAME_TYPES))})

        duration_sec = request.form.get("duration_sec", type=float)

        temp_path = _save_temp_audio(file_obj)
        features, extracted_duration = extract_features(temp_path)

        if duration_sec is None:
            duration_sec = extracted_duration

        prediction = predictor_service.predict(features)
        risk_score = float(prediction.get("risk_score", 0.0))
        risk_label = prediction.get("risk_label", "Low Risk")
        health_score = health_service.calculate_health_score(risk_score)

        session = Session(
            user_id=user_id,
            game_type=game_type,
            duration_sec=duration_sec,
            risk_score=risk_score,
            risk_label=risk_label,
            health_score=health_score,
            features=features,
            top_features=prediction.get("top_features", []),
            audio_path=None,
        )
        db.session.add(session)
        db.session.commit()

        profile = health_service.update_health_profile(user_id, session)
        notif_sent = notification_service.check_and_notify(session)

        return success(
            {
                "session_id": session.id,
                "risk_score": risk_score,
                "risk_label": risk_label,
                "health_score": health_score,
                "top_features": session.top_features,
                "precautions": prediction.get("precautions", []),
                "extracted_features": features,
                "health_profile_updated": {
                    "overall_score": profile.overall_score if profile else 0,
                    "trend": profile.trend if profile else "stable",
                    "total_sessions": profile.total_sessions if profile else 0,
                    "current_streak": profile.current_streak if profile else 0,
                },
                "notification_sent": bool(notif_sent),
                "disclaimer": prediction.get("disclaimer", ""),
            },
            "Session processed",
            201,
        )
    except Exception as exc:
        print(f"[ERROR] upload session failed: {exc}")
        db.session.rollback()
        return error("Session upload failed", 500, str(exc))
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError as exc:
                print(f"[WARN] failed to delete temp audio: {exc}")


@sessions_bp.route("/manual", methods=["POST"])
@jwt_required()
def manual_session():
    try:
        user_id = get_jwt_identity()
        payload = request.get_json(silent=True) or {}

        ok, reason = validate_features(payload)
        if not ok:
            return error("Invalid features", 400, reason)

        features = {k: float(payload[k]) for k in payload.keys()}
        prediction = predictor_service.predict(features)

        risk_score = float(prediction.get("risk_score", 0.0))
        risk_label = prediction.get("risk_label", "Low Risk")
        health_score = health_service.calculate_health_score(risk_score)

        session = Session(
            user_id=user_id,
            game_type="manual_input",
            duration_sec=float(payload.get("duration_sec", 0.0)),
            risk_score=risk_score,
            risk_label=risk_label,
            health_score=health_score,
            features=features,
            top_features=prediction.get("top_features", []),
            audio_path=None,
        )
        db.session.add(session)
        db.session.commit()

        profile = health_service.update_health_profile(user_id, session)
        notif_sent = notification_service.check_and_notify(session)

        return success(
            {
                "session_id": session.id,
                "risk_score": risk_score,
                "risk_label": risk_label,
                "health_score": health_score,
                "top_features": session.top_features,
                "precautions": prediction.get("precautions", []),
                "extracted_features": features,
                "health_profile_updated": {
                    "overall_score": profile.overall_score if profile else 0,
                    "trend": profile.trend if profile else "stable",
                    "total_sessions": profile.total_sessions if profile else 0,
                    "current_streak": profile.current_streak if profile else 0,
                },
                "notification_sent": bool(notif_sent),
                "disclaimer": prediction.get("disclaimer", ""),
            },
            "Manual session processed",
            201,
        )
    except Exception as exc:
        print(f"[ERROR] manual session failed: {exc}")
        db.session.rollback()
        return error("Manual session failed", 500, str(exc))


@sessions_bp.route("/history", methods=["GET"])
@jwt_required()
def session_history():
    try:
        user_id = get_jwt_identity()

        page = max(1, request.args.get("page", default=1, type=int))
        per_page = min(50, max(1, request.args.get("per_page", default=20, type=int)))
        game_type = request.args.get("game_type")
        from_date = request.args.get("from_date")
        to_date = request.args.get("to_date")

        query = Session.query.filter_by(user_id=user_id, deleted=False)
        filters_applied = {}

        if game_type:
            query = query.filter(Session.game_type == game_type)
            filters_applied["game_type"] = game_type

        if from_date:
            dt = datetime.strptime(from_date, "%Y-%m-%d")
            query = query.filter(Session.created_at >= dt)
            filters_applied["from_date"] = from_date

        if to_date:
            dt = datetime.strptime(to_date, "%Y-%m-%d")
            query = query.filter(Session.created_at <= dt)
            filters_applied["to_date"] = to_date

        total = query.count()
        pages = (total + per_page - 1) // per_page
        items = (
            query.order_by(Session.created_at.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
            .all()
        )

        return success(
            {
                "sessions": [s.to_summary() for s in items],
                "pagination": {
                    "page": page,
                    "per_page": per_page,
                    "total": total,
                    "pages": pages,
                },
                "filters_applied": filters_applied,
            }
        )
    except Exception as exc:
        print(f"[ERROR] session history failed: {exc}")
        return error("Failed to fetch session history", 500, str(exc))


@sessions_bp.route("/<session_id>", methods=["GET"])
@jwt_required()
def get_session(session_id):
    try:
        user_id = get_jwt_identity()
        s = Session.query.filter_by(id=session_id, user_id=user_id, deleted=False).first()
        if not s:
            return error("Session not found", 404)
        return success(s.to_dict())
    except Exception as exc:
        print(f"[ERROR] get session failed: {exc}")
        return error("Failed to fetch session", 500, str(exc))


@sessions_bp.route("/<session_id>", methods=["DELETE"])
@jwt_required()
def delete_session(session_id):
    try:
        user_id = get_jwt_identity()
        s = Session.query.filter_by(id=session_id, user_id=user_id, deleted=False).first()
        if not s:
            return error("Session not found", 404)

        s.deleted = True
        db.session.commit()

        profile = health_service.recalculate_profile(user_id)
        return success(
            {
                "deleted_session_id": s.id,
                "health_profile": profile.to_dict() if profile else None,
            },
            "Session deleted",
        )
    except Exception as exc:
        print(f"[ERROR] delete session failed: {exc}")
        db.session.rollback()
        return error("Failed to delete session", 500, str(exc))
