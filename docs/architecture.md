# Architecture

English | [简体中文](architecture.zh-CN.md)

FretDance's core idea (see the original comments in the root `__init__.py`): turn the MIDI note stream into a chord sequence, enumerate all possible left-hand fingerings for each chord, use **entropy (motion cost) minimization** to keep the best N out of hundreds of candidate "hand-pose trajectories", and finally export per-frame position data for the whole hand, which the Blender add-on maps onto character bones.

## 1. Overall Pipeline

```
MIDI file (asset/midi)
   │  src/midi/midiToNote.py
   │    midiToGuitarNotes() → notes_map (chord sequence after merging/deduplicating
   │                          same-tick notes across tracks)
   │                          + pitch_wheel_map (pitch bends) + messages (raw MIDI messages)
   │    get_tempo_changes() / calculate_frame() → tick→frame conversion
   ▼
Left-hand solving (src/hand + src/guitar + src/utils)
   │  FretDancer.update_recorder_pool()
   │    processedNotes() → compressNotes (shift octaves into range) + simplifyNotes (trim > 6 notes)
   │    convertNotesToChord() → convertChordTofingerPositions() enumerate fingerings
   │    LeftHand.generateNextHands() generate new hand poses and entropy increments
   │    HandPoseRecordPool(100) keeps only the 100 lowest-entropy trajectories
   │  Best trajectory → output/hand_recorder/*_lefthand_recorder.json
   │  (at low FPS, multiple records on the same frame are merged into one chord pose on save)
   ▼
Right-hand solving
   ├─ Electric guitar (avatar suffix _E): leftHand2ElectronicRightHand()
   │    derives the plucked-string list directly from the left-hand records (pick, no search)
   └─ Classical guitar / bass: update_right_hand_recorder_pool()
        generatePossibleRightHands() enumerates p/i/m/a assignments → entropy minimization
        → output/hand_recorder/*_righthand_recorder.json
   ▼
Animation data generation (src/animate/animate.py)
   │  leftHand2Animation() / rightHand2Animation() / ElectronicRightHand2Animation()
   │    reads controller positions from asset/controller_infos/<avatar>.json,
   │    interpolates recorder data into per-frame controller positions
   │    (left hand uses four-anchor bilinear interpolation with Fret_P0~P3,
   │    right hand interpolates Normal_P0/Normal_P3 states linearly/spherically)
   │  animated_guitar_string() → string vibration animation (shape key influence)
   │  addPitchwheel() → pitch-bend keyframes
   ▼
output/hand_animation / string_recorder / animation_config (JSON)
   ▼
Blender add-on (src/fret_dance_addon)
    reads animation_config, batch-inserts keyframes on controllers and
    shape-key keyframes on the guitar/strings
```

## 2. Module Responsibilities

| Module | Responsibilities and key functions |
| --- | --- |
| `FretDancer.py` | Core pipeline library shared by CLI and Gradio. `parse_string_notes`/`parse_tracks`/`parse_fps`/`resolve_midi_path` for argument parsing; `generateLeftHandRecorder`/`update_recorder_pool` for left-hand search; `generateRightHandRecorder`/`update_right_hand_recorder_pool` for right-hand search; `leftHand2ElectronicRightHand` for electric-guitar string derivation; `run_generation_pipeline` for unified output naming/writing; `main` is the Gradio-compatible wrapper |
| `FretDanceOpenSource.py` | CLI entry (argparse, subcommands `list` / `info` / `generate`), prints Chinese prompts and artifact paths |
| `main.py` | Gradio Web UI entry: scans MIDI info, parameter form, refreshes asset lists, calls `FretDancer.main()` |
| `FretDaner.py` | Legacy misspelling-compatible entry: re-exports symbols from `FretDancer` and old function names `generateLeftHandRecoder`/`generateRightHandRecoder` |
| `run_gradio.cmd` | Windows double-click launcher, prefers `uv run --extra ui main.py`, falls back to `.venv` |
| `src/midi/midiToNote.py` | MIDI parsing: track/channel filtering, note offset, capo, note→position mapping, tick→frame conversion, note simplification, MIDI info export |
| `src/guitar/` | Domain models: `MusicNote` (note name ↔ MIDI number), `GuitarString` (tuning and range), `Guitar` (string set, harmonic table), `GuitarNote` |
| `src/hand/` | Solver core: `LeftFinger`/`LeftHand` (fingering, barre, entropy), `RightHand` (finger assignment, validation, per-frame right-hand positioning) |
| `src/HandPoseRecorder.py` | Trajectory recorders and candidate pool: entropy accumulation, top-N pruning, same-frame merging, serialization (flat in `src/` root, import path `src.HandPoseRecorder`) |
| `src/animate/animate.py` | Recorder data → per-frame controller position JSON (left-hand frame interpolation, anchor interpolation, right-hand positioning, string animation, pitch-bend merging) |
| `src/utils/utils.py` | Chord ↔ fingering conversion, validity checks, `slerp`/`lerp_by_fret` interpolation, plucking contact-point intersection |
| `src/utils/avatar_adapter.py` | Avatar data compatibility layer: load cache, legacy-format normalization, format detection, barre-data detection |
| `src/utils/paths.py` | All path constants (absolute paths based on the repository root) and output-directory creation |
| `src/utils/lower_octave.py` | Standalone helper: lower all MIDI notes by one octave and save to a new file |
| `src/utils/tab2Space.py` / `caculateCrossPoint.py` / `make_lip_sync_info.py` | Helper tools: 3-point rigid transform, line-plane intersection, Rhubarb lip-sync timeline script |
| `src/fret_dance_addon/` | Blender add-on (distributed separately): controller initialization, state Set/Load, reading animation JSON to write keyframes. See `readme.md` / `one_click_init.md` in the add-on directory |

