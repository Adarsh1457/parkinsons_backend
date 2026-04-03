import os
import re
from datetime import datetime

REQUIRED_FEATURES = [
    "jitter_percent",
    "jitter_abs",
    "jitter_rap",
    "jitter_ppq",
    "shimmer",
    "shimmer_db",
    "shimmer_apq3",
    "shimmer_apq5",
    "nhr",
    "hnr",
    "f0_mean",
    "f0_max",
    "f0_min",
]


def validate_email(email):
    if not email or not isinstance(email, str):
        return False
    return re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$", email) is not None


def validate_password(pw):
    if not pw or len(pw) < 8:
        return False
    return bool(re.search(r"\d", pw))


def validate_audio_file(file_storage, allowed_extensions, max_audio_size_mb):
    if file_storage is None or not file_storage.filename:
        return False, "Audio file is required."

    ext = os.path.splitext(file_storage.filename)[1].lower().lstrip(".")
    if ext not in allowed_extensions:
        return False, f"Unsupported file extension: {ext}."

    file_storage.stream.seek(0, os.SEEK_END)
    size_bytes = file_storage.stream.tell()
    file_storage.stream.seek(0)

    if size_bytes > max_audio_size_mb * 1024 * 1024:
        return False, f"Audio file exceeds {max_audio_size_mb} MB limit."

    return True, None


def validate_features(data):
    if not isinstance(data, dict):
        return False, "Input must be a JSON object."

    missing = [f for f in REQUIRED_FEATURES if f not in data]
    if missing:
        return False, f"Missing required features: {', '.join(missing)}"

    bad = []
    for key in REQUIRED_FEATURES:
        try:
            float(data.get(key))
        except (TypeError, ValueError):
            bad.append(key)

    if bad:
        return False, f"Features must be numeric: {', '.join(bad)}"

    return True, None


def parse_iso_date(date_str):
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str, "%Y-%m-%d").date()
    except ValueError:
        return None
