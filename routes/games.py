import os
import uuid
from datetime import datetime

from flask import Blueprint, current_app, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from werkzeug.utils import secure_filename

from extensions import db
from models.session import Session
from services import health_service, notification_service, predictor_service
from services.feature_service import extract_features
from utils.responses import error, success
from utils.validators import validate_audio_file

games_bp = Blueprint("games", __name__)

PENDING_GAME_SESSIONS = {}


def _save_temp_audio(file_obj):
    ext = os.path.splitext(file_obj.filename)[1].lower() or ".wav"
    name = f"temp_{uuid.uuid4().hex}{ext}"
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], secure_filename(name))
    file_obj.save(path)
    return path


def _complete_game(user_id, game_type, file_obj, duration_sec, game_meta):
    temp_path = None
    try:
        ok, reason = validate_audio_file(
            file_obj,
            current_app.config["ALLOWED_AUDIO_EXTENSIONS"],
            current_app.config["MAX_AUDIO_SIZE_MB"],
        )
        if not ok:
            return None, error("Invalid audio file", 400, reason)

        temp_path = _save_temp_audio(file_obj)
        features, extracted_duration = extract_features(temp_path)
        if not duration_sec:
            duration_sec = extracted_duration

        prediction = predictor_service.predict(features)
        risk_score = float(prediction.get("risk_score", 0.0))
        risk_label = prediction.get("risk_label", "Low Risk")
        health_score = health_service.calculate_health_score(risk_score)

        session = Session(
            user_id=user_id,
            game_type=game_type,
            duration_sec=float(duration_sec or 0.0),
            risk_score=risk_score,
            risk_label=risk_label,
            health_score=health_score,
            features=features,
            top_features=prediction.get("top_features", []),
            audio_path=None,
            game_meta=game_meta,
        )
        db.session.add(session)
        db.session.commit()

        profile = health_service.update_health_profile(user_id, session)
        notification_sent = notification_service.check_and_notify(session)

        result = {
            "session_id": session.id,
            "risk_score": risk_score,
            "risk_label": risk_label,
            "health_score": health_score,
            "top_features": session.top_features,
            "precautions": prediction.get("precautions", []),
            "disclaimer": prediction.get("disclaimer", ""),
            "game_meta": game_meta,
            "health_profile_updated": {
                "overall_score": profile.overall_score if profile else 0,
                "trend": profile.trend if profile else "stable",
                "total_sessions": profile.total_sessions if profile else 0,
                "current_streak": profile.current_streak if profile else 0,
            },
            "notification_sent": bool(notification_sent),
        }
        return result, None
    except Exception as exc:
        print(f"[ERROR] complete game failed: {exc}")
        db.session.rollback()
        return None, error("Game completion failed", 500, str(exc))
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError as exc:
                print(f"[WARN] failed to delete temp audio: {exc}")


@games_bp.route("/fappy-bird/start", methods=["POST"])
@jwt_required()
def fappy_bird_start():
    try:
        user_id = get_jwt_identity()
        session_token = uuid.uuid4().hex
        PENDING_GAME_SESSIONS[session_token] = {
            "user_id": user_id,
            "started_at": datetime.utcnow().isoformat(),
            "game_type": "fappy_bird",
        }
        return success({"session_token": session_token, "started_at": PENDING_GAME_SESSIONS[session_token]["started_at"]})
    except Exception as exc:
        print(f"[ERROR] fappy-bird start failed: {exc}")
        return error("Failed to start game", 500, str(exc))


@games_bp.route("/fappy-bird/complete", methods=["POST"])
@jwt_required()
def fappy_bird_complete():
    try:
        user_id = get_jwt_identity()
        token = request.form.get("session_token")
        score = request.form.get("score", type=int)
        duration_sec = request.form.get("duration_sec", type=float)
        file_obj = request.files.get("file")

        pending = PENDING_GAME_SESSIONS.get(token)
        if not pending or pending.get("user_id") != user_id:
            return error("Invalid session token", 400)

        result, err_resp = _complete_game(
            user_id,
            "fappy_bird",
            file_obj,
            duration_sec,
            {"score": score, "session_token": token},
        )
        PENDING_GAME_SESSIONS.pop(token, None)
        if err_resp:
            return err_resp

        return success(result, "Fappy Bird session processed", 201)
    except Exception as exc:
        print(f"[ERROR] fappy-bird complete failed: {exc}")
        return error("Failed to complete fappy-bird session", 500, str(exc))