## 3. Core Implementation Details

### 3.1 MIDI Parsing (`src/midi/midiToNote.py`)

- **Tempo map `get_tempo_changes()`**: walks `set_tempo` events across all tracks, records `(track index, tempo, tick)` with absolute ticks, sorts by `(tick, track index)`; if the first tempo event is at tick > 0 it is treated as tick = 0 (so there is always a tempo at the start); raises `ValueError("MIDI没有速度信息")` if no tempo event exists.
- **tick→frame `calculate_frame()`**: accumulates piecewise by tempo changes:
  `seconds += Δtick * tempo / (ticks_per_beat * 1_000_000)`, then `frames = seconds * FPS`, finally `int(round(total_frames))` (frame indices are always integers).
- **Note extraction `midiToGuitarNotes()`**:
  - Validates track indices (raises `ValueError` if out of range), supports multiple tracks; `useChannel == -1` disables channel filtering;
  - Only counts `note_on` with `velocity > 0`; pitch is `message.note + note_offset - capo_number` (capo is applied as a global transposition down);
  - Notes on the same tick are merged into one `{"notes": [...], "real_tick": tick}`; notes on the same tick across multiple tracks are merged, deduplicated and sorted;
  - `pitchwheel` events are recorded as `{"pitchwheel": value, "real_tick": tick}`; for multiple tracks on the same tick, the last one wins;
  - Non-`note_on` events flush collected notes first; returns `(notes_map, pitch_wheel_map, messages)`, all sorted by `real_tick`.
- **MIDI info `export_midi_info()`**: writes track-0 messages to `output/current_midi_info.txt`; counts valid notes per channel; looks up the instrument name in `MIDI_INSTRUMENTS` (128 GM instrument names) using the last `program_change`.
- **Note simplification `processedNotes()`**:
  - `compressNotes(notes, min, max)`: shifts each note by ±12 into `[min, max]`, deduplicates and sorts; in the pipeline `min = lowest open string note`, `max = highest open string note + 22`;
  - `simplifyNotes(notes, seed)`: ≤ 6 notes are returned as-is; when > 6 notes, first removes middle notes that are octaves of the lowest or highest note (`(n - lowest) % 12 == 0` or `(highest - n) % 12 == 0`), then if still over the limit randomly removes middle notes using an independent `random.Random(seed)`, always keeping the lowest and highest note.

### 3.2 Note Names, Strings and Guitar Model (`src/guitar/`)

- **Note numbering `MusicNote`**: `KEYNOTES` uses `C = 48` (3rd fret of the 5th string in standard tuning) as the reference; `C..B` map to 48..59, with `A` at 45 (cycling across octaves).
- **Note naming `getCurrentKeynotes(octave)`**: `octave == 0` uses uppercase `C`/`C#`; `octave == 1` uses lowercase `c`/`c#`; `octave > 1` uses lowercase plus digit `c1` (digit is `octave - 1`); `octave < 0` uses uppercase plus digit `C1` (digit is `-octave`).
- **Note parsing `getKeynoteByValue()`** (also used by `FretDancer.parse_string_notes` for validation):
  - Exact match in `KEYNOTES` (uppercase, e.g. `E`) returns directly;
  - Single lowercase letter (e.g. `e`) returns `KEYNOTES[upper] + 12`;
  - Note name + single digit: lowercase (`c1`) returns `KEYNOTES + 12*(octave+1)`, uppercase (`C1`) returns `KEYNOTES - 12*octave`; with `#` an extra `+1` is added (e.g. `C#1`);
  - Invalid format prints a message and returns `False`.
- **String model `GuitarString`**: `stringIndex` starts at 0, where 0 is the highest-pitched string; `getFretByNote(note, max_fret=22)` computes `note - baseNote`, returning `False` if outside `0..max_fret`.
- **Guitar model `Guitar`**: defaults `stringDistance = 0.85`, `fullString = 64.7954` (used for geometric distance in left-hand entropy), `max_fret = 22`; `use_harm_note` enables harmonics; `harm_notes` generates 5 harmonic positions per string: fret 5 (+24), fret 7 (+19), fret 12 (+12), fret 4 (+28), fret 9 (+28).
- **Default tunings** (`FretDancer.GUITAR_TYPE_OPTIONS`, high to low string): guitar `["e", "b", "G", "D", "A", "E1"]`; bass `["G1", "D1", "A1", "E2"]`.

### 3.3 Left-Hand Solver

#### 3.3.1 Chord Position Enumeration (`src/utils/utils.py`)

