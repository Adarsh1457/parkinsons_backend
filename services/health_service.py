from collections import defaultdict
from datetime import date, datetime, timedelta
from statistics import mean

from extensions import db
from models.health_profile import HealthProfile
from models.session import Session


def calculate_health_score(risk_score):
    return round((1.0 - float(risk_score)) * 100, 1)


def get_last_n_sessions(user_id, n):
    return (
        Session.query.filter_by(user_id=user_id, deleted=False)
        .order_by(Session.created_at.desc())
        .limit(n)
        .all()
    )


def get_last_n_days_sessions(user_id, days):
    cutoff = datetime.utcnow() - timedelta(days=days)
    return (
        Session.query.filter(
            Session.user_id == user_id,
            Session.deleted.is_(False),
            Session.created_at >= cutoff,
        )
        .order_by(Session.created_at.desc())
        .all()
    )


def session_exists_on_date(user_id, check_date):
    return (
        Session.query.filter(
            Session.user_id == user_id,
            Session.deleted.is_(False),
            db.func.date(Session.created_at) == check_date,
        ).count()
        > 0
    )


def calculate_trend(user_id, min_sessions_for_trend=3):
    sessions = get_last_n_sessions(user_id, 7)
    if len(sessions) < min_sessions_for_trend:
        return "stable"

    recent_3 = mean([s.health_score for s in sessions[:3]])
    older = sessions[3:]
    if not older:
        return "stable"

    older_avg = mean([s.health_score for s in older])
    diff = recent_3 - older_avg
    if diff > 5:
        return "improving"
    if diff < -5:
        return "declining"
    return "stable"


def update_health_profile(user_id, new_session):
    profile = HealthProfile.query.filter_by(user_id=user_id).first()
    if not profile:
        profile = HealthProfile(user_id=user_id)
        db.session.add(profile)
        db.session.flush()

    profile.total_sessions += 1
    profile.total_minutes += (new_session.duration_sec or 0.0) / 60.0
    profile.last_session_at = new_session.created_at

    label = new_session.risk_label
    if label == "Low Risk":
        profile.low_risk_count += 1
    elif label == "Moderate Risk":
        profile.moderate_risk_count += 1
    elif label == "Elevated Risk":
        profile.elevated_risk_count += 1
    elif label == "High Risk":
        profile.high_risk_count += 1

    recent = get_last_n_days_sessions(user_id, 7)
    if recent:
        profile.overall_score = round(mean([s.health_score for s in recent]), 2)

    profile.trend = calculate_trend(user_id)

    yesterday = date.today() - timedelta(days=1)
    if session_exists_on_date(user_id, yesterday):
        profile.current_streak += 1
    else:
        profile.current_streak = 1

    if profile.current_streak > profile.longest_streak:
        profile.longest_streak = profile.current_streak

    db.session.commit()
    return profile


def recalculate_profile(user_id):
    profile = HealthProfile.query.filter_by(user_id=user_id).first()
    if not profile:
        return None

    sessions = (
        Session.query.filter_by(user_id=user_id, deleted=False)
        .order_by(Session.created_at.asc())
        .all()
    )

    profile.total_sessions = len(sessions)
    profile.total_minutes = round(sum((s.duration_sec or 0.0) for s in sessions) / 60.0, 2)
    profile.last_session_at = sessions[-1].created_at if sessions else None
    profile.low_risk_count = sum(1 for s in sessions if s.risk_label == "Low Risk")
    profile.moderate_risk_count = sum(1 for s in sessions if s.risk_label == "Moderate Risk")
    profile.elevated_risk_count = sum(1 for s in sessions if s.risk_label == "Elevated Risk")
    profile.high_risk_count = sum(1 for s in sessions if s.risk_label == "High Risk")

    recent = get_last_n_days_sessions(user_id, 7)
    profile.overall_score = round(mean([s.health_score for s in recent]), 2) if recent else 0.0
    profile.trend = calculate_trend(user_id)

    db.session.commit()
    return profile


def get_most_flagged_features(user_id, limit=3):
    sessions = Session.query.filter_by(user_id=user_id, deleted=False).all()
    feature_counts = {}
    for s in sessions:
        if s.top_features:
            for f in s.top_features:
                feature_counts[f] = feature_counts.get(f, 0) + 1

    sorted_features = sorted(feature_counts.items(), key=lambda x: x[1], reverse=True)
    feature_descriptions = {
        "hnr": "Voice clarity (harmonics to noise ratio)",
        "jitter_percent": "Pitch stability",
        "shimmer": "Volume consistency",
        "f0_mean": "Average voice pitch",
        "f0_max": "Highest pitch reached",
        "nhr": "Noise level in voice",
        "shimmer_db": "Amplitude variation",
        "jitter_abs": "Absolute pitch variation",
    }
    return [
        {
            "feature": f,
            "count": c,
            "description": feature_descriptions.get(f, f),
        }
        for f, c in sorted_features[:limit]
    ]


