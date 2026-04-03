import os
from datetime import datetime

from flask import Blueprint, current_app, request
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    get_jwt,
    get_jwt_identity,
    jwt_required,
)
from werkzeug.utils import secure_filename

from auth_state import TOKEN_BLOCKLIST
from extensions import db
from models.health_profile import HealthProfile
from models.user import User
from utils.responses import error, success
from utils.validators import parse_iso_date, validate_email, validate_password

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/register", methods=["POST"])
def register():
    try:
        payload = request.get_json(silent=True) or {}
        required = ["name", "email", "password"]
        missing = [k for k in required if not payload.get(k)]
        if missing:
            return error("Missing required fields", 400, {"missing": missing})

        if not validate_email(payload.get("email")):
            return error("Invalid email format", 400)
        if not validate_password(payload.get("password")):
            return error("Password must be at least 8 chars and include a number", 400)

        existing = User.query.filter_by(email=payload["email"].strip().lower()).first()
        if existing:
            return error("Email already registered", 409)

        user = User(
            name=payload["name"].strip(),
            email=payload["email"].strip().lower(),
            phone=payload.get("phone"),
            date_of_birth=parse_iso_date(payload.get("date_of_birth")),
            gender=payload.get("gender"),
        )
        user.set_password(payload["password"])

        db.session.add(user)
        db.session.flush()

        profile = HealthProfile(user_id=user.id)
        db.session.add(profile)
        db.session.commit()

        access_token = create_access_token(identity=user.id)
        refresh_token = create_refresh_token(identity=user.id)

        return success(
            {
                "user_id": user.id,
                "name": user.name,
                "email": user.email,
                "access_token": access_token,
                "refresh_token": refresh_token,
            },
            "User registered",
            201,
        )
    except Exception as exc:
        print(f"[ERROR] register failed: {exc}")
        db.session.rollback()
        return error("Registration failed", 500, str(exc))


@auth_bp.route("/login", methods=["POST"])
def login():
    try:
        payload = request.get_json(silent=True) or {}
        email = (payload.get("email") or "").strip().lower()
        password = payload.get("password") or ""

        user = User.query.filter_by(email=email, is_active=True).first()
        if not user or not user.check_password(password):
            return error("Invalid credentials", 401)

        user.last_login = datetime.utcnow()
        db.session.commit()

        access_token = create_access_token(identity=user.id)
        refresh_token = create_refresh_token(identity=user.id)

        return success(
            {
                "access_token": access_token,
                "refresh_token": refresh_token,
                "user": user.to_dict(),
            },
            "Login successful",
        )
    except Exception as exc:
        print(f"[ERROR] login failed: {exc}")
        db.session.rollback()
        return error("Login failed", 500, str(exc))


@auth_bp.route("/refresh", methods=["POST"])
@jwt_required(refresh=True)
def refresh():
    try:
        user_id = get_jwt_identity()
        token = create_access_token(identity=user_id)
        return success({"access_token": token}, "Token refreshed")
    except Exception as exc:
        print(f"[ERROR] refresh failed: {exc}")
        return error("Token refresh failed", 500, str(exc))


@auth_bp.route("/logout", methods=["POST"])
@jwt_required()
def logout():
    try:
        jti = get_jwt().get("jti")
        TOKEN_BLOCKLIST.add(jti)
        return success(message="Logged out")
    except Exception as exc:
        print(f"[ERROR] logout failed: {exc}")
        return error("Logout failed", 500, str(exc))


@auth_bp.route("/profile", methods=["GET"])
@jwt_required()
def get_profile():
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        if not user:
            return error("User not found", 404)

        profile = HealthProfile.query.filter_by(user_id=user_id).first()
        return success(
            {
                "user": user.to_dict(),
                "health_profile": profile.to_dict() if profile else None,
            }
        )
    except Exception as exc:
        print(f"[ERROR] get profile failed: {exc}")
        return error("Profile fetch failed", 500, str(exc))


@auth_bp.route("/profile", methods=["PUT"])
@jwt_required()
def update_profile():
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        if not user:
            return error("User not found", 404)

        payload = request.get_json(silent=True) or {}
        allowed = {"name", "phone", "date_of_birth", "gender", "push_token", "notifications_enabled"}
        for key in allowed:
            if key in payload:
                if key == "date_of_birth":
                    parsed = parse_iso_date(payload.get("date_of_birth"))
                    if payload.get("date_of_birth") and parsed is None:
                        return error("Invalid date_of_birth format, use YYYY-MM-DD", 400)
                    user.date_of_birth = parsed
                elif key == "notifications_enabled":
                    user.notifications_enabled = bool(payload.get(key))
                else:
                    setattr(user, key, payload.get(key))

        db.session.commit()
        return success({"user": user.to_dict()}, "Profile updated")
    except Exception as exc:
        print(f"[ERROR] update profile failed: {exc}")
        db.session.rollback()
        return error("Profile update failed", 500, str(exc))


@auth_bp.route("/profile/photo", methods=["POST"])
@jwt_required()
def upload_profile_photo():
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        if not user:
            return error("User not found", 404)

        if "file" not in request.files:
            return error("No file uploaded", 400)

        file = request.files["file"]
        if not file.filename:
            return error("Empty filename", 400)

        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in {".jpg", ".jpeg", ".png", ".webp"}:
            return error("Unsupported image format", 400)

        photo_dir = os.path.join(current_app.config["UPLOAD_FOLDER"], "profile_photos")
        os.makedirs(photo_dir, exist_ok=True)

        filename = secure_filename(f"{user.id}.jpg")
        path = os.path.join(photo_dir, filename)
        file.save(path)

        user.profile_photo = path.replace("\\", "/")
        db.session.commit()

        return success({"photo_url": user.profile_photo}, "Profile photo updated")
    except Exception as exc:
        print(f"[ERROR] profile photo upload failed: {exc}")
        db.session.rollback()
        return error("Profile photo upload failed", 500, str(exc))


@auth_bp.route("/change-password", methods=["PUT"])
@jwt_required()
def change_password():
    try:
        user_id = get_jwt_identity()
        user = User.query.get(user_id)
        if not user:
            return error("User not found", 404)

        payload = request.get_json(silent=True) or {}
        current_password = payload.get("current_password")
        new_password = payload.get("new_password")

        if not current_password or not new_password:
            return error("current_password and new_password are required", 400)
        if not user.check_password(current_password):
            return error("Current password is incorrect", 400)
        if not validate_password(new_password):
            return error("New password must be at least 8 chars and include a number", 400)

        user.set_password(new_password)
        db.session.commit()
        return success(message="Password updated")
    except Exception as exc:
        print(f"[ERROR] change password failed: {exc}")
        db.session.rollback()
        return error("Password update failed", 500, str(exc))