- `convertNotesToChord(notes, guitar)`: enumerates positions for every note on every string —
  - Normal fretting: `getFretByNote(note, guitar.max_fret)` gives frets `0..max_fret` (`max_fret` defaults to 22 and can be set to 16~30 via `--max-fret` / Gradio `max fret`; the note ceiling is the highest string's base note + `max_fret`); **on lower strings (index > 2), normal fretting above fret 16 is disallowed**;
  - When harmonics are enabled, matching harmonic frets are added;
  - Takes the Cartesian product of all note positions and filters: no two notes on the same string; no more than 4 distinct non-zero frets (four fingers cannot fret more); fret span limit: `max - min ≤ 5 when minFret < 8`, `max - min ≤ 6 when minFret ≥ 8`.
- `convertChordTofingerPositions(chord)`: assigns left-hand fingers 1..4 to every non-open note (open strings get no finger), filters with `verifyValidCombination()` and deduplicates:
  - Finger index and fret must be monotonic (a lower-numbered finger cannot fret a higher fret, and vice versa);
  - A single finger fretting multiple strings must use the same fret; non-index cross-string barre is only allowed on adjacent strings;
  - Same-finger fret gap constraints: between middle/ring, index/middle, and ring/pinky, `fret - 1 > previous finger's fret` is invalid.

#### 3.3.2 Hand Pose Generation and Entropy (`src/hand/LeftFinger.py`, `LeftHand.py`)

- **Press states `PRESSSTATE`**: `Open=0`, `Pressed=1`, `Barre=2`, `Partial_barre_2_strings=3`, `Partial_barre_3_strings=4`, `Keep=5`.
- **Finger indices `FINGERS`**: `Empty=-1` (open string), `Thumb=0`, `Index=1`, `Middle=2`, `Ring=3`, `Pinky=4`.
- **Left-hand object `LeftHand`**: `maxFingerDistance = 5.73`; `fingerDistanceTofretboard = 0.025`; `handPosition` is the index finger's fret (1 if index fret ≤ 1); `reArrangeFingers()` sets non-thumb fingers with `fret == 0` to `Open` and moves them to `handPosition + fingerIndex - 1`.
- **`generateNextHands(guitar, fingerPositions)`**:
  1. Iterates fingering positions: `finger == -1` creates an open-string finger (`Open`); when one finger frets multiple strings it becomes a barre candidate: index on multiple strings → `Barre` (`need_barre=True`, and the barre string index is at least max used string + 1, clamped to the highest string index), pinky on 2 strings → `Partial_barre_2_strings`, on 3 strings → `Partial_barre_3_strings`, other multi-string fingers → `Pressed`; `LeftFinger.stringIndices` stores all strings actually touched.
  2. Computes the new hand position: `newHandPosition = max(1, min(fretted notes) - (min(fretted finger index) - 1))`; keeps the old position if no note is fretted.
  3. Unused fingers: when changing position they go straight to rest; otherwise they try to be kept (checked against conflicts with barre and pressed positions); index-finger barre can be kept conditionally; pinky is never kept and is set to `Open`.
  4. Resting fingers: default string is the median of used string indices (0 when hand position ≥ 17; when no string is used, string 2 for guitar and string 1 for bass), fret is `newHandPosition + fingerIndex - 1`.
  5. `verifyValid(all_fingers, max_fret)` checks: fret upper bound `max(max_fret - (4 - fingerIndex) - stringIndex, 16)` (`max_fret` comes from `guitar.max_fret`); at hand positions < 10, ring/pinky cannot stretch two frets; finger/fret monotonicity; adjacent finger fret gap ≤ 2× finger index gap; `fingerIndex > fret + 1` is invalid; same-fret finger/string ordering constraints; at most one fret gap > 1.
  6. Entropy `calculateDiff()`: changing hand position adds an extra `0.025` for each pressed old finger; each finger's movement distance is `sqrt((Δstring × 0.85)² + ΔfretPosition²)`, where fret distance is `fullString × |lerp_by_fret(0, 0.5, oldFret) - lerp_by_fret(0, 0.5, newFret)|`; a newly pressed finger adds another `0.025`.
- **Candidate pool `HandPoseRecordPool`**: the pipeline uses `HandPoseRecordPool(100)`; `check_insert_index` inserts in ascending cumulative entropy and drops the tail when exceeding capacity (keeping the best 100); if the pool is empty after a chord, it copies the last pose from the previous round as a fallback and prints a notice.
- **Recorder save `HandPoseRecorder.save()`**: skips the initial pose, writes each record with `real_tick`, `frame`, `leftHand` (each finger has `fingerIndex` and `fingerInfo{stringIndex, stringIndices, fret, press}`), `use_barre`, `hand_position`; after a stable sort by `frame`, records on the same frame are merged into one chord pose by `_merge_left_hand_records()`: open-string entries (`fingerIndex == -1`) are kept and deduplicated by `fingerInfo`; for the same finger, a pressed state (`0 < press < 5`) is preferred, otherwise the later record wins; `use_barre`/`hand_position`/`real_tick` come from the later record. Prints same-frame merge statistics on save.

### 3.4 Right-Hand Solver

- **Plucked-string extraction**: from left-hand records, selects fingers with `fingerIndex == -1` or `0 < press < 5`, expands them with `get_string_indices()` (prefers `stringIndices`, falls back to `stringIndex` for old records), deduplicates and sorts string indices from high to low.
- **Finger assignment `generatePossibleRightHands()`** (`src/hand/RightHand.py`):
  - Fixed finger set `["p", "i", "m", "a"]`; if more than 4 strings are to be plucked, directly returns one strumming combination with empty `usedFingers=[]` and positions `[5, 4, 3, 2]`;
  - Otherwise recursively enumerates finger-to-string pairings (`finger_string_map_generator` + `rest_finger_string_map_generator`), constraining that increasing finger index implies decreasing string index (same finger may repeat/be adjacent per rules); unused fingers are also assigned a resting position on some string.
- **Validation `validateRightHandByFingerPositions()`**: guitar requires p/i/m/a positions to be strictly decreasing (`min_gap = 1`); bass allows adjacent fingers on the same position (`min_gap = 0`); in non-prechecked mode, the same string cannot be assigned to different fingers; double-p plucking requires two adjacent strings and the minimum string index ≥ 3.
- **Right-hand entropy `RightHand.calculateDiff()`**: sum of absolute position differences across the four fingers; repeated-finger penalty `repeat_punish = 10` — repeating `p` from the previous pose adds 10, each other repeated finger adds 20; repeating from the pose before last (`preUsedFingers`) adds 5 for `p` and 10 for each other finger.
- **Right-hand search `generateRightHandRecorder()`**: takes the Cartesian product of every valid combination and the candidate pool, builds `RightHand(usedFingers, positions, preUsedFingers=lastHand.usedFingers, isArpeggio=(usedFingers == []))`, inserts into the top-100 pool by cumulative entropy; if the resulting pool is empty and a previous pool exists, reuses the previous pose as a fallback.
- **Electric guitar `leftHand2ElectronicRightHand()`**: reads left-hand records, skips entries with `pitchwheel != 0`; collects strings touched by fingers with `fingerIndex == -1` or `0 < press < 5`, deduplicated in ascending order; skips entries with no pluckable strings; outputs `[{"frame": frame, "strings": [...]}]`.

### 3.5 Per-Frame Right-Hand Positioning (`src/hand/RightHand.py`)

`calculateRightHandFingers()` selects one of 4 positioning methods based on the original avatar data format:

| Format | Detection condition | Method | Characteristics |
| --- | --- | --- | --- |
| `new` | `RIGHT_HAND_POSITIONS` contains `Normal_P0_H_R` | `new_finger_position_method` | Reads `Normal_P0/P3_H_R`, `Normal_P0/P3_HP_R`, `tp0/tp3`, `p0/p3`, `i0/i3`, etc., `ROTATIONS` and `RIGHT_HAND_LINES` direction vectors |
| `legacy_2025` | `RIGHT_HAND_LINES.right_hand_normal_p0` exists | `legacy_finger_position_method` | Key names `h0/h3` (opposite direction to the new format), `P4` suffix for strum end |
| `old_ball` | `RIGHT_HAND_POSITIONS` contains `T_ball` | `old_finger_position_method` | Intersects direction balls `T/I/M/R_ball` with `string_line_N` |
| `legacy_2024` | None of the above | `legacy_2024_finger_position_method` | Reads positions like `p0..p5` directly by string index; adds a 0.001 `np.random` jitter to the palm |

- **Palm position weights**: `average_offset = Σ(position × weight) / total_weight`, where `p` has weight 3 and others 1; total weight is `len(used) + 3` when `p` is used, otherwise `len(used)`. New format: `hand_position = -0.6 × average_offset + 3.6`; legacy format: `hand_position = 0.6 × average_offset - 0.6`; `usedFingers == []` is treated as strumming (`isArpeggio`).
- **New method details**: `fingerMoveDistanceWhilePlay = 0.725 × |P0 - P1| / (max_string_index + 1)`; unused fingers stay at rest positions; `p` moves along `thumb_direction`, `i/m/a` along `finger_direct`, and the contact point is the intersection of the finger-motion plane with the current string line via `getStringTouchPosition()`; `isAfterPlayed` decides whether the finger stops at `+move*distance` or `-move*distance` after contact; the strum-end state reads `Normal_Pend_*` / `pend` / `iend`, etc.; after plucking, the palm and unused fingers shift by an extra `0.25 × fingerMoveDistanceWhilePlay`.
- **Legacy plucking amplitude**: `fingerMoveDistanceWhilePlay = 0.003 × 6 / (max_string_index + 1)` (scaled by string count to fit 4-string bass); in the old method, the `p` finger amplitude is multiplied by 1.2.
- **Electric pick `calculateRightPick()`**: for the new format, when `arpeggio + staying at lower position`, reads `pend`/`Normal_Pend_*`; otherwise interpolates `p3`/`p0` (and palm, HP, rotation) with `thumb_weight = 1 - stringIndex / (guitar_max_string_index + 1)`, rotation uses `slerp`, pick movement is `|p3 - p0| / 20`; the legacy format reads `p{stringIndex}` or `p_end` and `T_line`, with fixed movement `0.009`.
- **Right-hand animation `rightHand2Animation()`**: `elapsed_frame = int(FPS / 15)`; strumming (`usedFingers == []`) doubles the duration; each note writes two frames: ready (`frame`) and played (`frame + elapsed × multiplier`); if the gap to the next note is greater than `played_frame + 2 × elapsed`, an extra ready return frame is written at `next_frame - 2 × elapsed`. Output `[{"frame", "fingerInfos"}]`.
- **Electric right-hand animation `ElectronicRightHand2Animation()`**: maintains a `pick_position` state (initial 5.5); entries with an empty string list are skipped; `len(strings) > 3` is treated as strumming, and `elapsed` is doubled when `len(strings) > 2`; uses `pick_position < min_string` to decide start/end strings and whether it is at the lower position, `calculateRightPick()` generates ready/played frames; if `next_frame > played_frame + elapsed`, writes an extra played hold frame at `played_frame + elapsed`; at the end updates `pick_position` (-0.5 when strumming ends at the lower position, otherwise `end_string ± 0.5`).

### 3.6 Left-Hand Animation and Frame Interpolation (`src/animate/animate.py`)

- **Timing parameters**: `press_duration = FPS / 16`; `elapsed_frame = press_duration × 3` (pose change duration); `finger_return_to_rest_frame = press_duration × 1.2` (finger lift duration); `press_distance = |P0 - P1| / 5` (fretting/lifting displacement); `normal` is the normalized cross product of `P0`, `P1`, `P2` (fretboard normal).
- **`leftHand2Animation()` main loop**:
  - Reads left-hand records one by one and computes the current `beat` state; compares the current and next pose, adding a finger to `finger_index_set_need_to_change` if it is currently pressing and changes string in the next state (changing fret only slides without lifting); on the last frame all still-pressed fingers are added to the lift set;
  - Before the first frame, inserts an initial state at `frame: 0` (`create_init_state()`: lifts all fingers along `-normal × press_distance` (2× for pinky), and adds a 0.5× random jitter to the palm);
  - Outputs `{"frame", "fingerInfos", "pitchwheel"}` per frame; `interpolate_left_hand_frames()` inserts intermediate frames based on the gap `T` to the next frame:
    - `T ≥ rest + action + press`: inserts hold-end frame (`next - press - action - rest`), rest lift frame (`next - press - action`), and next-action ready frame (`next - press`) in order;
    - `T ≥ action + press`: omits the hold frame, inserts rest and ready;
    - `T ≥ press`: inserts ready only;
    - Otherwise inserts no intermediate frame and prints a notice;
  - For the first action, also inserts a ready frame `action + press` before the current frame (if time ≥ 0); after the last action, inserts a rest frame at `frame + rest_duration`; `create_rest_state()` lifts the fingers that need to change (2× for pinky) and adds a 0.25× random jitter to the palm.
- **Single-frame left-hand pose `animatedLeftHand()`**:
  - Skips open-string entries with `fingerIndex == -1`; `Open` fingers are slightly shifted by string order (`stringIndex > 2` subtracts 0.5, otherwise adds 0.5) to avoid overlapping fretting fingers; when `Pressed` and `pitchwheel != 0`, shifts along the string direction by `pitchwheel / 8192` (pitch bend);
  - Barre (`use_barre` and `fingerIndex == 1`) uses `twiceLerpBarreFingers()`, otherwise `twiceLerpFingers()`; `Open` fingers are lifted along `-normal` (2× for pinky);
  - Hand interpolation `twiceLerp()`: `hand_state = pinky string index - index string index`, `hand_weight = |hand_state| / max_string_index`, `string_weight = index string index / max_string_index`; `hand_state == 0` interpolates between the Normal P0/P2 and P1/P3 results by string weight linearly/spherically; `> 0` interpolates between Normal and Outer; `< 0` interpolates between Normal and Inner; rotation data is normalized to quaternions `[w, x, y, z]` by the avatar adapter at load time (legacy 3-element XYZ Euler angles are converted), and interpolation always uses `slerp`;
  - Barre hand parts (`H_L`/`HP_L`/`T_L`/`TP_L`/`H_rotation_L`) use `twiceLerpBarreHand()` with string weight `(stringIndex - 2) / (max_string_index - 2)`;
  - Output `fingerInfos` contains `I_L`, `M_L`, `R_L`, `P_L`, `H_L`, `HP_L`, `T_L`, `TP_L`, `H_rotation_L`.
- **Anchor bilinear interpolation `twiceLerpFingers()`**:
  - `p_fret_0 = lerp_by_fret(fret, P0, P2)`, `p_fret_1 = lerp_by_fret(fret, P1, P3)`, `p_final = p_fret_0 + (p_fret_1 - p_fret_0) × stringIndex / max_string_index`;
  - `lerp_by_fret(fret, value_1, value_12)`: `t = (2^(-fret/12) - 2^(-1/12)) / (0.5 - 2^(-1/12))`, linear interpolation for 3D positions, `slerp` for 4-component rotations; `fret == 1`/`12` returns the anchor directly.
- **Avatar without barre data**: when `supports_barre()` returns False, automatically sets `disable_barre = True` and prints a warning, avoiding crashes when reading `BARRE_LEFT_HAND_POSITIONS`.
- **Random jitter and reproducibility**: left-hand animation uses `np.random.default_rng(seed)`; when `seed` is non-null the pipeline also calls `np.random.seed(seed)` to fix the global RNG used by legacy right-hand positioning; note simplification uses an independent `random.Random(seed)`.

### 3.7 Pitch Wheel and String Animation

- **`addPitchwheel(left_hand_recorder_file, pitch_wheel_map)`**: first sets `pitchwheel` to 0 on all pose records; sorts pitch-bend events by `real_tick` and deduplicates by tick (last one wins); events coinciding with a pose tick are written directly into that pose; events between two poses are inserted as copies of the current pose in the half-open interval `[current_tick, next_tick)`; events before the first pose use the first pose as base, events after the last use the last pose; the result stays sorted by tick.
- **`animated_guitar_string()`**: `elapsed_frame = FPS / 8`; skips non-open fingers with `press == 0` or `press == 5` (open-string `fingerIndex == -1` uses `fret = 0`); for each plucked string writes `ready(frame-1, influence=0)`, `start(frame, influence=0.5)`, `end(min(frame+elapsed, next_frame), influence=0)`; if `end - frame > 2`, inserts `influence=1` at the midpoint. Output `[{"frame", "stringIndex", "fret", "influence"}]`.

### 3.8 Output File System (`output/`, all ignored by `.gitignore`)

| Directory | File name pattern | Contents |
| --- | --- | --- |
| `midi_info/` | `<song>_<track>_notes_map.json` / `_messages.json` | Raw note→position mapping, MIDI messages |
| `hand_recorder/` | `<song>_<track>_lefthand_recorder.json` / `_righthand_recorder.json` | Solved optimal hand-pose trajectories (avatar-independent, only depends on MIDI/tuning) |
| `hand_animation/` | `<avatar>_<song>_<track>_lefthand_animation.json` / `_righthand_animation.json` | Per-frame controller positions (avatar-dependent) |
| `string_recorder/` | `<song>_<track>_guitar_string_recorder.json` | Per-frame string vibration data |
| `animation_config/` | `<avatar>_<song>_<track>_animation_config.json` | Master config with the three animation file paths (absolute), used by the add-on's "generate all animations" |

With multiple tracks, `<track>` is joined by underscores (e.g. `1_2`); `export_midi_info()` also writes `output/current_midi_info.txt` (raw track-0 messages). Note: `hand_recorder` is avatar-independent, so re-running the same MIDI with another avatar recomputes left/right-hand solving; `hand_animation` is the avatar-specific output.

Main fields of each file:

```jsonc
// *_notes_map.json
[{ "notes": [60, 64], "real_tick": 0 }]

// *_lefthand_recorder.json
[{
  "real_tick": 480, "frame": 24,
  "leftHand": [{ "fingerIndex": 1, "fingerInfo": { "stringIndex": 1, "stringIndices": [1], "fret": 3, "press": 1 } }],
  "use_barre": false, "hand_position": 3
}]

// *_righthand_recorder.json
[{ "real_tick": 480, "frame": 24, "rightHand": { "usedFingers": ["p"], "rightFingerPositions": [5, 4, 3, 2] } }]

// *_lefthand_animation.json
[{ "frame": 24, "fingerInfos": { "I_L": [x, y, z], "H_rotation_L": [x, y, z, w] }, "pitchwheel": 0 }]

// *_righthand_animation.json
[{ "frame": 24, "fingerInfos": { "H_R": [x, y, z], "T_R": [x, y, z] } }]

// *_guitar_string_recorder.json
[{ "frame": 23, "stringIndex": 1, "fret": 3, "influence": 0.0 }]

// *_animation_config.json
{
  "guitar_string_recorder_file": "<absolute path>",
  "left_hand_animation_file": "<absolute path>",
  "right_hand_animation_file": "<absolute path>"
}
```

### 3.9 Avatar Configuration and Compatibility Layer (`src/utils/avatar_adapter.py`)

- **Loading and caching**: `load_avatar_data(avatar)` reads `asset/controller_infos/<avatar>.json` and caches it in `_CACHE`; raises `FileNotFoundError` if the file is missing and `ValueError` for empty data.
- **Format detection** (must happen before normalization): `new` (`RIGHT_HAND_POSITIONS` contains `Normal_P0_H_R`) → `legacy_2025` (`RIGHT_HAND_LINES.right_hand_normal_p0` exists) → `old_ball` (`T_ball` present) → `legacy_2024`. `is_legacy_avatar()` marks an avatar as "legacy" when both `Normal_P0_H_R`/`Normal_P3_H_R` are absent; it is only used for CLI `list` display.
- **Key normalization**:
  - Palm/IK: `h0/h3/h_end` → `Normal_P0/P3/Pend_H_R`; `P0/P3_HP_R` → `Normal_P0/P3_HP_R`; `P0/P3_TP_R` → `tp0/tp3`; `tpend` falls back to `tp3/tp0`; emits `warnings.warn` when missing;
  - Per-finger states: `<g>_end` → `<g>end` (`g ∈ {p, i, m, a, ch, h}`);
  - Guidelines: fills `right_hand_normal_p0/p3`, `right_finger_direct_p0/p3`, `right_thumb_direct_p0/p3`, `T_line` from `H_line`/`I_line`/`R_line`/`T_line`, `string_move_direction`, `guitar_surface`;
  - Rotations: when `H_rotation_R.Normal` lacks `P3`/`Pend`, falls back to `P0`.
- **Barre availability `supports_barre()`**: returns True only when `BARRE_LEFT_HAND_POSITIONS` is a non-empty dict and every position node contains `I_L`.
- **Main structure of exported avatar JSON** (generated by the add-on's `export_controller_info()`): `NORMAL_LEFT_HAND_POSITIONS`/`OUTER_LEFT_HAND_POSITIONS`/`INNER_LEFT_HAND_POSITIONS`/`BARRE_LEFT_HAND_POSITIONS` (positions keyed by `P0~P3` → controller name `H_L/HP_L/T_L/TP_L/I_L/M_L/R_L/P_L`), `LEFT_FINGER_POSITIONS` (`P0~P3`), `RIGHT_HAND_POSITIONS` (`Normal_P{0,end,3}_H_R/HP_R`, `p/tp/i/m/a/ch` per state, `pend`/`iend`, etc.), `ROTATIONS` (`H_rotation_L` with `Normal/Outer/Inner/Barre`, `H_rotation_R` with `Normal`), `RIGHT_HAND_LINES` (each guideline's `vector` and `location`). Rotations are exported as quaternion or Euler angles according to the recorder's current `rotation_mode` (consumers auto-detect by length 4/3, and the avatar adapter normalizes them to quaternions on load).

### 3.10 Blender Add-on Implementation (`src/fret_dance_addon/`)

- **File roles**:
  - `__init__.py`: `bl_info` (requires Blender 4.5), panel and operators (`fret_dance.*`, `wm.mmd2blender_initialize`), dispatches to the modules below;
  - `base_states.py`: `BaseState` defines controller/recorder naming, object creation and collections, `check_objects_status`, Set/Load transfer, avatar info export/import, `bind_guitar_objects`;
  - `one_click_init.py`: anchor point creation and validation, computation of `Fret_P0~P3` and right-hand three-state expected positions, base-state recording, sub-parent topology configuration (see `one_click_init.md`);
  - `mmd2blender.py`: MMD armature conversion (MCH/Tar bones, IK and constraints);
  - `make_animation.py`: reads animation JSON to write keyframes/shape keys and clear keyframes;
  - `add_wave.py`, `tools/*.py`: helper scripts (wave constraints, export, DAZ rigging, lip sync, etc.), not part of the main flow.
- **Scene collections and object types**: under `addons` there are `Controllers/{Left,Right}_Hand_Controllers` and `Recorders/{Left,Right}_Hand_Recorders`, `Recorders/Guidelines`; anchor points live in `GuitarPoints`. Position controllers are cubes, rotation controllers are cones; position recorders are sphere empties, rotation recorders are cone empties, guidelines are single arrows; only 4 `Fret_P0~P3` are created (left-hand `P4` is fully removed), and `setup_all_objects()` deletes any legacy `Fret_P4` / `*_P4_*` recorder objects.
- **Controller/recorder naming**: left hand `H_L`, `HP_L`, `T_L`, `TP_L`, `I_L`, `M_L`, `R_L`, `P_L`; right hand `H_R`, `HP_R`, `T_R`, `TP_R`, `I_R`, `M_R`, `R_R`, `P_R` (electric guitar only creates `T_R`); rotations `H_rotation_L`/`H_rotation_R`. Recorder keys are lowercase `state_position_controller`, values are `State_Position_Controller` (e.g. `Normal_P0_H_R`, `p0`, `tp0`, `i0`, `a0`, `ch0`, `Normal_Pend_HP_R`); rotation recorders include `Normal_P3_H_rotation_R`, `Normal_Pend_H_rotation_R`, `Normal_P0_H_rotation_R`, etc.
- **Set/Load transfer**: `copy_transfer()` copies locations by **world coordinates** `matrix_world.translation` (compatible with controllers parented under other controllers or character bones), unlocking `lock_location`/`lock_rotation` before writing to recorders; rotations are read/written in each controller's **logical rotation frame** (`_uses_world_rotation_frame`: no parent or directly parented to the guitar via binding → world space; bone-parented `HP_*`, armature-parented `TP_L`, or `H_rotation_*` under `H_L/H_R` → local space; recorders store the data as a world-orientation quaternion and loading restores it in the target controller's frame), so loading gives the same result before and after binding; loading onto controllers first removes their old `action` so animation curves cannot override the loaded pose on frame changes/redraws; invalid combinations (P0/P2 + Inner, P1/P3 + Outer) are skipped and return False.
- **Unified coordinate system**: positions use world coordinates consistently across Set (`copy_transfer` via `matrix_world`), export (`export_controller_info` reads `obj.matrix_world.translation`), import (`import_controller_info` writes via `_set_world_location`) and animation (`insert_values` converts world positions to local before keying `location`); rotation data follows the logical frame above — `ROTATIONS` export stores the recorders' world-orientation quaternions (i.e. the controller logical rotation data, unchanged by binding), import writes that world orientation back via `_set_world_rotation`, and animation only keys `H_rotation_L/R` directly as local `rotation_quaternion` (3-element Euler angles converted as XYZ); `RIGHT_HAND_LINES` `vector`/`location` also use world orientation/position, and import converts the world rotation back to a local quaternion using the parent's world rotation. This holds regardless of whether controllers/recorders are parented to bones, the guitar, or parent controllers.
- **Binding to guitar `bind_guitar_objects()`**: collects `GUITAR_CONTROLLER_NAMES` (excluding `HP_*`/`TP_*`, which are parented to character bones), all `S*_F*`/`S*_Right` anchor points, all recorders and separate guitar string objects `string{digits}` (bound when present); when re-parenting/unbinding, existing `location`/`rotation_quaternion` action curves are converted into the new parent space so world-space motion is preserved; snapshots all world matrices first, then parents each object with an identity `matrix_parent_inverse` and restores its world matrix (non-identity inverse matrices from old bindings are fixed in place); sub-controllers already parented under other controllers are skipped and follow their parents; unbinding restores world positions.
- **Keyframe writing `make_animation.py`**: `animate_hand()` calls `frame_set` per frame and writes `fingerInfos` — positions are given in world coordinates and converted through `matrix_world` before keying `location`, rotations are written directly as local `rotation_quaternion` (`H_rotation_L/R` relative to `H_L/H_R`, the object is switched to `QUATERNION` mode, and 3-element Euler angles are converted as XYZ); `animate_string()` looks up an object named `guitar` or `bass`, handling separate `string{i}` objects with shape keys in separate mode, otherwise working on the guitar object itself; shape keys are named `s{stringIndex}fret{fret}` (fallback `s{stringIndex}fret20`), and an optional custom property `is_vib` is written; `clear_string_animation()` finds objects with string shape keys via the regex `^s(\d+)fret\d+$` and cleans them (no `fret20` key required); `clear_all_keyframe()` only clears `location[2]` and shape keys for objects whose names start with `Tar`, and clears all animation data for other objects.
- **MMD armature conversion `mmd2blender.py`**: creates `MCH_腕`/`MCH_ひじ` for `腕`/`ひじ` and adjusts parenting; creates `MCH_` copy bones for `親指/人指/中指/薬指/小指` (supporting half-width/full-width digits); creates `Tar_肩`/`Tar_手首`; `move_objs_to_bones()` places `H_*`/`H_rotation_*` at the tail of `MCH_ひじ` and finger controllers at the tails of `親指２/人指３/中指３/薬指３/小指３`, and bone-parents `HP_*`/`TP_*` to `Tar_肩`/`Tar_手首`; `set_iks()` adds an arm IK on `MCH_ひじ` (target `H_*`, pole `HP_*`, chain length configurable via scene property `fret_dance_arm_ik_chain_length` as 2 (default) or 3) and finger IK with chain length 3 on `MCH_親指２` etc.; it also sets `LOCKED_TRACK` and `COPY_ROTATION` constraints (`手首` copies `H_rotation_*`, `手捩` locally copies the Y axis of `手首`).