def get_trend_data(user_id, days=30):
    cutoff = datetime.utcnow() - timedelta(days=days)
    sessions = (
        Session.query.filter(
            Session.user_id == user_id,
            Session.deleted.is_(False),
            Session.created_at >= cutoff,
        )
        .order_by(Session.created_at.asc())
        .all()
    )

    grouped = defaultdict(list)
    for s in sessions:
        grouped[s.created_at.date().isoformat()].append(s)

    daily_data = []
    for d in sorted(grouped.keys()):
        day_sessions = grouped[d]
        daily_data.append(
            {
                "date": d,
                "avg_health_score": round(mean([x.health_score for x in day_sessions]), 2),
                "session_count": len(day_sessions),
                "risk_labels": [x.risk_label for x in day_sessions],
                "minutes_played": round(sum((x.duration_sec or 0.0) for x in day_sessions) / 60.0, 2),
            }
        )

    weekly_averages = []
    week_bucket = defaultdict(list)
    for item in daily_data:
        dt = datetime.strptime(item["date"], "%Y-%m-%d")
        year_week = f"{dt.isocalendar().year}-W{dt.isocalendar().week:02d}"
        week_bucket[year_week].append(item["avg_health_score"])

    for wk in sorted(week_bucket.keys()):
        weekly_averages.append({"week": wk, "avg_health_score": round(mean(week_bucket[wk]), 2)})

    avg_score = round(mean([s.health_score for s in sessions]), 2) if sessions else 0.0
    best_day = max(daily_data, key=lambda x: x["avg_health_score"], default=None)
    worst_day = min(daily_data, key=lambda x: x["avg_health_score"], default=None)

    first_half = [d["avg_health_score"] for d in daily_data[: max(1, len(daily_data) // 2)]]
    second_half = [d["avg_health_score"] for d in daily_data[max(1, len(daily_data) // 2) :]]
    improvement_pct = 0.0
    if first_half and second_half:
        base = mean(first_half)
        if base > 0:
            improvement_pct = round(((mean(second_half) - base) / base) * 100.0, 2)

    period_summary = {
        "start_date": cutoff.date().isoformat(),
        "end_date": datetime.utcnow().date().isoformat(),
        "avg_score": avg_score,
        "best_day": best_day,
        "worst_day": worst_day,
        "total_sessions": len(sessions),
        "improvement_pct": improvement_pct,
    }

    return daily_data, weekly_averages, period_summary


def get_games_breakdown(user_id):
    sessions = Session.query.filter_by(user_id=user_id, deleted=False).all()
    grouped = defaultdict(list)
    for s in sessions:
        grouped[s.game_type].append(s)

    game_display = {
        "fappy_bird": "Fappy Bird",
        "ai_chatter": "AI Chatter",
        "call_recorder": "Call Recorder",
        "voice_task_aah": "Voice Task Aah",
        "voice_task_pitch": "Voice Task Pitch",
        "voice_task_volume": "Voice Task Volume",
        "voice_task_syllables": "Voice Task Syllables",
        "voice_task_hum": "Voice Task Hum",
        "manual_input": "Manual Input",
        "direct_upload": "Direct Upload",
    }

    out = []
    for game_type, arr in grouped.items():
        arr_sorted = sorted(arr, key=lambda x: x.created_at)
        trend = "stable"
        if len(arr_sorted) >= 4:
            recent = mean([x.health_score for x in arr_sorted[-2:]])
            old = mean([x.health_score for x in arr_sorted[:2]])
            if recent - old > 5:
                trend = "improving"
            elif recent - old < -5:
                trend = "declining"

        out.append(
            {
                "game_type": game_type,
                "display_name": game_display.get(game_type, game_type),
                "sessions": len(arr),
                "avg_score": round(mean([x.health_score for x in arr]), 2),
                "avg_duration": round(mean([x.duration_sec or 0.0 for x in arr]), 2),
                "trend": trend,
            }
        )

    return sorted(out, key=lambda x: x["sessions"], reverse=True)
