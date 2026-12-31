# AGENTS.md — FretDance AI Collaboration Guide

English | [简体中文](AGENTS.zh-CN.md)

MIDI → guitar/bass performance animation data generator (Python 3.10+, managed with uv). Core algorithms: entropy-minimizing left-hand fretting solver + right-hand plucking search; outputs JSON animation data, which the Blender add-on imports to generate keyframes. **The original author has stopped updating this repository** (successor: the MusicDoll series); changes focus on preserving compatibility rather than large refactors.

## Entry Files

| File | Purpose |
| --- | --- |
| `FretDancer.py` | Core pipeline library (shared by CLI and Gradio) |
| `FretDaner.py` | Legacy misspelling-compatible entry (re-exports symbols from `FretDancer`) |
| `FretDanceOpenSource.py` | CLI entry (argparse, subcommands `list` / `info` / `generate`) |
| `main.py` | Gradio Web UI entry |
| `run_gradio.cmd` | Windows batch script to launch Gradio by double-click |
| `fretDancer.ipynb` | Original notebook version |
| `__init__.py` (root) | Only algorithm notes, not a package entry |

## Common Commands

```bash
uv sync                                          # install dependencies
uv run FretDanceOpenSource.py list               # list avatars
uv run FretDanceOpenSource.py info <midi name>   # inspect MIDI info
uv run FretDanceOpenSource.py generate -a <avatar> -m <midi name>
uv sync --extra ui                               # install Gradio dependencies to run the UI
uv run main.py                                   # Gradio UI
uv run python -m unittest discover -s tests -p "test*.py"   # run all tests
uv run pytest -q                                 # or use pytest
uv run ruff check .                              # static checks
uv run python src/utils/lower_octave.py <in.mid> [-o <out.mid>]   # lower a MIDI by one octave
```

`generate` defaults to FPS=24; the Gradio UI defaults to FPS=30. The difference is intentional; changing one requires checking the other's documentation. Gradio and CLI share `FretDancer.run_generation_pipeline()` (Gradio wraps it via `FretDancer.main()`), and their parameters (disable barre, enable harmonics, random seed, max fret, etc.) are aligned.

## Directory Conventions