## 4. Design Points and Constraints

- **Entropy-minimizing search**: `HandPoseRecordPool(100)` keeps only the 100 lowest-entropy candidate trajectories at each step, the core speed/quality trade-off; when the left/right hand trajectory breaks (no valid fingering/plucking), the previous pose is repeated as a fallback.
- **Decoupled hands**: right-hand solving reads the left-hand recorder file from disk (not passed in memory), so the left-hand JSON is the interface between the two.
- **Avatar differences concentrated in suffix branches**: `avatar.endswith("_E")` selects the electric-guitar path; `_B`/others use the fingerstyle path; default tunings switch with the avatar suffix; `_B` also affects right-hand validation (allowing adjacent fingers on the same string).
- **Barre data compatibility**: when avatar data lacks `BARRE_LEFT_HAND_POSITIONS` (or lacks `I_L` in it), `leftHand2Animation` automatically disables barre and prints a warning instead of crashing.
- **Multi-version avatar data compatibility**: right-hand positioning picks one of 4 methods from the original key names; format is recorded before normalization so filled-in keys do not mask legacy layouts; legacy plucking amplitude scales with string count to support bass.
- **Animation duration depends on FPS**: `press_duration`, `elapsed_frame`, finger lift, string vibration and right-hand plucking durations are all converted from `FPS`, so different FPS values produce different frame counts and intermediate frames; the Blender scene frame rate must match the generation FPS.
- **Reproducibility**: `--seed` controls note simplification (`random.Random`), left-hand animation jitter (`np.random.default_rng`) and legacy right-hand positioning (`np.random.seed`).
- **Same-frame merging**: at low FPS different ticks may land on the same frame; left-hand records are merged into one chord pose on save to avoid same-frame overwrites/jitter.
- **Blender add-on and generator communicate only through JSON**: the add-on does not depend on Python-side code; controller naming conventions (`Fret_P0~P3`, `H_L`/`HP_L`/`T_R`, etc.) are the implicit protocol between both sides. See the "面板与代码对照" section of [one_click_init.md](../src/fret_dance_addon/one_click_init.md) for details.

