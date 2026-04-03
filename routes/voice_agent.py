import requests
from flask import Blueprint, current_app
from flask_jwt_extended import jwt_required

from utils.responses import error, success

voice_agent_bp = Blueprint("voice_agent", __name__)


@voice_agent_bp.route("/signed-url", methods=["GET"])
@jwt_required()
def get_signed_url():
    api_key = current_app.config.get("ELEVENLABS_API_KEY")
    agent_id = current_app.config.get("ELEVENLABS_VOICE_AGENT_ID")

    if not api_key:
        return error("ELEVENLABS_API_KEY is not configured", 500)
    if not agent_id:
        return error("ELEVENLABS_VOICE_AGENT_ID is not configured", 500)

    try:
        response = requests.get(
            "https://api.elevenlabs.io/v1/convai/conversation/get-signed-url",
            headers={"xi-api-key": api_key},
            params={"agent_id": agent_id},
            timeout=30,
        )
        if not response.ok:
            return error(
                "Failed to create ElevenLabs signed URL",
                response.status_code,
                response.text,
            )

        payload = response.json()
        signed_url = payload.get("signed_url")
        if not signed_url:
            return error("ElevenLabs did not return a signed URL", 500, payload)

        return success(
            {
                "signed_url": signed_url,
                "agent_id": agent_id,
            },
            "Signed URL generated",
        )
    except Exception as exc:
        print(f"[ERROR] voice agent signed url failed: {exc}")
        return error("Failed to generate signed URL", 500, str(exc))