- `src/animate` animation data generation; `src/guitar` guitar/string/note models; `src/hand` left/right-hand solving; `src/midi` MIDI parsing; `src/utils` utilities
- `src/HandPoseRecorder.py` sits flat in `src/` root (not inside a subpackage); import path is `src.HandPoseRecorder`
- `src/fret_dance_addon/` is the Blender add-on (installed as a zip, targeting Blender 4.5); its `readme.md` / `one_click_init.md` ship with the add-on, **do not move them to docs/**. When testing the add-on with Blender MCP, copy changed files to the installed directory `%APPDATA%\Blender Foundation\Blender\4.5\scripts\addons\fret_dance_addon\` and reload the add-on first, otherwise you are testing old code
- `asset/controller_infos/*.json` avatar configs and `asset/midi/` MIDI assets: new files are ignored by .gitignore; the repository keeps only some tracked sample assets
- `output/` is entirely generated artifacts: do not edit or commit

## Key Rules

1. **Avatar name suffix determines playing style**: ending in `_E` = electric guitar (pick; right hand derived directly from left hand); ending in `_B` = bass (4 strings, default tuning `G1,D1,A1,E2`); others = classical guitar/fingerstyle. The MIDI score must match the avatar type.
2. **String pitch notation**: e.g. `"e, b, G, D, A, E1"`, from high string to low string; case and numeric suffixes indicate octaves; parsing is in `FretDancer.py`'s `parse_string_notes` (underlying: `getKeynoteByValue` in `src/guitar/GuitarString.py`).
3. **Dependencies follow pyproject.toml** (synced with uv.lock); `requirements.txt` is a legacy pinned list for old users only — do not add new dependencies to it.
4. Code comments, logs and CLI output are in Chinese (partly bilingual); keep the style consistent.
5. Output file naming is fixed as `{midi name}_{track number}_{purpose}.json` (animation files have an `{avatar}_` prefix); path constants live in `src/utils/paths.py`, and output file naming/joining is centralized in `run_generation_pipeline()` in `FretDancer.py` (shared by CLI and Gradio).

## Module Map (Implementation Locator)

| File | Key classes/functions | Notes |
| --- | --- | --- |
| `FretDancer.py` | `parse_string_notes`/`parse_tracks`/`parse_fps`/`resolve_midi_path`, `generateLeftHandRecorder`, `update_recorder_pool`, `generateRightHandRecorder`, `update_right_hand_recorder_pool`, `leftHand2ElectronicRightHand`, `run_generation_pipeline`, `main` | Argument parsing, left/right-hand search loops, artifact naming and writing; `GUITAR_TYPE_OPTIONS` defines default guitar/bass tunings |
| `FretDanceOpenSource.py` | `list_avatars`, `cmd_info`, `cmd_generate`, `main` | CLI subcommands; `--octave-down` is a hidden compatibility option (equivalent to `--note-offset -12`) |
| `main.py` | `scan_midi_info`, `check_and_exec`, `refresh_asset_files` | Gradio form and parameter forwarding; default FPS 30 |
| `src/midi/midiToNote.py` | `get_tempo_changes`, `calculate_frame`, `midiToGuitarNotes`, `export_midi_info`, `processedNotes`/`compressNotes`/`simplifyNotes` | Note parsing (`note + note_offset - capo`), same-tick merging, tick→frame, >6-note simplification (remove octave notes first, then random removal by seed) |
| `src/guitar/MusicNote.py` | `KEYNOTES` (`C=48`), `MusicNote`, `getCurrentKeynotes` | Note name ↔ MIDI number; octave naming: 0 uppercase, 1 lowercase, >1 lowercase + digit, <0 uppercase + digit |
| `src/guitar/GuitarString.py` | `DEFAULT_MAX_FRET`, `GuitarString`, `createGuitarStrings`, `getKeynoteByValue` | String base note, valid frets `0..max_fret` (default 22); string pitch parsing rules (`e` = higher octave, `E1` = lower octave, `#` adds a semitone) |
| `src/guitar/Guitar.py` | `Guitar`, `getHarmonicNotes` | `stringDistance=0.85`, `fullString=64.7954` (left-hand entropy geometry), `max_fret=22`; harmonic positions 5(+24)/7(+19)/12(+12)/4(+28)/9(+28) |
| `src/hand/LeftFinger.py` | `PRESSSTATE`, `FINGERS`, `get_string_indices`, `LeftFinger` | Press states 0~5, finger indices -1..4; `stringIndices` records all strings touched by a barre, old records fall back to `stringIndex` |
| `src/hand/LeftHand.py` | `LeftHand.generateNextHands`, `verifyValid`, `calculateDiff`, `reArrangeFingers` | Hand pose generation (pressed/barre/kept/resting fingers), validity checks, entropy calculation (position change lift + finger displacement + pressing surcharge) |
| `src/hand/RightHand.py` | `generatePossibleRightHands`, `RightHand`, `calculateRightHandFingers`, `calculateRightPick`, 4 `*_finger_position_method` variants | p/i/m/a plucking enumeration and validation (strictly decreasing on guitar, same-string allowed on bass), right-hand entropy, per-frame positioning chosen by avatar data format |
| `src/HandPoseRecorder.py` | `HandPoseRecorder.save`, `RightHandRecorder.save`, `HandPoseRecordPool`, `_merge_left_hand_records` | top-N candidate pool (`check_insert_index`/`insert_new_hand_pose_recorder`), same-frame chord merging, recorder JSON serialization |
| `src/animate/animate.py` | `leftHand2Animation`, `animatedLeftHand`, `twiceLerp`/`twiceLerpFingers`/`twiceLerpBarreFingers`/`twiceLerpBarreHand`, `rightHand2Animation`, `ElectronicRightHand2Animation`, `addPitchwheel`, `animated_guitar_string` | Left-hand frame insertion (press/action/rest timing), anchor bilinear interpolation, right-hand ready/played frames, pitch-bend insertion, string vibration influence |
| `src/utils/utils.py` | `convertNotesToChord`, `convertChordTofingerPositions`, `verifyValidCombination`, `slerp`, `lerp_by_fret`, `getStringTouchPosition` | Chord position enumeration and fingering validity, quaternion slerp, fret interpolation, finger-motion plane × string intersection |
| `src/utils/avatar_adapter.py` | `load_avatar_data`, `get_right_hand_format`, `is_legacy_avatar`, `supports_barre` | Avatar JSON cache and normalization; format detection `new`/`legacy_2025`/`old_ball`/`legacy_2024` |
| `src/utils/paths.py` | Path constants, `ensure_output_dirs`, `controller_info_path`, `midi_path` | All absolute paths based on the repository root |
| `src/fret_dance_addon/__init__.py` | `FRET_DANCE_OT_*`, `WM_OT_mmd2blender_initialize`, panel | Add-on entry and operators; `bl_info` requires Blender 4.5 |
| `src/fret_dance_addon/base_states.py` | `BaseState`, `export_controller_info`, `import_controller_info`, `transfer_left_hand_state`, `transfer_right_hand_state`, `bind_guitar_objects` | Controller/recorder naming and creation, Set/Load/export/import all in world space, avatar info JSON, guitar binding (`matrix_parent_inverse` stays identity) |
| `src/fret_dance_addon/one_click_init.py` | `create_guitar_points`, `validate_guitar_points`, `one_click_initialize`, `right_hand_state_locations`, `record_base_states` | 6 anchors → `Fret_P0~P3` (string 1/lowest string × 1st/12th fret press points at 0.5/11.5 fret positions) and right-hand three-state expected positions; see `one_click_init.md` |
| `src/fret_dance_addon/mmd2blender.py` | `mmd2blender`, `move_objs_to_bones`, `set_iks` | MMD armature conversion: MCH/Tar bones, arm IK (chain length configurable 2/3, default 2) and finger IK (chain length 3), constraints |
| `src/fret_dance_addon/make_animation.py` | `animate_hand`, `animate_string`, `clear_all_keyframe`, `clear_string_animation` | Writes controller keyframes (world positions converted via `matrix_world`, rotations written as local quaternions; loads clear old controller actions first), shape keys `s{string}fret{fret}` and `is_vib`; clears old keyframes (`Tar*` only clears Z location and shape keys) |

## Data Flow and Intermediate Artifacts

```
MIDI → notes_map/pitch_wheel_map/messages
     → lefthand_recorder.json (avatar-independent; same-frame records merged)
     → lefthand_animation.json (depends on avatar controller data; contains frame/fingerInfos/pitchwheel)
     → righthand_recorder.json (reads left-hand records; electric guitar derives strings directly)
     → righthand_animation.json (depends on avatar data; frame/fingerInfos)
     → guitar_string_recorder.json (frame/stringIndex/fret/influence)
     → animation_config.json (absolute paths of the three animation files)
```

See the "Output File System" section of [docs/architecture.md](docs/architecture.md) for field structures (Chinese version: [architecture.zh-CN.md](docs/architecture.zh-CN.md)).

## Key Implementation Parameters and Invariants

- **Candidate pool size**: `HandPoseRecordPool(100)` (top-100 for both left and right hands); when no valid fingering/plucking exists, the previous pose is copied as a fallback so the pool never becomes empty.
- **Left-hand entropy**: string distance `0.85`, string length `64.7954`, off-fretboard surcharge `0.025`; fret-direction position computed with `lerp_by_fret(0, 0.5, fret)`; changing hand position adds `0.025` for each pressed old finger.
- **Left-hand constraints**: normal fretting on lower strings (index > 2) ≤ fret 16; fret span ≤ 5 at low positions (<8) and ≤ 6 at high positions; no more than 4 non-zero frets; `verifyValid` checks finger/fret monotonicity and stretch limits; fret upper bound is `max(max_fret - (4 - fingerIndex) - stringIndex, 16)`, where `max_fret` defaults to 22 and is adjustable within 16~30 (`--max-fret` / Gradio `max fret`).
- **Right-hand entropy**: sum of four-finger position differences + repeated-finger penalties (`repeat_punish=10`, p weight halved; other fingers doubled; `preUsedFingers` multiplied by 0.5 again).
- **Right-hand positioning**: `new` format `hand_position = -0.6*avg+3.6`, legacy formats `0.6*avg-0.6`; p finger weight is 3 in `avg`; plucking amplitude `0.725*|P0-P1|/(max_string+1)` for new format, `0.003*6/(max_string+1)` for legacy formats.
- **Left-hand animation timing**: `press_duration = FPS/16`, `elapsed_frame = 3*press_duration`, finger lift `1.2*press_duration`, `press_distance = |P0-P1|/5`; the gap to the next frame determines which hold/lift/ready frames are inserted.
- **Right-hand animation timing**: `elapsed_frame = int(FPS/15)` (`FPS/15` for electric guitar); strumming (`usedFingers==[]` or electric guitar with > 3 strings) doubles the duration.
- **String animation**: `elapsed_frame = FPS/8`; `ready(frame-1, 0)` → `start(frame, 0.5)` → `end(min(frame+elapsed, next_frame), 0)`, with midpoint `influence=1` when the span > 2.
- **Pitch bend**: same tick keeps the last event; events coinciding with a pose are written directly, otherwise inserted in `[current_tick, next_tick)`.
- **Reproducibility**: `--seed` applies to `random.Random` (note simplification), `np.random.default_rng` (left-hand jitter) and `np.random.seed` (legacy right-hand positioning).
- **Avatar data format**: `load_avatar_data` must detect the format before normalization; when `supports_barre` is False, barre is disabled automatically with a warning.
- **Add-on object protocol**: `Fret_P0` = string 1 fret-1 press point, `Fret_P1` = lowest string fret-1 press point, `Fret_P2` = string 1 fret-12 press point, `Fret_P3` = lowest string fret-12 press point; press points sit inside the fret space (0.5/11.5 fret positions from F0/F12 anchors, not on the fret wires); `HP/TP` are IK pole targets, excluded from guitar binding and not moved by One-Click Init when already attached to the character; Left-hand `P4` is fully removed (only `Fret_P0~P3` and 12 left-hand state combinations exist); `setup_all_objects()` deletes any legacy `Fret_P4` / `*_P4_*` recorder objects.
- **Binding invariant**: `bind_guitar_objects` snapshots all world matrices first; the parent `matrix_parent_inverse` must be identity; sub-controllers already parented under other controllers are skipped (they follow their parent); separate guitar string objects `string{digits}` are also bound to the guitar object when present; existing `location`/`rotation_quaternion` action keyframes are re-expressed by `new effective parent matrix^-1 @ old effective parent matrix` so playback is not displaced after bind/unbind.

## Where to Make Common Changes

| What to change | Where |
| --- | --- |
| CLI arguments/defaults | `FretDanceOpenSource.py` (CLI), `main.py` (Gradio; keep both sides aligned) |
| Output naming/directories | `run_generation_pipeline()` in `FretDancer.py` + `src/utils/paths.py` |
| Note parsing/merging/simplification rules | `src/midi/midiToNote.py` |
| Note-name parsing/default tunings | `src/guitar/GuitarString.py`, `FretDancer.GUITAR_TYPE_OPTIONS` |
| Left-hand fingering enumeration/validity/entropy | `src/utils/utils.py`, `src/hand/LeftHand.py` |
| Right-hand plucking enumeration/validation/entropy | `src/hand/RightHand.py` (`generatePossibleRightHands`, `RightHand.calculateDiff`) |
| Right-hand per-frame positioning/legacy avatar compatibility | the 4 `*_finger_position_method` variants in `src/hand/RightHand.py`, `src/utils/avatar_adapter.py` |
| Left-hand animation frame insertion/timing | `leftHand2Animation`, `interpolate_left_hand_frames` in `src/animate/animate.py` |
| Pitch bend/string animation | `addPitchwheel`, `animated_guitar_string` in `src/animate/animate.py` |
| Add-on panel/operators | `src/fret_dance_addon/__init__.py` |
| One-Click Init/anchor geometry | `src/fret_dance_addon/one_click_init.py` + `one_click_init.md` |
| State recorders/import-export/binding | `src/fret_dance_addon/base_states.py` |
| MMD bones/IK | `src/fret_dance_addon/mmd2blender.py` |
| Keyframe/shape-key writing | `src/fret_dance_addon/make_animation.py` |

## Pitfalls

- Changing animation duration/frame-insertion constants affects results at all FPS values; `test_pipeline` asserts that two runs with the same input and seed produce byte-identical output, so run tests first when changing random or ordering logic.
- Add-on code depends on `bpy`/`mathutils` and cannot be imported outside the repository; do not pull it into the core pipeline's import chain. `src/utils/utils.py` has a numpy fallback for `mathutils`, but `src/fret_dance_addon` does not.
- Do not delete `FretDaner.py` or the old function aliases; `test_cli.py` and old user scripts depend on them.
- Assets under `asset/` are ignored by .gitignore; tests rely on tracked samples such as `asuka.json` and `Sunburst.mid`, so new tests should not assume arbitrary avatars/songs exist.
- When changing output field names or recorder naming, check the generator, `avatar_adapter`, the Blender add-on (`base_states.py`/`make_animation.py`) and `one_click_init.md` all at once.

## Further Documentation

| Document | Contents |
| --- | --- |
| [docs/getting-started.md](docs/getting-started.md) (Chinese: [getting-started.zh-CN.md](docs/getting-started.zh-CN.md)) | Installation, full CLI options, Gradio usage, output description, Blender add-on installation and full workflow, FAQ |
| [docs/architecture.md](docs/architecture.md) (Chinese: [architecture.zh-CN.md](docs/architecture.zh-CN.md)) | Pipeline architecture, module responsibilities, core algorithms and interpolation, JSON structures, add-on implementation, tests and CI |
| [src/fret_dance_addon/readme.md](src/fret_dance_addon/readme.md) | Add-on panel manual |
| [src/fret_dance_addon/one_click_init.md](src/fret_dance_addon/one_click_init.md) | One-Click Init principles (Fret anchor interpolation, 12-TET derivation, right-hand placement) |

<!-- neat-freak: initialized at 2026-10-19 -->
