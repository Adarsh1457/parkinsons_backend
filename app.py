import os

from apscheduler.schedulers.background import BackgroundScheduler
from flask import Flask
from flask_cors import CORS
from auth_state import TOKEN_BLOCKLIST
from config import config
from extensions import db, jwt, mail, migrate
from utils.responses import error
_scheduler = None


def create_app(config_name="development"):
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(config[config_name])

    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    mail.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": "*"}})

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(os.path.join(app.config["UPLOAD_FOLDER"], "profile_photos"), exist_ok=True)
    os.makedirs(app.instance_path, exist_ok=True)

    from models import health_profile, guardian, notification, session, user  # noqa: F401
    from routes.auth import auth_bp
    from routes.games import games_bp
    from routes.guardian import guardian_bp
    from routes.health import health_bp
    from routes.sessions import sessions_bp
    from routes.voice_agent import voice_agent_bp
    from services.notification_service import send_weekly_summaries

    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(sessions_bp, url_prefix="/api/sessions")
    app.register_blueprint(health_bp, url_prefix="/api/health")
    app.register_blueprint(guardian_bp, url_prefix="/api/guardians")
    app.register_blueprint(games_bp, url_prefix="/api/games")
    app.register_blueprint(voice_agent_bp, url_prefix="/api/voice-agent")

    @app.route("/api/ping", methods=["GET"])
    def ping():
        return {"status": "ok", "version": "1.0.0"}

    @jwt.token_in_blocklist_loader
    def token_in_blocklist(_jwt_header, jwt_payload):
        return jwt_payload.get("jti") in TOKEN_BLOCKLIST

    @jwt.revoked_token_loader
    def revoked_callback(_jwt_header, _jwt_payload):
        return error("Token has been revoked", 403)

    @jwt.unauthorized_loader
    def unauthorized_callback(msg):
        return error("Authorization required", 401, msg)

    @jwt.invalid_token_loader
    def invalid_callback(msg):
        return error("Invalid token", 401, msg)

    @jwt.expired_token_loader
    def expired_callback(_jwt_header, _jwt_payload):
        return error("Token expired", 401)

    global _scheduler
    if app.config.get("SCHEDULER_ENABLED", True) and _scheduler is None:
        _scheduler = BackgroundScheduler()
        _scheduler.add_job(lambda: send_weekly_summaries(app), "cron", day_of_week="sun", hour=9)
        _scheduler.start()

    with app.app_context():
        db.create_all()

    return app


if __name__ == "__main__":
    app = create_app("development")
    # Disable the reloader in direct-run mode to avoid request drops during file uploads.
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=app.config.get("DEBUG", False), use_reloader=False)
