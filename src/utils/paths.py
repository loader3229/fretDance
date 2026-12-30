"""Centralized filesystem locations for fretDance.

Using paths derived from this file (instead of hard-coded relative paths) makes
the pipeline independent of the current working directory and safe on every
operating system.
"""
from pathlib import Path

# src/utils/paths.py -> parents[0] = utils, [1] = src, [2] = repository root
ROOT = Path(__file__).resolve().parents[2]

ASSET_DIR = ROOT / "asset"
CONTROLLER_INFO_DIR = ASSET_DIR / "controller_infos"
MIDI_DIR = ASSET_DIR / "midi"

OUTPUT_DIR = ROOT / "output"
OUTPUT_MIDI_INFO_DIR = OUTPUT_DIR / "midi_info"
OUTPUT_HAND_RECORDER_DIR = OUTPUT_DIR / "hand_recorder"
OUTPUT_HAND_ANIMATION_DIR = OUTPUT_DIR / "hand_animation"
OUTPUT_STRING_RECORDER_DIR = OUTPUT_DIR / "string_recorder"
OUTPUT_ANIMATION_CONFIG_DIR = OUTPUT_DIR / "animation_config"

# All output directories that the pipeline writes into.
ALL_OUTPUT_DIRS = (
    OUTPUT_MIDI_INFO_DIR,
    OUTPUT_HAND_RECORDER_DIR,
    OUTPUT_HAND_ANIMATION_DIR,
    OUTPUT_STRING_RECORDER_DIR,
    OUTPUT_ANIMATION_CONFIG_DIR,
)


def ensure_output_dirs() -> None:
    """Create every output directory if it does not exist yet."""
    for directory in ALL_OUTPUT_DIRS:
        directory.mkdir(parents=True, exist_ok=True)


def controller_info_path(avatar: str) -> Path:
    """Return the controller-info JSON path for an avatar name."""
    return CONTROLLER_INFO_DIR / f"{avatar}.json"


def midi_path(midi_name: str) -> Path:
    """Return the MIDI path for a MIDI file name (with or without extension)."""
    return MIDI_DIR / f"{midi_name}.mid"