@games_bp.route("/ai-chatter/complete", methods=["POST"])
@jwt_required()
def ai_chatter_complete():
    try:
        user_id = get_jwt_identity()
        file_obj = request.files.get("file")
        duration_sec = request.form.get("duration_sec", type=float)
        prompts_shown = request.form.get("prompts_shown", type=int)
        words_spoken = request.form.get("words_spoken", type=int)

        result, err_resp = _complete_game(
            user_id,
            "ai_chatter",
            file_obj,
            duration_sec,
            {"prompts_shown": prompts_shown, "words_spoken": words_spoken},
        )
        if err_resp:
            return err_resp

        return success(result, "AI chatter session processed", 201)
    except Exception as exc:
        print(f"[ERROR] ai-chatter complete failed: {exc}")
        return error("Failed to complete ai-chatter session", 500, str(exc))


@games_bp.route("/voice-task/complete", methods=["POST"])
@jwt_required()
def voice_task_complete():
    try:
        user_id = get_jwt_identity()
        file_obj = request.files.get("file")
        duration_sec = request.form.get("duration_sec", type=float)
        task_type = request.form.get("task_type", "aah")
        task_score = request.form.get("task_score", type=float)

        game_type = f"voice_task_{task_type}"
        result, err_resp = _complete_game(
            user_id,
            game_type,
            file_obj,
            duration_sec,
            {"task_type": task_type, "task_score": task_score},
        )
        if err_resp:
            return err_resp

        return success(result, "Voice task session processed", 201)
    except Exception as exc:
        print(f"[ERROR] voice-task complete failed: {exc}")
        return error("Failed to complete voice-task session", 500, str(exc))


@games_bp.route("/call-recorder/complete", methods=["POST"])
@jwt_required()
def call_recorder_complete():
    try:
        user_id = get_jwt_identity()
        file_obj = request.files.get("file")
        duration_sec = request.form.get("duration_sec", type=float)
        persona = request.form.get("persona")

        result, err_resp = _complete_game(
            user_id,
            "call_recorder",
            file_obj,
            duration_sec,
            {"persona": persona},
        )
        if err_resp:
            return err_resp

        return success(result, "Call recorder session processed", 201)
    except Exception as exc:
        print(f"[ERROR] call-recorder complete failed: {exc}")
        return error("Failed to complete call-recorder session", 500, str(exc))


@games_bp.route("/daily-tasks", methods=["GET"])
@jwt_required()
def daily_tasks():
    try:
        user_id = get_jwt_identity()
        seed = datetime.utcnow().weekday()
        tasks_pool = ["aah", "pitch", "volume", "syllables", "hum"]
        selected = [tasks_pool[(seed + i) % len(tasks_pool)] for i in range(3)]

        today = datetime.utcnow().date()
        completed = (
            Session.query.filter(
                Session.user_id == user_id,
                Session.deleted.is_(False),
                Session.created_at >= datetime(today.year, today.month, today.day),
            )
            .all()
        )
        completed_types = {s.game_type.replace("voice_task_", "") for s in completed if s.game_type.startswith("voice_task_")}

        return success(
            {
                "tasks": [{"task": t, "completed": t in completed_types} for t in selected]
            }
        )
    except Exception as exc:
        print(f"[ERROR] daily tasks failed: {exc}")
        return error("Failed to fetch daily tasks", 500, str(exc))


@games_bp.route("/leaderboard", methods=["GET"])
@jwt_required()
def leaderboard():
    try:
        user_id = get_jwt_identity()
        sessions = Session.query.filter_by(user_id=user_id, deleted=False).all()

        by_game = {}
        for s in sessions:
            g = by_game.setdefault(
                s.game_type,
                {
                    "game_type": s.game_type,
                    "sessions": 0,
                    "personal_best": 0.0,
                    "avg_health_score": 0.0,
                    "weekly_improvement": 0.0,
                },
            )
            g["sessions"] += 1
            g["personal_best"] = max(g["personal_best"], s.health_score)

        for g in by_game.values():
            arr = [s.health_score for s in sessions if s.game_type == g["game_type"]]
            g["avg_health_score"] = round(sum(arr) / len(arr), 2) if arr else 0.0
            if len(arr) >= 4:
                old = sum(arr[:2]) / 2
                new = sum(arr[-2:]) / 2
                g["weekly_improvement"] = round(new - old, 2)

        return success({"games": list(by_game.values())})
    except Exception as exc:
        print(f"[ERROR] leaderboard failed: {exc}")
        return error("Failed to fetch leaderboard", 500, str(exc))
