# Parkinsons Backend

Flask API for the Parkinson's voice-health project.

## Render deployment

This repository is ready for Render with:

- SQLite stored on a persistent disk at `/var/data/parkinsons.db`
- trained model files bundled in `artifacts/`
- Gunicorn as the production server

## Required files in `artifacts/`

Copy the trained outputs from the training project into this folder before deployment. The backend expects:

- `pipeline_config.joblib`
- `model_*.joblib`
- `meta_learner.joblib` or `best_model.pkl`
- `best_dl_model.keras`
- `optimal_threshold.json`
- `shap_top_features.json`

## Deploy to Render

1. Push this repository to GitHub.
2. Create a new Render Web Service from the repository.
3. Use `render.yaml` as the blueprint, or set the settings manually.
4. Add these environment variables:
   - `SECRET_KEY`
   - `JWT_SECRET_KEY`
   - `DATABASE_URL=sqlite:////var/data/parkinsons.db`
   - `MODEL_ARTIFACTS_PATH=./artifacts`
   - `SCHEDULER_ENABLED=false`
   - `ELEVENLABS_API_KEY` if you use live voice chat
   - `ELEVENLABS_VOICE_AGENT_ID` if you use live voice chat
5. Attach a persistent disk and mount it at `/var/data`.
6. Deploy and verify `GET /api/ping`.