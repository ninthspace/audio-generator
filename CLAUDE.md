# Audio Loop Generator

Python toolkit that Claude Code drives as a skill to generate audio loops from input samples.

## Architecture

Python provides two primitives — `analyze` and `render`. Claude (running in the CLI) orchestrates them via a skill, making all creative decisions itself.

## Commands

```bash
# Analyze samples — outputs JSON to stdout
uv run python -m src.main analyze sample1.wav sample2.wav

# Analyze a directory (recursive) — pick 8 random samples
uv run python -m src.main analyze /path/to/samples/ --pick 8

# Render a recipe — produces WAV files
uv run python -m src.main render --recipe recipe.json --output-dir ./output/my_loops
```

## Project Structure

- `src/main.py` — CLI with analyze/render subcommands
- `src/analyze.py` — Audio analysis → JSON
- `src/render.py` — Recipe JSON → WAV files
- `src/effects.py` — Pedalboard effects chain builder
- `src/audio_utils.py` — Shared audio utilities (load, write, time-stretch, pitch-shift)
- `skills/generate-loops/SKILL.md` — Skill instructions for Claude

## Dependencies

Managed with `uv`. Run `uv sync` to install.

- **librosa** — Audio analysis (BPM, key detection, onset detection, time-stretch, pitch-shift)
- **pedalboard** (Spotify) — Studio-quality effects (reverb, delay, compressor, filter, etc.)
- **soundfile** — WAV I/O
- **numpy/scipy** — Array operations
