# Backend Deployment Guide

This backend is ready to be deployed as a public API.

For Render, the recommended setup is:

- one web service for the Flask API
- one persistent disk mounted at `/var/data`
- SQLite stored at `/var/data/parkinsons.db`
- model artifacts bundled inside the backend repo at `parkinsons_backend/artifacts`

## Production files

- `wsgi.py` exposes the Flask app for Gunicorn.
- `Procfile` starts the app for platform-as-a-service providers.
- `Dockerfile` builds a container with `ffmpeg` installed for audio conversion.

## Recommended deployment model

Use a container or a PaaS that supports:

- Python 3.11+
- Environment variables
- Persistent storage for SQLite if you keep SQLite in production
- Outbound HTTPS access for ElevenLabs signed URLs

If you deploy on Render, create a persistent disk and point `DATABASE_URL` to:

```env
sqlite:////var/data/parkinsons.db
```

Keep the trained model files available at the path given by `MODEL_ARTIFACTS_PATH`.
By default the backend will look for `parkinsons_backend/artifacts` first, then fall back to the sibling training project.

## Required environment variables

```env
SECRET_KEY=...
JWT_SECRET_KEY=...
DATABASE_URL=sqlite:////var/data/parkinsons.db
MODEL_ARTIFACTS_PATH=./artifacts
ELEVENLABS_API_KEY=...
ELEVENLABS_VOICE_AGENT_ID=agent_2501kna0hy7cf448jtsn68rk56zd
MAIL_USERNAME=...
MAIL_PASSWORD=...
MAIL_DEFAULT_SENDER=...
SCHEDULER_ENABLED=false
PORT=8000
```

## Important note about the model artifacts

This backend loads the trained predictor from `MODEL_ARTIFACTS_PATH`.
For deployment, make sure the artifacts are:

- included in the container image, or
- mounted as a volume, or
- stored in a reachable path on the host

If the artifacts are missing, prediction endpoints will fail.

## Container deployment

Build and run locally:

```bash
docker build -t parkinsons-backend .
docker run -p 8000:8000 --env-file .env parkinsons-backend
```

## Render blueprint

Use the included [render.yaml](render.yaml) file to deploy the API on Render with a persistent disk.
Before deploying, copy the trained artifacts into [artifacts](artifacts) so the predictor can load them during startup.

## API readiness checklist

- `GET /api/ping` returns 200
- JWT auth works
- Session upload works
- ElevenLabs signed URL route works
- Audio conversion works with `ffmpeg`
