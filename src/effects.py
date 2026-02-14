"""Pedalboard effects chain builder — maps recipe JSON to pedalboard plugins."""

import numpy as np
import pedalboard


# Map of effect type names to builder functions.
# Each builder takes the effect dict and returns a pedalboard plugin instance.
EFFECT_BUILDERS: dict[str, callable] = {}


def _register(name: str):
    """Decorator to register an effect builder."""
    def decorator(fn):
        EFFECT_BUILDERS[name] = fn
        return fn
    return decorator


@_register("reverb")
def _reverb(params: dict) -> pedalboard.Plugin:
    return pedalboard.Reverb(
        room_size=params.get("room_size", 0.5),
        damping=params.get("damping", 0.5),
        wet_level=params.get("wet_level", 0.3),
        dry_level=params.get("dry_level", 0.7),
    )


@_register("delay")
def _delay(params: dict) -> pedalboard.Plugin:
    return pedalboard.Delay(
        delay_seconds=params.get("delay_seconds", 0.5),
        feedback=params.get("feedback", 0.3),
        mix=params.get("mix", 0.25),
    )


@_register("compressor")
def _compressor(params: dict) -> pedalboard.Plugin:
    return pedalboard.Compressor(
        threshold_db=params.get("threshold_db", -20.0),
        ratio=params.get("ratio", 4.0),
        attack_ms=params.get("attack_ms", 1.0),
        release_ms=params.get("release_ms", 100.0),
    )


@_register("lowpass")
def _lowpass(params: dict) -> pedalboard.Plugin:
    return pedalboard.LowpassFilter(
        cutoff_frequency_hz=params.get("cutoff_hz", 8000.0),
    )


@_register("highpass")
def _highpass(params: dict) -> pedalboard.Plugin:
    return pedalboard.HighpassFilter(
        cutoff_frequency_hz=params.get("cutoff_hz", 80.0),
    )


@_register("distortion")
def _distortion(params: dict) -> pedalboard.Plugin:
    return pedalboard.Distortion(
        drive_db=params.get("drive_db", 20.0),
    )


@_register("bitcrush")
def _bitcrush(params: dict) -> pedalboard.Plugin:
    return pedalboard.Bitcrush(
        bit_depth=params.get("bit_depth", 8),
    )


@_register("chorus")
def _chorus(params: dict) -> pedalboard.Plugin:
    return pedalboard.Chorus(
        rate_hz=params.get("rate_hz", 1.5),
        depth=params.get("depth", 0.5),
        mix=params.get("mix", 0.3),
    )


@_register("gain")
def _gain(params: dict) -> pedalboard.Plugin:
    return pedalboard.Gain(
        gain_db=params.get("gain_db", 0.0),
    )


@_register("limiter")
def _limiter(params: dict) -> pedalboard.Plugin:
    return pedalboard.Limiter(
        threshold_db=params.get("threshold_db", -1.0),
        release_ms=params.get("release_ms", 100.0),
    )


@_register("phaser")
def _phaser(params: dict) -> pedalboard.Plugin:
    return pedalboard.Phaser(
        rate_hz=params.get("rate_hz", 1.0),
        depth=params.get("depth", 0.5),
        feedback=params.get("feedback", 0.0),
        mix=params.get("mix", 0.5),
    )


def build_effect(effect_spec: dict) -> pedalboard.Plugin:
    """Build a single pedalboard plugin from a recipe effect spec."""
    effect_type = effect_spec["type"]
    builder = EFFECT_BUILDERS.get(effect_type)
    if builder is None:
        raise ValueError(f"Unknown effect type: {effect_type!r}. "
                         f"Available: {list(EFFECT_BUILDERS.keys())}")
    return builder(effect_spec)


def build_effects_chain(effects_specs: list[dict]) -> pedalboard.Pedalboard:
    """Build a pedalboard effects chain from a list of effect specs."""
    plugins = [build_effect(spec) for spec in effects_specs]
    return pedalboard.Pedalboard(plugins)


def apply_effects(audio: np.ndarray, sr: int, effects_specs: list[dict]) -> np.ndarray:
    """Apply a chain of effects to audio. Returns processed audio."""
    if not effects_specs:
        return audio
    board = build_effects_chain(effects_specs)
    # Pedalboard expects float32 with shape (channels, samples) or (samples,)
    processed = board(audio.astype(np.float32), sr)
    return processed
