from statistics import mean

from flask import Blueprint, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from models.health_profile import HealthProfile
from models.session import Session
from services import health_service
from utils.responses import error, success

health_bp = Blueprint("health", __name__)


@health_bp.route("/profile", methods=["GET"])
@jwt_required()
def profile():
    try:
        user_id = get_jwt_identity()
        profile_obj = HealthProfile.query.filter_by(user_id=user_id).first()
        if not profile_obj:
            return error("Health profile not found", 404)

        total = max(1, profile_obj.total_sessions)
        dist = {
            "low_risk_pct": round((profile_obj.low_risk_count / total) * 100.0, 1),
            "moderate_risk_pct": round((profile_obj.moderate_risk_count / total) * 100.0, 1),
            "elevated_risk_pct": round((profile_obj.elevated_risk_count / total) * 100.0, 1),
            "high_risk_pct": round((profile_obj.high_risk_count / total) * 100.0, 1),
        }

        recent = (
            Session.query.filter_by(user_id=user_id, deleted=False)
            .order_by(Session.created_at.desc())
            .all()
        )
        last_session = recent[0].to_summary() if recent else None
        best_session = max(recent, key=lambda x: x.health_score).to_summary() if recent else None
        worst_session = min(recent, key=lambda x: x.health_score).to_summary() if recent else None

        trend_direction = "0 from last week"
        if len(recent) >= 2:
            first = mean([s.health_score for s in recent[: min(3, len(recent))]])
            rest = mean([s.health_score for s in recent[min(3, len(recent)) :]]) if len(recent) > 3 else first
            trend_direction = f"{round(first - rest, 1)} from last week"

        data = {
            "overall_score": profile_obj.overall_score,
            "trend": profile_obj.trend,
            "trend_direction": trend_direction,
            "current_streak": profile_obj.current_streak,
            "longest_streak": profile_obj.longest_streak,
            "total_sessions": profile_obj.total_sessions,
            "total_minutes": round(profile_obj.total_minutes, 2),
            "risk_distribution": dist,
            "most_flagged_features": health_service.get_most_flagged_features(user_id, limit=3),
            "last_session": last_session,
            "best_session": best_session,
            "worst_session": worst_session,
        }
        return success(data)
    except Exception as exc:
        print(f"[ERROR] health profile failed: {exc}")
        return error("Failed to fetch health profile", 500, str(exc))


@health_bp.route("/trend", methods=["GET"])
@jwt_required()
def trend():
    try:
        user_id = get_jwt_identity()
        days = request.args.get("days", default=30, type=int)
        if days not in {7, 30, 90}:
            days = 30

        daily_data, weekly_averages, period_summary = health_service.get_trend_data(user_id, days=days)
        return success(
            {
                "daily_data": daily_data,
                "weekly_averages": weekly_averages,
                "period_summary": period_summary,
            }
        )
    except Exception as exc:
        print(f"[ERROR] trend failed: {exc}")
        return error("Failed to fetch trend", 500, str(exc))


@health_bp.route("/games-breakdown", methods=["GET"])
@jwt_required()
def games_breakdown():
    try:
        user_id = get_jwt_identity()
        return success({"by_game": health_service.get_games_breakdown(user_id)})
    except Exception as exc:
        print(f"[ERROR] games breakdown failed: {exc}")
        return error("Failed to fetch games breakdown", 500, str(exc))


@health_bp.route("/weekly-report", methods=["GET"])
@jwt_required()
def weekly_report():
    try:
        user_id = get_jwt_identity()
        daily_data, _, period_summary = health_service.get_trend_data(user_id, days=7)

        report = {
            "title": "Weekly Voice Health Summary",
            "summary": (
                f"You completed {period_summary['total_sessions']} sessions this week "
                f"with average score {period_summary['avg_score']}/100."
            ),
            "daily_data": daily_data,
            "period_summary": period_summary,
        }
        return success(report)
    except Exception as exc:
        print(f"[ERROR] weekly report failed: {exc}")
        return error("Failed to fetch weekly report", 500, str(exc))
