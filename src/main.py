"""CLI entry point: analyze and render subcommands."""

import argparse
import json
import os
import random
import sys

AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".aiff", ".aif", ".ogg", ".opus"}


def _resolve_paths(paths: list[str]) -> list[str]:
    """Resolve a mix of files and directories into a flat list of audio file paths."""
    audio_files = []
    for path in paths:
        if os.path.isdir(path):
            for root, _dirs, files in os.walk(path):
                for f in sorted(files):
                    if os.path.splitext(f)[1].lower() in AUDIO_EXTENSIONS:
                        audio_files.append(os.path.join(root, f))
        elif os.path.isfile(path):
            audio_files.append(path)
        else:
            print(f"Warning: {path} not found, skipping", file=sys.stderr)
    return audio_files


def cmd_analyze(args):
    """Run audio analysis on input files."""
    from .analyze import analyze_to_json

    audio_files = _resolve_paths(args.files)
    if not audio_files:
        print("Error: no audio files found", file=sys.stderr)
        sys.exit(1)

    if args.pick and args.pick < len(audio_files):
        audio_files = sorted(random.sample(audio_files, args.pick))

    result = analyze_to_json(audio_files, sr=args.sample_rate)
    print(result)


def cmd_render(args):
    """Render a recipe JSON to WAV files."""
    from .render import render_from_file
    output_files = render_from_file(args.recipe, args.output_dir)

    # Print summary
    print(json.dumps({
        "status": "ok",
        "output_dir": args.output_dir,
        "files": output_files,
    }, indent=2))


def main():
    parser = argparse.ArgumentParser(
        prog="audio-generator",
        description="Audio loop generator toolkit",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # analyze subcommand
    analyze_parser = subparsers.add_parser(
        "analyze",
        help="Analyze audio files and output JSON",
    )
    analyze_parser.add_argument(
        "files",
        nargs="+",
        help="Audio files or directories to analyze (directories are scanned recursively)",
    )
    analyze_parser.add_argument(
        "--pick", "-p",
        type=int,
        default=None,
        help="Randomly pick N files from those found (useful with directories)",
    )
    analyze_parser.add_argument(
        "--sample-rate", "-sr",
        type=int,
        default=44100,
        help="Target sample rate (default: 44100)",
    )
    analyze_parser.set_defaults(func=cmd_analyze)

    # render subcommand
    render_parser = subparsers.add_parser(
        "render",
        help="Render a recipe JSON to WAV files",
    )
    render_parser.add_argument(
        "--recipe", "-r",
        required=True,
        help="Path to recipe JSON file",
    )
    render_parser.add_argument(
        "--output-dir", "-o",
        default="./output",
        help="Output directory (default: ./output)",
    )
    render_parser.set_defaults(func=cmd_render)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
