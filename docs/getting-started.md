# Getting Started

English | [简体中文](getting-started.zh-CN.md)

FretDance converts MIDI files into guitar/bass performance animation data (JSON), which the Blender add-on then imports to generate keyframe animations. Full workflow: **prepare assets → generate data with the CLI → import into the Blender add-on**.

## 1. Environment Setup

- Python 3.10+ (recommended to manage dependencies with [uv](https://docs.astral.sh/uv/))
- Blender 4.5+ (only needed when importing animation data)

```bash
uv sync    # install dependencies from pyproject.toml
```

The Gradio web UI needs the extra `ui` dependency: `uv sync --extra ui`; running tests and static checks needs the `dev` dependency: `uv sync --extra dev`.

Users without uv can use `pip install -r requirements.txt` (an old pinned list that is not kept up to date; the method above is recommended).

## 2. Preparing Assets

| Asset | Location | Notes |
| --- | --- | --- |
| MIDI file | `asset/midi/*.mid` | Directory is ignored by .gitignore; bring your own |
| Avatar config | `asset/controller_infos/<avatar name>.json` | Exported from Blender via the add-on's "Export Controller Info"; also ignored |

The avatar name suffix determines the playing style:

- `<name>_E` — electric guitar (pick playing); pair with an electric-guitar MIDI
- `<name>_B` — bass (4-string fingerstyle)
- Anything else — classical guitar / fingerstyle (6 strings)

Run `uv run FretDanceOpenSource.py list` to see the available avatars and their types (legacy avatars are marked "旧版本"; the program automatically selects the matching calculation method).

### Repository Layout

| Path | Contents |
| --- | --- |
| `FretDancer.py` | Core generation pipeline (shared by CLI and Gradio) |
| `FretDanceOpenSource.py` / `main.py` | CLI / Gradio entries |
| `src/midi/` | MIDI parsing and tick→frame conversion |
| `src/guitar/` | Note, string, guitar and harmonic models |
| `src/hand/` | Left/right-hand solving and per-frame right-hand positioning |
| `src/HandPoseRecorder.py` | Hand-pose recorders and candidate pool (top-N pruning, same-frame merging) |
| `src/animate/` | Recorder data → per-frame animation data |
| `src/utils/` | Paths, avatar data compatibility layer, interpolation and geometry helpers, lower-octave script |
| `src/fret_dance_addon/` | Blender add-on (with `readme.md` / `one_click_init.md`) |
| `tests/` | Unit tests (12 files) |
| `docs/` | Architecture and usage docs (this directory) |
| `output/` | All generated artifacts (ignored by .gitignore) |

## 3. Generating Animation Data (CLI)

```bash
# Inspect a MIDI file's tracks, instruments and tempo changes
uv run FretDanceOpenSource.py info lemon

# Generate animation data (avatar asuka, MIDI lemon; lemon's notes are on track 1)
uv run FretDanceOpenSource.py generate -a asuka -m lemon -t 1
```

The full `generate` flow: parse arguments → read MIDI (filter by track/channel, apply `--note-offset` and `--capo`, merge same-tick notes and pitch bends) → left-hand entropy-minimizing solve (top-100 candidate trajectories) → left-hand animation (interpolation by `Fret_P0~P3` anchors + frame insertion) → right-hand solve / electric-guitar pick derivation and right-hand animation → string vibration animation → write `animation_config`. See [architecture.md](architecture.md#3-core-implementation-details) for details.

### All `generate` Options

| Option | Default | Description |
| --- | --- | --- |
| `-a, --avatar` | required | Avatar name (json file name under `asset/controller_infos`, without extension) |
| `-m, --midi` | required | MIDI path, or a file name under `asset/midi` (`.mid` can be omitted) |
| `-t, --tracks` | `0` | MIDI track indices to use, comma-separated for multiple tracks (e.g. `0,1`) |
| `-c, --channel` | `-1` | MIDI channel number; `-1` accepts all channels |
| `--fps` | `24` | Frame rate in Blender; decimals supported (e.g. `23.976`) |
| `-s, --string-notes` | auto by avatar suffix | Custom string pitches, high to low, e.g. `"e, b, G, D, A, E1"`; bass default `"G1, D1, A1, E2"` |
| `--capo` | `0` | Fret position of the capo in the original song (subtracts that many semitones from all notes) |
| `--note-offset` | `0` | Semitone offset applied to all MIDI notes (`-12` = one octave down; positive/negative integers supported) |
| `--disable-barre` | off | Disable barre chords |
| `--use-harm-note` | off | Enable harmonic notes (frets 5/7/12/4/9 harmonic positions) |
| `--max-fret` | `22` | Highest playable fret when generating motion, 16~30 (also adjustable via Gradio `max fret`) |
| `--seed` | none | Random seed (integer) making note simplification, left-hand animation jitter and legacy right-hand positioning reproducible |

> Compatibility note: `--octave-down` is a hidden legacy option equivalent to `--note-offset -12`. Output file names are `{midi name}_{track number}_{purpose}.json` (multiple tracks joined by underscores, e.g. `lemon_1_2_…`); animation files additionally have an `{avatar}_` prefix.

### Outputs

Generated data is written under the repository root's `output/`, split into five subdirectories:

- `output/midi_info/`: note mapping `_notes_map.json` and MIDI messages `_messages.json`; `info` or `generate` also writes track-0 raw messages to `output/current_midi_info.txt`.
- `output/hand_recorder/`: optimal left/right hand-pose trajectories `_lefthand_recorder.json` / `_righthand_recorder.json` (avatar-independent).
- `output/hand_animation/`: per-frame controller positions `{avatar}_…_lefthand_animation.json` / `_righthand_animation.json`.
- `output/string_recorder/`: string vibration data `…_guitar_string_recorder.json`.
- `output/animation_config/`: master config `{avatar}_…_animation_config.json` containing absolute paths of the three animation files.

The `output/animation_config/<avatar>_<song>_<track>_animation_config.json` printed at the end is the master config for the Blender add-on. See the "Output File System" section of [architecture.md](architecture.md) for the JSON field structures.

## 4. Gradio Web UI (Optional)

```bash
uv sync --extra ui
uv run main.py
```

On Windows you can also double-click `run_gradio.cmd` in the repository root; it changes to the repository root and prefers launching via `uv run --extra ui main.py` (falling back to `.venv\Scripts\python.exe` if uv is unavailable).

The local page opens in your browser automatically and matches CLI features: scan MIDI info, choose avatar/track/channel/string notes, note offset/capo/seed, disable barre, enable harmonics, submit generation. Guitar type defaults to `auto`, which selects by avatar suffix (`_B` = bass, others = guitar), and can also be set manually or overridden by custom string notes. If you add assets while it is running, click "refresh assets 刷新 MIDI 和角色列表" to refresh the dropdowns while keeping the current selections. Note that the UI default FPS is **30** (CLI default 24).

## 5. Importing into Blender

1. Package the add-on: compress the entire `src/fret_dance_addon` folder into a zip file
2. In Blender, go to `Edit > Preferences > Add-ons > Install`, choose the zip and enable **FretDance Controller Setup**
3. Open the **FretDance** tab in the 3D View sidebar:
   - In the "初始化" (Initialize) section, choose the instrument type → click "创建吉他定位点" (Create Guitar Points) to create 6 anchor points (`S1_F0`, `S1_F12`, `S6_F0`, `S6_F12` plus right-hand anchors `S1_Right`, `S6_Right`; bass uses `S4_*`) and place them at the corresponding positions on the guitar model
   - Select the guitar (or bass) object in the scene and click "绑定到吉他物体" (Bind to Guitar Object) so anchors/controllers/recorders/separate strings follow the guitar when it moves (click "解绑吉他物体" to unbind; binding preserves world positions)
   - Click "一键初始化" (One-Click Init) to create controllers and recorders and place them automatically (see [one_click_init.md](../src/fret_dance_addon/one_click_init.md) for details)
   - MMD models: select the armature and click "初始化mmd骨骼" (Init MMD Bones) to bind fingers and arm pivots, then click "一键初始化" again to record base states (arm/thumb IK poles `HP_R`/`TP_R` already attached to the character keep their positions and are only recorded)
4. In the "生成动画" (Generate Animation) section: click "选择动画文件" (Select Animation File) and choose the `animation_config` JSON from step 3, then generate left-hand/right-hand/string animations separately or click "一键生成全部动画" (Generate All Animations) (existing keyframes in the corresponding collections are cleared before generation)

See the add-on manual [src/fret_dance_addon/readme.md](../src/fret_dance_addon/readme.md) for panel features, and [one_click_init.md](../src/fret_dance_addon/one_click_init.md#面板与代码对照) for the panel-to-code mapping.

### Add-on Panel Buttons and Operators

| Panel button | Operator | Purpose |
| --- | --- | --- |
| 设置控制与记录器 (Setup Controllers & Recorders) | `fret_dance.setup_objects` | Create all controllers and recorders for the current instrument type (reuses existing objects) |
| 检查状态 (Check Status) | `fret_dance.check_status` | Print an existing/missing object report to the system console |
| 创建吉他定位点 (Create Guitar Points) | `fret_dance.create_guitar_points` | Create 6 anchor empty objects (in the `GuitarPoints` collection) |
| 一键初始化 (One-Click Init) | `fret_dance.one_click_init` | Place `Fret_P0~P3` and the three right-hand state recorders; optionally record base states |
| 绑定/解绑吉他物体 (Bind/Unbind Guitar Object) | `fret_dance.bind_guitar` / `fret_dance.unbind_guitar` | Make anchors/controllers/recorders follow the guitar object |
| 初始化mmd骨骼 (Init MMD Bones) | `wm.mmd2blender_initialize` | Create MCH/Tar bones, IK and constraints |
| Set / Load | `fret_dance.set_state` / `fret_dance.load_state` | Controllers → recorders / recorders → controllers |
| 导入 / 导出 (Import / Export) | `fret_dance.import_info` / `fret_dance.export_info` | Import/export controller-info JSON |
| 生成动画 (Generate Animation) | `fret_dance.generate_*_animation` | Read the animation config and write keyframes/shape keys |

## 6. FAQ

- **Avatar not found**: there is no matching json under `asset/controller_infos/`. Export controller info for the model from Blender with the add-on first.
- **MIDI not found**: make sure the file is under `asset/midi/` or pass the full path.
- **"Selected track has no notes" error**: the error lists all track names and note counts; use `-t` to select a track with notes (sample MIDI files in the repository usually have notes on track 1, i.e. `-t 1`).
- **One-Click Init reports missing anchors**: the scene lacks the 6 anchors or they are misplaced. Click "创建吉他定位点", place them properly and retry; the missing list is shown in the report.
- **"No valid fingering/plucking"**: the MIDI exceeds the instrument range or is too dense; check that the avatar type matches the score, and whether `--note-offset -12` or custom `-s` string notes are needed.
- **FPS note**: generating the same song with two different FPS values yields different frame counts; the Blender scene frame rate must match the generation FPS.
- **Avatar has no barre data**: barre is automatically disabled with a warning; no need to pass `--disable-barre` manually.
- **Need to lower an asset by an octave**: use the bundled script `uv run python src/utils/lower_octave.py <input.mid> [-o <output.mid>]` (defaults to `<input name>_lowered.mid`), or pass `--note-offset -12` during generation.

## 7. Running Tests and Static Checks

```bash
uv run python -m unittest discover -s tests -p "test*.py"   # standard-library unittest
uv run pytest -q                                           # or use pytest
uv run ruff check .                                        # code style check
```

Test coverage includes left-hand fingering validity, barre multi-string plucking, MIDI parsing and frame conversion (multi-track same-tick merging, tempo boundaries, velocity=0), pitch-bend boundaries and final finger lift, right-hand plucking, `--seed` reproducibility, CLI paths and arguments, the shared generation pipeline, recorder same-frame merging, note-name parsing, avatar data compatibility and FPS parsing, and Gradio argument alignment (12 test files in total; Gradio tests are skipped automatically when the `ui` extra is not installed). CI installs the `ui` and `dev` extras and runs `ruff check .` and `pytest -q`.
