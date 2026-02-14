"""Shared audio utilities: load, write, time-stretch, pitch-shift, normalize, mix."""

import numpy as np
import librosa
import soundfile as sf


def load_audio(path: str, sr: int = 44100) -> tuple[np.ndarray, int]:
    """Load an audio file as mono float32 at the given sample rate."""
    audio, sr_out = librosa.load(path, sr=sr, mono=True)
    return audio, sr_out


def write_audio(path: str, audio: np.ndarray, sr: int) -> None:
    """Write audio array to a WAV file."""
    sf.write(path, audio, sr, subtype="PCM_24")


def time_stretch(audio: np.ndarray, rate: float) -> np.ndarray:
    """Time-stretch audio by the given rate (>1 = faster, <1 = slower)."""
    if abs(rate - 1.0) < 0.001:
        return audio
    return librosa.effects.time_stretch(audio, rate=rate)


def pitch_shift(audio: np.ndarray, sr: int, semitones: float) -> np.ndarray:
    """Pitch-shift audio by the given number of semitones."""
    if abs(semitones) < 0.01:
        return audio
    return librosa.effects.pitch_shift(audio, sr=sr, n_steps=semitones)


def normalize_peak(audio: np.ndarray, target_db: float = -1.0) -> np.ndarray:
    """Peak-normalize audio to target dB level."""
    peak = np.max(np.abs(audio))
    if peak < 1e-8:
        return audio
    target_linear = 10 ** (target_db / 20.0)
    return audio * (target_linear / peak)


def db_to_linear(db: float) -> float:
    """Convert decibels to linear amplitude."""
    return 10 ** (db / 20.0)


def mix_layers(layers: list[np.ndarray], target_length: int | None = None) -> np.ndarray:
    """Sum multiple audio layers and normalize to prevent clipping.

    All layers are zero-padded to the longest length (or target_length if given).
    The result is peak-normalized to -1 dB.
    """
    if not layers:
        return np.zeros(0, dtype=np.float32)

    length = target_length or max(len(layer) for layer in layers)
    mixed = np.zeros(length, dtype=np.float64)

    for layer in layers:
        padded = np.zeros(length, dtype=np.float64)
        copy_len = min(len(layer), length)
        padded[:copy_len] = layer[:copy_len]
        mixed += padded

    mixed = mixed.astype(np.float32)
    return normalize_peak(mixed, target_db=-1.0)
