import os
import sys
from pathlib import Path


_BACKEND_DIR = Path(__file__).resolve().parent.parent
_LOCAL_ARTIFACTS_DIR = _BACKEND_DIR / "artifacts"
_SIBLING_ARTIFACTS_DIR = (_BACKEND_DIR.parent / "parkinson_voice_awareness" / "artifacts").resolve()


def _resolve_artifacts_path() -> str:
    configured_path = os.environ.get("MODEL_ARTIFACTS_PATH")
    candidates = []

    if configured_path:
        candidates.append(Path(configured_path).expanduser())

    candidates.extend([_LOCAL_ARTIFACTS_DIR, _SIBLING_ARTIFACTS_DIR])

    for candidate in candidates:
        if candidate.exists():
            return str(candidate)

    return str(Path(configured_path).expanduser() if configured_path else _LOCAL_ARTIFACTS_DIR)


ARTIFACTS_PATH = _resolve_artifacts_path()

PROJECT_SRC_PATH = os.path.abspath(os.path.join(os.path.dirname(ARTIFACTS_PATH), ""))
if PROJECT_SRC_PATH not in sys.path:
    sys.path.insert(0, PROJECT_SRC_PATH)

from predictor import ParkinsonPredictor  # noqa: E402

_predictor = None


def get_predictor():
    global _predictor
    if _predictor is None:
        _predictor = ParkinsonPredictor(ARTIFACTS_PATH)
    return _predictor


def map_risk_label(score):
    if score >= 0.85:
        return "High Risk"
    if score >= 0.65:
        return "Elevated Risk"
    if score >= 0.40:
        return "Moderate Risk"
    return "Low Risk"


def predict(features):
    result = get_predictor().predict_parkinson(features)
    score = float(result.get("risk_score", 0.0))
    result["risk_label"] = map_risk_label(score)
    return result
