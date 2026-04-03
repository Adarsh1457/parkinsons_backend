# Parkinson's Backend Setup

## Install

```bash
pip install -r requirements.txt
```

If you are on Python 3.12+ and hit TensorFlow or model-artifact compatibility issues, use:

```bash
pip install -r requirements.runtime.txt
```

## Environment variables (.env file)

```env
SECRET_KEY=your-secret-key
JWT_SECRET_KEY=your-jwt-secret
MODEL_ARTIFACTS_PATH=./artifacts
MAIL_USERNAME=your-gmail@gmail.com
MAIL_PASSWORD=your-gmail-app-password
MAIL_DEFAULT_SENDER=your-gmail@gmail.com
```

If you are keeping the training project separate, copy the exported files from
[parkinson_voice_awareness/artifacts](../parkinson_voice_awareness/artifacts) into [artifacts](artifacts) before running the backend.

## Database setup

```bash
flask db init
flask db migrate -m "initial"
flask db upgrade
```

## Run

```bash
python app.py
```

Server starts at http://0.0.0.0:5000

## Test health check

```bash
curl http://localhost:5000/api/ping
```

## Guardian email setup

Use Gmail App Password (not regular password).
Enable 2FA on Gmail -> App Passwords -> Generate.
