## FretDance

![pic](asset/img/20240517043331.png)

[中文说明点击这里](readMeCN.md)

Electric Guitar Performance Video: [Furina - Maiden's Capriccio](https://www.bilibili.com/video/BV183t9zXEu6/)

Classical Guitar Performance Video: [Jeht - Bird's Poem](https://www.bilibili.com/video/BV1HmY6zEEwZ/)

For detailed tutorials and documentation, please visit my Zhihu Column (知乎专栏): [fretDance Column](https://www.zhihu.com/column/c_1932748054936684153)

Tutorial in BiliBili: [FretDance Video Tutorial](https://www.bilibili.com/video/BV1jYp8zQEh2/?spm_id_from=333.1387.0.0)

### Features

- **MIDI → animation data**: parses MIDI tracks/channels/tempo changes, merges same-tick notes and pitch-wheel events, and converts ticks to frames at any (fractional) FPS.
- **Left-hand solver**: enumerates chord positions and fingerings on the fretboard, then keeps the lowest-entropy hand-pose trajectories (top 100 per step) with support for barre chords, open strings, harmonic notes, capo and note offsets.
- **Right-hand solver**: searches p/i/m/a finger assignments for fingerstyle guitar and bass, or derives pick strokes directly from the left-hand track for electric guitar (`_E` avatars).
- **Animation data export**: interpolates controller positions per frame using avatar controller data (`asset/controller_infos/*.json`), generates guitar-string vibration data and pitch-wheel keyframes, and writes an `animation_config.json` consumed by the Blender add-on.
- **Blender add-on**: one-click initialization from 6 guitar anchor points, Set/Load hand states, MMD bone setup (IK/Tar/MCH bones), guitar-binding, and batch keyframe/shape-key writing.
- **Compatibility**: automatically detects and normalizes several historical avatar JSON layouts and avatar suffixes (`_E` electric guitar, `_B` bass, others classical/fingerstyle).

### Quick Start (CLI)

Requires Python 3.10+. With [uv](https://docs.astral.sh/uv/) installed:

```bash
uv sync
uv run FretDanceOpenSource.py list        # list available avatars (asset/controller_infos)
uv run FretDanceOpenSource.py info lemon  # inspect a MIDI file in asset/midi
uv run FretDanceOpenSource.py generate -a asuka -m lemon -t 1   # generate animation data (notes on track 1)
```

Key `generate` options: `-t` MIDI tracks, `-c` channel, `--fps` (default 24), `-s` custom string notes, `--capo`, `--note-offset` (semitones applied to all MIDI notes; default 0, -12 = one octave down), `--disable-barre`, `--use-harm-note`, `--seed`. Full parameter reference: [docs/getting-started.md](docs/getting-started.md).

There is also a Gradio web UI (`uv sync --extra ui` then `uv run main.py`, default FPS 30; on Windows you can double-click `run_gradio.cmd`) and an original notebook version (`fretDancer.ipynb`).

### Outputs

All generated files go to `output/` (git-ignored):

| Directory | Files | Content |
| --- | --- | --- |
| `output/midi_info/` | `<song>_<track>_notes_map.json`, `_messages.json` | Parsed chord/note sequence and MIDI messages |
| `output/hand_recorder/` | `<song>_<track>_lefthand_recorder.json`, `_righthand_recorder.json` | Solved hand-pose trajectories (avatar-independent) |
| `output/hand_animation/` | `<avatar>_<song>_<track>_lefthand_animation.json`, `_righthand_animation.json` | Per-frame controller positions (avatar-dependent) |
| `output/string_recorder/` | `<song>_<track>_guitar_string_recorder.json` | Per-frame string vibration influence |
| `output/animation_config/` | `<avatar>_<song>_<track>_animation_config.json` | Absolute paths of the three animation files for the Blender add-on |

### Repository Layout

| Path | Purpose |
| --- | --- |
| `FretDancer.py` | Core pipeline shared by CLI and Gradio |
| `FretDanceOpenSource.py` | CLI entry (`list` / `info` / `generate`) |
| `main.py` | Gradio web UI entry |
| `src/midi/` | MIDI parsing, note simplification, tick→frame conversion |
| `src/guitar/` | Note, string, guitar and harmonic models |
| `src/hand/` | Left/right-hand solvers and per-frame right-hand positioning |
| `src/HandPoseRecorder.py` | Hand-pose recorders, top-N pool, same-frame merging |
| `src/animate/` | Recorder data → per-frame animation JSON |
| `src/utils/` | Paths, avatar data compatibility layer, interpolation/geometry helpers, `lower_octave.py` |
| `src/fret_dance_addon/` | Blender add-on (see its `readme.md` / `one_click_init.md`) |
| `tests/` | Unit tests (12 files) |
| `docs/` | [Architecture](docs/architecture.md) and [Getting Started](docs/getting-started.md) (Chinese: [architecture.zh-CN.md](docs/architecture.zh-CN.md), [getting-started.zh-CN.md](docs/getting-started.zh-CN.md)) |

### About Addon

The content in the `src/fret_dance_addon` folder is a Blender add-on. To use it, compress the entire folder into a zip file, then locate and install this zip file through Blender's add-on installation interface.

The add-on is designed to assist with the initialization setup process for character models. See the addon manual: [src/fret_dance_addon/readme.md](src/fret_dance_addon/readme.md) and the one-click init guide: [src/fret_dance_addon/one_click_init.md](src/fret_dance_addon/one_click_init.md).

### Testing & CI

```bash
uv sync --extra dev
uv run python -m unittest discover -s tests -p "test*.py"
uv run pytest -q
uv run ruff check .
```

CI installs the `ui` and `dev` extras on Python 3.10–3.12 and runs `ruff check .` plus `pytest -q`.

### Note to English Readers:

Due to the extensive documentation content, I recommend viewing my Zhihu Column for complete information.

As the author is not a native English speaker, this README may contain machine-translated text. For better understanding, I suggest English readers:

1. Visit my Zhihu Column
2. Use browser translation plugins for optimal reading experience

The automatic translation from Chinese to English typically provides more accurate results than my direct machine translation here.

---

## Discontinuation Notice

This repository is no longer maintained. If you are interested in the music doll series, please check out the following repositories:

- **Unreal version**: [highmore9501/MusicDoll](https://github.com/highmore9501/MusicDoll)
- **Blender version**: [highmore9501/music_doll_blender](https://github.com/highmore9501/music_doll_blender)

music doll is a series of projects that generate animations from MIDI, and fret dance (guitar) is just one of the instruments it supports.

Please note that the animation generation part of music doll is **not open source**. The two open-source repositories above are only plugins for data exchange with Unreal and Blender software.

For more music doll related videos and finished works, you can visit the author's personal space on Bilibili: [Author's Bilibili Space](https://space.bilibili.com/1954959)