## 5. Tests and CI

- There are 12 test files under `tests/`: `testUtils.py` (fingering validity, low-string fret limit, slerp), `test_music_note.py` (note parsing and octave naming), `test_midi.py` (note simplification, frame conversion, tempo boundaries, multi-track merging, velocity=0, lower-octave tool), `test_recorder.py` (recorder save and same-frame merging), `test_pipeline.py` (left/right-hand fallback, barre multi-string, auto-disable barre without barre data, generation pipeline, electric right hand), `test_right_hand.py` (plucking enumeration and validity), `test_animate.py` (pitch-bend boundaries, final finger lift), `test_reproducibility.py` (`--seed` reproducibility), `test_fps.py` (FPS parsing), `test_cli.py` (CLI arguments/paths/compat entry), `test_avatar_adapter.py` (avatar format detection and cache), `test_gradio.py` (Gradio argument alignment, auto-skipped without `ui` extra).
- CI (`.github/workflows/ci.yml`) installs `.[ui,dev]` on Python 3.10/3.11/3.12 and runs `ruff check .` and `pytest -q`.
- **Known limitations**: test coverage is still being improved; add-on logic (depends on `bpy`/`mathutils`) has no unit tests and must be tested in Blender; this repository is no longer actively developed, so changes focus on compatibility.
