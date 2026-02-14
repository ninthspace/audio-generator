"""Recipe rendering engine — turns a recipe JSON into WAV files."""

import json
import os
import shutil

import numpy as np

from .audio_utils import (
    db_to_linear,
    load_audio,
    mix_layers,
    normalize_peak,
    pitch_shift,
    time_stretch,
    write_audio,
)
from .effects import apply_effects


def _calculate_duration(bpm: float, bars: int) -> float:
    """Calculate total loop duration in seconds."""
    beat_duration = 60.0 / bpm
    bar_duration = beat_duration * 4
    return bar_duration * bars


def _render_sequenced_layer(layer: dict, total_duration: float, bpm: float,
                            bars: int, sr: int) -> np.ndarray:
    """Render a sequenced (step-sequencer) layer."""
    source_path = layer["source"]
    audio, _ = load_audio(source_path, sr=sr)

    # Extract slice if specified
    slice_range = layer.get("slice")
    if slice_range:
        start_sample = int(slice_range[0] * sr)
        end_sample = int(slice_range[1] * sr)
        audio = audio[start_sample:end_sample]

    # Apply pitch shift
    semitones = layer.get("pitch_semitones", 0)
    if semitones:
        audio = pitch_shift(audio, sr, semitones)

    # Apply reverse
    if layer.get("reverse", False):
        audio = np.flip(audio).copy()

    # Build the pattern output
    steps_per_bar = layer.get("steps", 16)
    pattern = layer.get("pattern", [])
    velocity = layer.get("velocity", [])

    total_samples = int(total_duration * sr)
    output = np.zeros(total_samples, dtype=np.float32)

    total_steps = steps_per_bar * bars
    step_duration = total_duration / total_steps

    for step_idx in range(total_steps):
        # Pattern wraps per bar
        pattern_idx = step_idx % len(pattern) if pattern else 0
        if not pattern or pattern[pattern_idx] == 0:
            continue

        # Get velocity for this step
        vel = 1.0
        if velocity and pattern_idx < len(velocity):
            vel = velocity[pattern_idx]
        if vel == 0:
            continue

        # Place the sample at this step position
        start_sample = int(step_idx * step_duration * sr)
        end_sample = min(start_sample + len(audio), total_samples)
        copy_len = end_sample - start_sample

        if copy_len > 0:
            output[start_sample:end_sample] += audio[:copy_len] * vel

    # Apply gain
    gain_db = layer.get("gain_db", 0.0)
    if gain_db != 0.0:
        output *= db_to_linear(gain_db)

    # Apply layer effects
    effects = layer.get("effects", [])
    if effects:
        output = apply_effects(output, sr, effects)

    return output


def _render_loop_layer(layer: dict, total_duration: float, bpm: float,
                       bars: int, sr: int) -> np.ndarray:
    """Render a loop layer — time-stretch, tile/trim to fill duration."""
    source_path = layer["source"]
    audio, _ = load_audio(source_path, sr=sr)

    # Apply pitch shift first (before time-stretching)
    semitones = layer.get("pitch_semitones", 0)
    if semitones:
        audio = pitch_shift(audio, sr, semitones)

    # Apply reverse
    if layer.get("reverse", False):
        audio = np.flip(audio).copy()

    # Time-stretch from original BPM to target BPM
    original_bpm = layer.get("original_bpm")
    if original_bpm and original_bpm != bpm:
        stretch_rate = original_bpm / bpm
        audio = time_stretch(audio, stretch_rate)

    # Tile or trim to fill total duration
    total_samples = int(total_duration * sr)

    if len(audio) >= total_samples:
        # Trim
        audio = audio[:total_samples]
    else:
        # Tile
        tiled = np.zeros(total_samples, dtype=np.float32)
        pos = 0
        while pos < total_samples:
            copy_len = min(len(audio), total_samples - pos)
            tiled[pos:pos + copy_len] = audio[:copy_len]
            pos += len(audio)
        audio = tiled

    # Apply gain
    gain_db = layer.get("gain_db", 0.0)
    if gain_db != 0.0:
        audio = audio * db_to_linear(gain_db)

    # Apply layer effects
    effects = layer.get("effects", [])
    if effects:
        audio = apply_effects(audio, sr, effects)

    return audio


def render_recipe(recipe: dict, output_dir: str) -> dict:
    """Render a recipe and write WAV files to output_dir.

    Returns a dict with paths to all generated files.
    """
    bpm = recipe["bpm"]
    sr = recipe.get("sample_rate", 44100)
    bars = recipe.get("bars", 4)
    total_duration = _calculate_duration(bpm, bars)
    total_samples = int(total_duration * sr)

    # Create output dirs
    stems_dir = os.path.join(output_dir, "stems")
    os.makedirs(stems_dir, exist_ok=True)

    all_loop_mixes = []
    output_files = {"stems": [], "loops": [], "mix": None, "recipe": None}

    for loop_spec in recipe.get("loops", []):
        loop_name = loop_spec["name"]
        layer_audios = []

        for layer in loop_spec.get("layers", []):
            layer_type = layer.get("type", "sequenced")

            if layer_type == "sequenced":
                layer_audio = _render_sequenced_layer(
                    layer, total_duration, bpm, bars, sr)
            elif layer_type == "loop":
                layer_audio = _render_loop_layer(
                    layer, total_duration, bpm, bars, sr)
            else:
                raise ValueError(f"Unknown layer type: {layer_type!r}")

            layer_audios.append(layer_audio)

            # Write individual stem
            source_name = os.path.splitext(
                os.path.basename(layer["source"]))[0]
            stem_filename = f"{loop_name}_{source_name}.wav"
            stem_path = os.path.join(stems_dir, stem_filename)
            write_audio(stem_path, normalize_peak(layer_audio), sr)
            output_files["stems"].append(stem_path)

        # Mix layers for this loop
        if layer_audios:
            loop_mix = mix_layers(layer_audios, target_length=total_samples)

            # Apply loop-level (bus) effects
            loop_effects = loop_spec.get("effects", [])
            if loop_effects:
                loop_mix = apply_effects(loop_mix, sr, loop_effects)

            loop_path = os.path.join(output_dir, f"{loop_name}.wav")
            write_audio(loop_path, loop_mix, sr)
            output_files["loops"].append(loop_path)
            all_loop_mixes.append(loop_mix)

    # Final mix of all loops
    if all_loop_mixes:
        final_mix = mix_layers(all_loop_mixes, target_length=total_samples)
        mix_path = os.path.join(output_dir, "mix.wav")
        write_audio(mix_path, final_mix, sr)
        output_files["mix"] = mix_path

    # Copy recipe to output
    recipe_path = os.path.join(output_dir, "recipe.json")
    with open(recipe_path, "w") as f:
        json.dump(recipe, f, indent=2)
    output_files["recipe"] = recipe_path

    return output_files


def render_from_file(recipe_path: str, output_dir: str) -> dict:
    """Load a recipe JSON file and render it."""
    with open(recipe_path) as f:
        recipe = json.load(f)
    return render_recipe(recipe, output_dir)
