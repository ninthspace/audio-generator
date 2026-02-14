"""Audio analysis — produces JSON with BPM, key, transients, slices, spectral info."""

import json
import math
import sys

import librosa
import numpy as np

from .audio_utils import load_audio


def _nearest_power_of_2_bars(bars: float) -> int:
    """Round to the nearest power-of-2 bar count (1, 2, 4, 8, 16, ...)."""
    if bars < 0.75:
        return 1
    log2 = math.log2(bars)
    return int(2 ** round(log2))


def _classify_frequency_band(centroid_mean: float) -> str:
    """Classify spectral centroid into frequency band."""
    if centroid_mean < 500:
        return "low"
    elif centroid_mean < 2000:
        return "mid"
    elif centroid_mean < 6000:
        return "high"
    else:
        return "wide"


def _detect_key(audio: np.ndarray, sr: int) -> tuple[str | None, str | None]:
    """Detect musical key and mode from chroma features."""
    chroma = librosa.feature.chroma_cqt(y=audio, sr=sr)
    chroma_mean = np.mean(chroma, axis=1)

    # Krumhansl-Schmuckler key profiles
    major_profile = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09,
                              2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
    minor_profile = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53,
                              2.54, 4.75, 3.98, 2.69, 3.34, 3.17])

    note_names = ["C", "C#", "D", "D#", "E", "F",
                  "F#", "G", "G#", "A", "A#", "B"]

    best_corr = -1.0
    best_key = None
    best_mode = None

    for shift in range(12):
        shifted = np.roll(chroma_mean, -shift)
        major_corr = np.corrcoef(shifted, major_profile)[0, 1]
        minor_corr = np.corrcoef(shifted, minor_profile)[0, 1]

        if major_corr > best_corr:
            best_corr = major_corr
            best_key = note_names[shift]
            best_mode = "major"
        if minor_corr > best_corr:
            best_corr = minor_corr
            best_key = note_names[shift]
            best_mode = "minor"

    # Only return key if correlation is strong enough
    if best_corr < 0.5:
        return None, None

    return best_key, best_mode


def analyze_file(path: str, sr: int = 44100) -> dict:
    """Analyze a single audio file and return a dict of properties."""
    audio, sr = load_audio(path, sr=sr)
    duration = len(audio) / sr
    filename = path.rsplit("/", 1)[-1] if "/" in path else path

    # RMS energy
    rms = librosa.feature.rms(y=audio)[0]
    rms_mean = float(np.mean(rms))

    # Spectral centroid
    centroid = librosa.feature.spectral_centroid(y=audio, sr=sr)[0]
    centroid_mean = float(np.mean(centroid))
    frequency_band = _classify_frequency_band(centroid_mean)

    # BPM detection
    bpm = None
    bpm_confidence = None
    estimated_bars = None
    tempo_result = librosa.beat.beat_track(y=audio, sr=sr)
    if tempo_result[0] is not None:
        detected_bpm = float(np.atleast_1d(tempo_result[0])[0])
        # Compute beat confidence from onset autocorrelation
        onset_env = librosa.onset.onset_strength(y=audio, sr=sr)
        ac = librosa.autocorrelate(onset_env, max_size=len(onset_env))
        if len(ac) > 1 and ac[0] > 0:
            confidence = float(np.max(ac[1:]) / ac[0])
        else:
            confidence = 0.0
        if detected_bpm > 0:
            bpm = round(detected_bpm, 1)
            bpm_confidence = round(confidence, 2)

    # Is loop heuristic
    is_loop = duration > 1.0 and bpm is not None and (bpm_confidence or 0) > 0.5

    # Estimated bars for loops
    if is_loop and bpm:
        beat_duration = 60.0 / bpm
        bar_duration = beat_duration * 4
        raw_bars = duration / bar_duration
        estimated_bars = _nearest_power_of_2_bars(raw_bars)

    # Key detection
    key, mode = _detect_key(audio, sr)

    # Transient / onset detection
    onset_frames = librosa.onset.onset_detect(y=audio, sr=sr, units="frames")
    onset_times = librosa.frames_to_time(onset_frames, sr=sr)
    transients = [round(float(t), 3) for t in onset_times]

    # Auto-slicing
    slices = []
    if is_loop and bpm:
        # Beat-aligned slices
        beat_duration = 60.0 / bpm
        num_beats = max(1, round(duration / beat_duration))
        for i in range(num_beats):
            start = i * beat_duration
            end = min((i + 1) * beat_duration, duration)
            # RMS for this slice
            start_sample = int(start * sr)
            end_sample = int(end * sr)
            slice_audio = audio[start_sample:end_sample]
            slice_rms = float(np.sqrt(np.mean(slice_audio ** 2))) if len(slice_audio) > 0 else 0.0
            slices.append({
                "start": round(start, 3),
                "end": round(end, 3),
                "label": f"beat_{i + 1}",
                "rms": round(slice_rms, 3),
            })
    else:
        # Transient-based slices for one-shots
        if len(transients) > 1:
            for i, t in enumerate(transients):
                end = transients[i + 1] if i + 1 < len(transients) else duration
                start_sample = int(t * sr)
                end_sample = int(end * sr)
                slice_audio = audio[start_sample:end_sample]
                slice_rms = float(np.sqrt(np.mean(slice_audio ** 2))) if len(slice_audio) > 0 else 0.0
                slices.append({
                    "start": round(t, 3),
                    "end": round(end, 3),
                    "label": f"slice_{i + 1}",
                    "rms": round(slice_rms, 3),
                })
        else:
            # Single slice for the whole file
            slice_rms = float(np.sqrt(np.mean(audio ** 2))) if len(audio) > 0 else 0.0
            slices.append({
                "start": 0.0,
                "end": round(duration, 3),
                "label": "full",
                "rms": round(slice_rms, 3),
            })

    result = {
        "path": path,
        "filename": filename,
        "duration": round(duration, 3),
        "sample_rate": sr,
        "bpm": bpm,
        "bpm_confidence": bpm_confidence,
        "key": key,
        "mode": mode,
        "is_loop": is_loop,
        "rms_mean": round(rms_mean, 3),
        "spectral_centroid_mean": round(centroid_mean, 1),
        "frequency_band": frequency_band,
        "transients": transients,
        "slices": slices,
    }

    if estimated_bars is not None:
        result["estimated_bars"] = estimated_bars

    return result


def analyze_files(paths: list[str], sr: int = 44100) -> dict:
    """Analyze multiple audio files and return combined JSON-serializable result."""
    samples = []
    for path in paths:
        try:
            info = analyze_file(path, sr=sr)
            samples.append(info)
        except Exception as e:
            print(f"Warning: failed to analyze {path}: {e}", file=sys.stderr)
    return {"samples": samples}


def analyze_to_json(paths: list[str], sr: int = 44100) -> str:
    """Analyze files and return JSON string."""
    result = analyze_files(paths, sr=sr)
    return json.dumps(result, indent=2)
