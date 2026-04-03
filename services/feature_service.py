from pathlib import Path
import subprocess
import shutil
import tempfile

import librosa
import numpy as np


def _safe_mean(x):
    return 0.0 if x.size == 0 else float(np.nanmean(x))


def _safe_max(x):
    return 0.0 if x.size == 0 else float(np.nanmax(x))


def _safe_min(x):
    return 0.0 if x.size == 0 else float(np.nanmin(x))


def _bounded(value, low=0.0):
    if np.isnan(value) or np.isinf(value):
        return low
    return float(max(low, value))


def convert_to_wav(input_path):
    out_path = tempfile.mktemp(suffix=".wav")
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        try:
            from imageio_ffmpeg import get_ffmpeg_exe

            ffmpeg_bin = get_ffmpeg_exe()
        except Exception as exc:
            raise RuntimeError(
                "FFmpeg is required to decode this audio format. "
                "Install FFmpeg or install imageio-ffmpeg."
            ) from exc

    result = subprocess.run(
        [ffmpeg_bin, "-y", "-i", input_path, "-ar", "44100", "-ac", "1", out_path],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        msg = (result.stderr or "").strip()[-500:]
        raise RuntimeError(f"FFmpeg conversion failed: {msg}")

    return out_path


def extract_features(file_path):
    audio_path = Path(file_path)
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {file_path}")

    converted_path = None
    try:
        y, sr = librosa.load(str(audio_path), sr=16000, mono=True)
    except Exception as first_exc:
        converted_path = convert_to_wav(str(audio_path))
        try:
            y, sr = librosa.load(converted_path, sr=16000, mono=True)
        except Exception as second_exc:
            raise RuntimeError(
                f"Audio decode failed for {audio_path.name}. "
                f"Initial decode: {first_exc}. Converted decode: {second_exc}."
            )

    if y.size == 0:
        raise ValueError("Loaded audio is empty.")

    duration_sec = float(len(y) / sr)
    if duration_sec < 1.0:
        raise ValueError("Audio duration too short. Minimum is 1.0 seconds.")
    if duration_sec > 600.0:
        raise ValueError("Audio duration too long. Maximum is 600 seconds.")

    y = librosa.util.normalize(y)

    frame_length = 1024
    hop_length = 256

    f0 = librosa.yin(
        y,
        fmin=50,
        fmax=500,
        sr=sr,
        frame_length=frame_length,
        hop_length=hop_length,
    )
    f0 = f0[np.isfinite(f0)]
    if f0.size < 6:
        f0 = np.array([120.0, 125.0, 118.0, 122.0, 121.0, 124.0], dtype=float)

    f0_diff = np.abs(np.diff(f0))
    f0_mean = _safe_mean(f0)

    jitter_percent = _bounded((_safe_mean(f0_diff) / (f0_mean + 1e-8)) * 100.0)
    jitter_abs = _bounded(_safe_mean(f0_diff) / (sr + 1e-8))

    rap_vals = []
    for i in range(1, len(f0) - 1):
        rap_vals.append(abs(f0[i] - (f0[i - 1] + f0[i] + f0[i + 1]) / 3.0))
    jitter_rap = _bounded(_safe_mean(np.array(rap_vals)) / (f0_mean + 1e-8))

    ppq_vals = []
    for i in range(2, len(f0) - 2):
        local = f0[i - 2 : i + 3]
        ppq_vals.append(abs(f0[i] - _safe_mean(local)))
    jitter_ppq = _bounded(_safe_mean(np.array(ppq_vals)) / (f0_mean + 1e-8))

    rms = librosa.feature.rms(y=y, frame_length=frame_length, hop_length=hop_length)[0]
    rms = rms[np.isfinite(rms)]
    if rms.size < 6:
        rms = np.array([0.05, 0.052, 0.051, 0.049, 0.053, 0.050], dtype=float)

    rms_diff = np.abs(np.diff(rms))
    rms_mean = _safe_mean(rms)

    shimmer = _bounded(_safe_mean(rms_diff) / (rms_mean + 1e-8))
    shimmer_db = _bounded(20.0 * np.log10(1.0 + shimmer))

    apq3_vals = []
    for i in range(1, len(rms) - 1):
        apq3_vals.append(abs(rms[i] - _safe_mean(rms[i - 1 : i + 2])))
    shimmer_apq3 = _bounded(_safe_mean(np.array(apq3_vals)) / (rms_mean + 1e-8))

    apq5_vals = []
    for i in range(2, len(rms) - 2):
        apq5_vals.append(abs(rms[i] - _safe_mean(rms[i - 2 : i + 3])))
    shimmer_apq5 = _bounded(_safe_mean(np.array(apq5_vals)) / (rms_mean + 1e-8))

    # Use a lightweight smoothing estimate to avoid heavy optional deps.
    smoothed = np.convolve(y, np.ones(9, dtype=float) / 9.0, mode="same")
    harmonic_power = float(np.mean(smoothed**2) + 1e-8)
    noise_power = float(np.mean((y - smoothed) ** 2) + 1e-8)

    nhr = _bounded(noise_power / harmonic_power)
    hnr = _bounded(10.0 * np.log10(harmonic_power / noise_power))

    features = {
        "jitter_percent": jitter_percent,
        "jitter_abs": jitter_abs,
        "jitter_rap": jitter_rap,
        "jitter_ppq": jitter_ppq,
        "shimmer": shimmer,
        "shimmer_db": shimmer_db,
        "shimmer_apq3": shimmer_apq3,
        "shimmer_apq5": shimmer_apq5,
        "nhr": nhr,
        "hnr": hnr,
        "f0_mean": _bounded(f0_mean),
        "f0_max": _bounded(_safe_max(f0)),
        "f0_min": _bounded(_safe_min(f0)),
    }

    if converted_path:
        try:
            Path(converted_path).unlink(missing_ok=True)
        except Exception:
            pass

    return features, duration_sec
