# 架构说明

简体中文 | [English](architecture.md)

FretDance 的核心思想（见根目录 `__init__.py` 的原始注释）：把 MIDI 音符流转成和弦序列，为每个和弦枚举所有可能的左手按法，用**熵（动作消耗）最小化**在数百个候选"手型轨迹"中保留最优的前 N 条，最终导出整只手逐帧的位置数据，交由 Blender 插件映射到角色骨骼。

## 1. 整体管线

```
MIDI 文件 (asset/midi)
   │  src/midi/midiToNote.py
   │    midiToGuitarNotes() → notes_map（多轨同一 tick 的音符合并去重后得到和弦序列）
   │                          + pitch_wheel_map（推弦）+ messages（原始消息）
   │    get_tempo_changes() / calculate_frame() → tick→帧 换算
   ▼
左手求解 (src/hand + src/guitar + src/utils)
   │  FretDancer.update_recorder_pool()
   │    processedNotes() → compressNotes（八度移入音域）+ simplifyNotes（超过 6 音精简）
   │    convertNotesToChord() → convertChordTofingerPositions() 枚举按法
   │    LeftHand.generateNextHands() 生成新手型并计算熵增量
   │    HandPoseRecordPool(100) 只保留熵最小的前 100 条轨迹
   │  最优轨迹 → output/hand_recorder/*_lefthand_recorder.json
   │  （低 FPS 下同一帧的多条记录在保存时合并为一个和弦手型）
   ▼
右手求解
   ├─ 电吉他（角色 _E）：leftHand2ElectronicRightHand()
   │    直接由左手记录推导被拨弦列表（匹克，无需搜索）
   └─ 古典吉他/贝斯：update_right_hand_recorder_pool()
        generatePossibleRightHands() 枚举 p/i/m/a 分配 → 熵最小化
        → output/hand_recorder/*_righthand_recorder.json
   ▼
动画数据生成 (src/animate/animate.py)
   │  leftHand2Animation() / rightHand2Animation() / ElectronicRightHand2Animation()
   │    读取 asset/controller_infos/<角色>.json 的控制器位置，
   │    把记录器数据插值成逐帧控制器位置（左手用 Fret_P0~P3 四锚点双线性插值，
   │    右手按 Normal_P0/Normal_P3 等状态线性/球面插值）
   │  animated_guitar_string() → 弦振动动画（shape key 影响值）
   │  addPitchwheel() → 推弦关键帧
   ▼
output/hand_animation / string_recorder / animation_config（JSON）
   ▼
Blender 插件 (src/fret_dance_addon)
    读取 animation_config，为控制器批量写入关键帧，为吉他/弦写入形态键关键帧
```

## 2. 模块职责

| 模块 | 职责与关键函数 |
| --- | --- |
| `FretDancer.py` | 核心管线库（CLI 与 Gradio 共用）。`parse_string_notes`/`parse_tracks`/`parse_fps`/`resolve_midi_path` 参数解析；`generateLeftHandRecorder`/`update_recorder_pool` 左手搜索；`generateRightHandRecorder`/`update_right_hand_recorder_pool` 右手搜索；`leftHand2ElectronicRightHand` 电吉他拨弦推导；`run_generation_pipeline` 统一落盘与命名；`main` 为 Gradio 兼容封装 |
| `FretDanceOpenSource.py` | CLI 入口（argparse，子命令 `list` / `info` / `generate`），输出中文提示与产物路径 |
| `main.py` | Gradio Web UI 入口：扫描 MIDI 信息、参数表单、刷新素材列表，调用 `FretDancer.main()` |
| `FretDaner.py` | 旧版拼写兼容入口，重新导出 `FretDancer` 的符号与旧函数名 `generateLeftHandRecoder`/`generateRightHandRecoder` |
| `run_gradio.cmd` | Windows 双击启动脚本，优先 `uv run --extra ui main.py`，回退 `.venv` |
| `src/midi/midiToNote.py` | MIDI 解析：轨道/通道过滤、音符偏移、变调夹、音符→位置映射、tick→帧换算、音符精简、MIDI 信息导出 |
| `src/guitar/` | 领域模型：`MusicNote`（音名↔MIDI 号）、`GuitarString`（定弦与音域）、`Guitar`（弦集合、泛音表）、`GuitarNote` |
| `src/hand/` | 求解核心：`LeftFinger`/`LeftHand`（按弦指型、横按、熵）、`RightHand`（拨指分配、合法性校验、右手逐帧定位） |
| `src/HandPoseRecorder.py` | 轨迹记录器与候选池：熵累计、top-N 剪枝、同帧合并、序列化保存（平铺在 `src/` 根，导入路径 `src.HandPoseRecorder`） |
| `src/animate/animate.py` | 记录器数据 → 逐帧控制器位置 JSON（左手插帧、锚点插值、右手定位、弦动画、推弦合并） |
| `src/utils/utils.py` | 和弦↔指法转换、合法性校验、`slerp`/`lerp_by_fret` 插值、拨弦触弦点求交 |
| `src/utils/avatar_adapter.py` | 角色配置兼容层：加载缓存、旧格式归一化、格式探测、横按数据检测 |
| `src/utils/paths.py` | 所有路径常量（基于仓库根目录的绝对路径）与输出目录创建 |
| `src/utils/lower_octave.py` | 独立小工具：把 MIDI 所有音符降八度另存 |
| `src/utils/tab2Space.py` / `caculateCrossPoint.py` / `make_lip_sync_info.py` | 辅助工具：3 点刚体变换、线面求交、Rhubarb 口型时间轴脚本 |
| `src/fret_dance_addon/` | Blender 插件（独立分发）：控制器初始化、状态 Set/Load、读取动画 JSON 写关键帧。详见插件目录内 `readme.md` / `one_click_init.md` |

## 3. 核心实现细节

### 3.1 MIDI 解析（`src/midi/midiToNote.py`）

- **速度表 `get_tempo_changes()`**：遍历所有轨道的 `set_tempo`，以绝对 tick 记录 `(轨道号, tempo, tick)`，按 `(tick, 轨道号)` 排序；若首个 tempo 事件在 tick > 0，则视为 tick = 0（保证开头有速度可用）；没有任何 tempo 事件时抛出 `ValueError("MIDI没有速度信息")`。
- **tick→帧 `calculate_frame()`**：按速度变化点分段累计
  `seconds += Δtick * tempo / (ticks_per_beat * 1_000_000)`，再 `frames = seconds * FPS`，最终 `int(round(total_frames))`（帧号始终为整数）。
- **音符提取 `midiToGuitarNotes()`**：
  - 校验轨道号范围（越界抛 `ValueError`），支持多轨；`useChannel == -1` 表示不过滤通道；
  - 只统计 `note_on` 且 `velocity > 0` 的音符；音高计算为 `message.note + note_offset - capo_number`（变调夹按整体降调处理）；
  - 同一 tick 的音符合并成一个 `{"notes": [...], "real_tick": tick}`；多轨同 tick 的音符合并后去重排序；
  - `pitchwheel` 记录 `{"pitchwheel": value, "real_tick": tick}`，多轨同 tick 保留最后一条；
  - 非 `note_on` 事件会先冲刷已收集的音符；返回 `(notes_map, pitch_wheel_map, messages)`，三者均按 `real_tick` 排序。
- **MIDI 信息 `export_midi_info()`**：把第 0 轨消息写入 `output/current_midi_info.txt`；按通道统计有效音符数；用最后出现的 `program_change` 在 `MIDI_INSTRUMENTS`（128 个 GM 乐器名）中查乐器名。
- **音符精简 `processedNotes()`**：
  - `compressNotes(notes, min, max)`：把每个音按 ±12 移入 `[min, max]`，去重排序；管线中 `min = 最低弦空弦音`，`max = 最高弦空弦音 + 22`；
  - `simplifyNotes(notes, seed)`：≤ 6 个音直接返回；> 6 个音时先移除与最低音或最高音成八度关系（`(n - lowest) % 12 == 0` 或 `(highest - n) % 12 == 0`）的中间音，仍超出时用独立 `random.Random(seed)` 随机移除中间音，始终保留最低音与最高音。

### 3.2 音名、弦与吉他模型（`src/guitar/`）

- **音名编号 `MusicNote`**：`KEYNOTES` 以 `C = 48`（标准调弦 5 弦 3 品）为基准，`C..B` 为 48..59，`A` 为 45（跨八度循环）。
- **音名命名规则 `getCurrentKeynotes(octave)`**：`octave == 0` 用大写 `C`/`C#`；`octave == 1` 用小写 `c`/`c#`；`octave > 1` 用小写加数字 `c1`（数字为 `octave - 1`）；`octave < 0` 用大写加数字 `C1`（数字为 `-octave`）。
- **音名解析 `getKeynoteByValue()`**（`FretDancer.parse_string_notes` 复用它做校验）：
  - 精确命中 `KEYNOTES`（大写，如 `E`）直接返回；
  - 单个小写字母（如 `e`）为 `KEYNOTES[大写] + 12`；
  - 音名 + 单个数字：小写（`c1`）为 `KEYNOTES + 12*(octave+1)`，大写（`C1`）为 `KEYNOTES - 12*octave`；带 `#` 时额外 `+1`（如 `C#1`）；
  - 非法格式打印提示并返回 `False`。
- **弦模型 `GuitarString`**：`stringIndex` 从 0 开始，0 为最高音弦；`getFretByNote(note, max_fret=22)` 计算 `note - baseNote`，超出 `0..max_fret` 返回 `False`。
- **吉他模型 `Guitar`**：默认 `stringDistance = 0.85`、`fullString = 64.7954`（用于左手熵的几何距离换算）、`max_fret = 22`；`use_harm_note` 控制是否启用泛音；`harm_notes` 为每根弦生成 5 个泛音位置：5 品（+24）、7 品（+19）、12 品（+12）、4 品（+28）、9 品（+28）。
- **默认定弦**（`FretDancer.GUITAR_TYPE_OPTIONS`，从高音弦到低音弦）：吉他 `["e", "b", "G", "D", "A", "E1"]`；贝斯 `["G1", "D1", "A1", "E2"]`。

### 3.3 左手求解

#### 3.3.1 和弦位置枚举（`src/utils/utils.py`）

- `convertNotesToChord(notes, guitar)`：对每个音枚举所有弦上的位置——
  - 普通按弦：`getFretByNote(note, guitar.max_fret)` 得到 `0..max_fret` 品（`max_fret` 默认 22，可通过 `--max-fret` / Gradio `max fret` 设为 16~30；音域上限为最高音弦基音 + `max_fret`）；**索引 > 2 的低音弦普通按弦超过 16 品时不可用**；
  - 启用泛音时额外加入匹配的泛音品位；
  - 对所有音的位置做笛卡尔积，过滤：同一根弦不能出现两个音；非零品位去重后不能超过 4 个（四指按不下）；品位跨度限制为 `minFret < 8 时 max - min ≤ 5`，`minFret ≥ 8 时 max - min ≤ 6`。
- `convertChordTofingerPositions(chord)`：给每个非空弦音分配左手手指 1..4（空弦不分配手指），经 `verifyValidCombination()` 过滤并去重：
  - 手指编号与品位需保持单调（编号小的手指不能按更高的品，反之亦然）；
  - 同一手指按多根弦时品位必须相同；非食指跨弦横按只能按相邻弦；
  - 同一手指的品位差约束：中指/无名指、食指/中指、无名指/小指之间按 `fret - 1 > 前一指 fret` 判非法。

#### 3.3.2 手型生成与熵（`src/hand/LeftFinger.py`、`LeftHand.py`）

- **按弦状态 `PRESSSTATE`**：`Open=0`、`Pressed=1`、`Barre=2`、`Partial_barre_2_strings=3`、`Partial_barre_3_strings=4`、`Keep=5`。
- **手指编号 `FINGERS`**：`Empty=-1`（空弦）、`Thumb=0`、`Index=1`、`Middle=2`、`Ring=3`、`Pinky=4`。
- **左手对象 `LeftHand`**：`maxFingerDistance = 5.73`；`fingerDistanceTofretboard = 0.025`；`handPosition` 取食指所在品（食指品位 ≤ 1 时取 1）；`reArrangeFingers()` 把非拇指且 `fret == 0` 的手指设为 `Open` 并移到 `handPosition + fingerIndex - 1`。
- **`generateNextHands(guitar, fingerPositions)`**：
  1. 遍历指法位置：`finger == -1` 生成空弦指（`Open`）；同一手指按多根弦时记录为横按候选，食指多弦 → `Barre`（`need_barre=True`，且横按弦索引不小于其他已用弦最大值 + 1、并 clamp 到最大弦），小指 2 弦 → `Partial_barre_2_strings`、3 弦 → `Partial_barre_3_strings`，其他多弦 → `Pressed`；`LeftFinger.stringIndices` 保存实际接触的全部弦。
  2. 计算新手位：`newHandPosition = max(1, min(按弦品位) - (min(按弦手指编号) - 1))`，没有按弦音时沿用旧手位。
  3. 未参与演奏的手指：换把时直接进入休息；否则尝试保留（保留前检查与横按、已按位置是否冲突）；食指横按可按条件保留；小指一律 `Open` 不保留。
  4. 休息指：默认弦为已用弦索引的中位点（手位 ≥ 17 时取 0；无已用弦时吉他取 2 弦、贝斯取 1 弦），品位为 `newHandPosition + fingerIndex - 1`。
  5. `verifyValid(all_fingers, max_fret)` 校验：品位上限 `max(max_fret - (4 - fingerIndex) - stringIndex, 16)`（`max_fret` 取自 `guitar.max_fret`）；手位 < 10 时无名指/小指不能跨两品；手指与品位单调性；相邻手指品位差 ≤ 2×手指编号差；`fingerIndex > fret + 1` 非法；同一品上手指弦序约束；最多只能有一处品位差 > 1。
  6. 熵 `calculateDiff()`：换把时每个按弦旧指额外加 `0.025`；每根手指移动距离 `sqrt((Δstring × 0.85)² + ΔfretPosition²)`，其中品向距离 `fullString × |lerp_by_fret(0, 0.5, oldFret) - lerp_by_fret(0, 0.5, newFret)|`；新指处于按下状态再加 `0.025`。
- **候选池 `HandPoseRecordPool`**：管线中 `HandPoseRecordPool(100)`；`check_insert_index` 按累计熵升序插入，超过容量弹出末尾（保留最优 100 条）；若某个和弦后候选池为空，则复制上一轮最后一个手型兜底并打印提示。
- **记录器保存 `HandPoseRecorder.save()`**：跳过初始手型，逐条写入 `real_tick`、`frame`、`leftHand`（每指含 `fingerIndex` 与 `fingerInfo{stringIndex, stringIndices, fret, press}`）、`use_barre`、`hand_position`；按 `frame` 稳定排序后，把同一帧的多条记录用 `_merge_left_hand_records()` 合并为一个和弦手型：空弦条目（`fingerIndex == -1`）按 `fingerInfo` 去重保留；同一手指优先保留按弦状态（`0 < press < 5`），否则采用更晚的记录；`use_barre`/`hand_position`/`real_tick` 取后一条。保存时打印同帧合并统计。

### 3.4 右手求解

- **被拨弦提取**：从左手记录中筛选 `fingerIndex == -1` 或 `0 < press < 5` 的手指，用 `get_string_indices()`（优先 `stringIndices`，旧记录退回 `stringIndex`）展开，去重后按弦索引从高到低排序。
- **拨法枚举 `generatePossibleRightHands()`**（`src/hand/RightHand.py`）：
  - 固定手指集合 `["p", "i", "m", "a"]`；若要拨的弦超过 4 根，直接返回一个空 `usedFingers=[]`、位置 `[5, 4, 3, 2]` 的扫弦组合；
  - 否则递归枚举手指到弦的配对（`finger_string_map_generator` + `rest_finger_string_map_generator`），约束为手指索引递增时弦索引递减（同指可相邻/同弦按规则），未使用的手指也会被分配到某根弦的休息位置。
- **合法性校验 `validateRightHandByFingerPositions()`**：吉他要求 p/i/m/a 位置严格递减（`min_gap = 1`），贝斯允许相邻手指同位置（`min_gap = 0`）；非预检模式下同一根弦不能重复分配给不同手指；双 p 拨弦要求两弦相邻且最小弦索引 ≥ 3。
- **右手熵 `RightHand.calculateDiff()`**：四指位置差绝对值之和；重复用指惩罚 `repeat_punish = 10`——与上一手型重复的 `p` 加 10、其他手指每个加 20；与上上指型（`preUsedFingers`）重复的 `p` 加 5、其他手指每个加 10。
- **右手搜索 `generateRightHandRecorder()`**：对每个合法组合与候选池做笛卡尔积，`RightHand(usedFingers, positions, preUsedFingers=lastHand.usedFingers, isArpeggio=(usedFingers == []))`，累计熵插入 top-100；若结果池为空且有上一轮池，则沿用上一手型兜底。
- **电吉他 `leftHand2ElectronicRightHand()`**：读取左手记录，跳过 `pitchwheel != 0` 的项；收集 `fingerIndex == -1` 或 `0 < press < 5` 的手指所接触的弦，去重升序；没有可拨弦时跳过；输出 `[{"frame": frame, "strings": [...]}]`。

### 3.5 右手逐帧定位（`src/hand/RightHand.py`）

`calculateRightHandFingers()` 根据角色原始数据格式选择 4 套定位方法：

| 格式 | 探测条件 | 方法 | 特点 |
| --- | --- | --- | --- |
| `new` | `RIGHT_HAND_POSITIONS` 含 `Normal_P0_H_R` | `new_finger_position_method` | 读取 `Normal_P0/P3_H_R`、`Normal_P0/P3_HP_R`、`tp0/tp3`、`p0/p3`、`i0/i3` 等、`ROTATIONS` 与 `RIGHT_HAND_LINES` 方向向量 |
| `legacy_2025` | `RIGHT_HAND_LINES.right_hand_normal_p0` 存在 | `legacy_finger_position_method` | 键名 `h0/h3`（方向与新格式相反）、`P4` 后缀表示扫弦结束 |
| `old_ball` | `RIGHT_HAND_POSITIONS` 含 `T_ball` | `old_finger_position_method` | 通过方向球 `T/I/M/R_ball` 与 `string_line_N` 求交 |
| `legacy_2024` | 以上都不满足 | `legacy_2024_finger_position_method` | 直接按弦索引读取 `p0..p5` 等位置；手掌带 `np.random` 的 0.001 随机抖动 |

- **手掌位置权重**：`average_offset = Σ(position × weight) / total_weight`，其中 `p` 指权重为 3、其他为 1；使用 `p` 时总权重为 `len(used) + 3`，否则为 `len(used)`。新格式 `hand_position = -0.6 × average_offset + 3.6`，历史格式 `hand_position = 0.6 × average_offset - 0.6`；`usedFingers == []` 视为扫弦（`isArpeggio`）。
- **新方法细节**：`fingerMoveDistanceWhilePlay = 0.725 × |P0 - P1| / (max_string_index + 1)`；未演奏手指在 rest 位置；p 指沿 `thumb_direction`、i/m/a 沿 `finger_direct` 运动，触弦点由 `getStringTouchPosition()` 求"手指运动平面 × 当前弦直线"的交点；`isAfterPlayed` 决定触弦后停在 `+move*distance` 还是 `-move*distance`；扫弦结束状态读取 `Normal_Pend_*` / `pend` / `iend` 等；拨弦后手掌与未演奏手指额外移动 `0.25 × fingerMoveDistanceWhilePlay`。
- **历史方法拨弦幅度**：`fingerMoveDistanceWhilePlay = 0.003 × 6 / (max_string_index + 1)`（按弦数放大，适配 4 弦贝斯）；旧方法中 p 指幅度乘 1.2。
- **电吉他拨片 `calculateRightPick()`**：新格式在 `arpeggio + 停在低位置` 时读取 `pend`/`Normal_Pend_*`，否则用 `thumb_weight = 1 - stringIndex / (guitar_max_string_index + 1)` 在 `p3`/`p0`（以及手掌、HP、旋转）之间插值，旋转用 `slerp`，拨片位移为 `|p3 - p0| / 20`；旧格式读取 `p{stringIndex}` 或 `p_end` 与 `T_line`，位移固定 `0.009`。
- **右手动画 `rightHand2Animation()`**：`elapsed_frame = int(FPS / 15)`；扫弦（`usedFingers == []`）时长乘 2；每个音符写 ready（`frame`）与 played（`frame + elapsed × multiplier`）两帧；若与下一音符间隔大于 `played_frame + 2 × elapsed`，额外写一帧 `next_frame - 2 × elapsed` 的 ready 回弹帧。输出 `[{"frame", "fingerInfos"}]`。
- **电吉他右手动画 `ElectronicRightHand2Animation()`**：维护 `pick_position` 状态（初值 5.5），空弦列表记录跳过；`len(strings) > 3` 视为扫弦，`len(strings) > 2` 时 `elapsed` 乘 2；根据 `pick_position < min_string` 判断起止弦与是否在低位置，`calculateRightPick()` 生成 ready/played 两帧；若 `next_frame > played_frame + elapsed` 再写一帧 `played_frame + elapsed` 的 played 保持帧；结束时更新 `pick_position`（扫弦停在低位置为 -0.5，否则为 `end_string ± 0.5`）。

### 3.6 左手动画与插帧（`src/animate/animate.py`）

- **时间参数**：`press_duration = FPS / 16`；`elapsed_frame = press_duration × 3`（换姿势时长）；`finger_return_to_rest_frame = press_duration × 1.2`（抬指时长）；`press_distance = |P0 - P1| / 5`（按弦/抬指位移）；`normal` 由 `P0`、`P1`、`P2` 三点叉积归一化得到（指板法线）。
- **`leftHand2Animation()` 主循环**：
  - 逐条读取左手记录，计算当前 `beat` 状态；比较当前与下一手型，若某手指当前在按弦且下一状态换了弦，则加入 `finger_index_set_need_to_change`（换品不抬指，直接滑）；最后一帧把所有仍按弦的手指加入抬指集合；
  - 第一帧前插入 `frame: 0` 的初始状态（`create_init_state()`：所有手指沿 `-normal × press_distance` 抬起，小指 2 倍，手掌加 0.5 倍随机抖动）；
  - 每帧输出 `{"frame", "fingerInfos", "pitchwheel"}`；`interpolate_left_hand_frames()` 根据与下一帧的间隔 `T` 插入中间帧：
    - `T ≥ rest + action + press`：依次插入保持结束帧（`next - press - action - rest`）、rest 抬指帧（`next - press - action`）、下一动作 ready 帧（`next - press`）；
    - `T ≥ action + press`：省略保持帧，插入 rest 与 ready；
    - `T ≥ press`：只插入 ready；
    - 否则不插中间帧并打印提示；
  - 第一动作还会在当前帧前 `action + press` 处插入预备帧（若时间 ≥ 0）；最后一个动作后在 `frame + rest_duration` 插入休息帧；`create_rest_state()` 把需抬指的手指抬高（小指 2 倍），手掌加 0.25 倍随机抖动。
- **单帧左手姿态 `animatedLeftHand()`**：
  - 跳过 `fingerIndex == -1` 的空弦；`Open` 手指按弦序微调（`stringIndex > 2` 减 0.5，否则加 0.5）避免与按弦手指重叠；`Pressed` 且 `pitchwheel != 0` 时按 `pitchwheel / 8192` 沿弦方向偏移（推弦）；
  - 横按（`use_barre` 且 `fingerIndex == 1`）用 `twiceLerpBarreFingers()`，其余用 `twiceLerpFingers()`；`Open` 手指沿 `-normal` 抬起（小指 2 倍）；
  - 手型插值 `twiceLerp()`：`hand_state = 小指弦索引 - 食指弦索引`，`hand_weight = |hand_state| / max_string_index`，`string_weight = 食指弦索引 / max_string_index`；`hand_state == 0` 在 Normal 的 P0/P2 与 P1/P3 插值结果间按弦序线性/球面插值；`> 0` 在 Normal 与 Outer 之间插值；`< 0` 在 Normal 与 Inner 之间插值；旋转数据在加载时由 `avatar_adapter` 统一转为四元数 `[w, x, y, z]`（旧数据的 3 元素 XYZ 欧拉角自动转换），插值统一使用 `slerp`；
  - 横按手部（`H_L`/`HP_L`/`T_L`/`TP_L`/`H_rotation_L`）用 `twiceLerpBarreHand()`，弦权重为 `(stringIndex - 2) / (max_string_index - 2)`；
  - 输出 `fingerInfos` 包含 `I_L`、`M_L`、`R_L`、`P_L`、`H_L`、`HP_L`、`T_L`、`TP_L`、`H_rotation_L`。
- **锚点双线性插值 `twiceLerpFingers()`**：
  - `p_fret_0 = lerp_by_fret(fret, P0, P2)`，`p_fret_1 = lerp_by_fret(fret, P1, P3)`，`p_final = p_fret_0 + (p_fret_1 - p_fret_0) × stringIndex / max_string_index`；
  - `lerp_by_fret(fret, value_1, value_12)`：`t = (2^(-fret/12) - 2^(-1/12)) / (0.5 - 2^(-1/12))`，对 3 维位置做线性插值、对 4 元旋转做 `slerp`；`fret == 1`/`12` 直接返回锚点。
- **角色缺少横按数据**：`supports_barre()` 返回 False 时自动把 `disable_barre = True` 并打印警告，避免读取 `BARRE_LEFT_HAND_POSITIONS` 崩溃。
- **随机抖动与可复现性**：左手动画使用 `np.random.default_rng(seed)`；管线在 `seed` 非空时还会调用 `np.random.seed(seed)` 固定旧版右手定位的全局随机数；音符精简使用独立的 `random.Random(seed)`。

### 3.7 推弦与弦动画

- **`addPitchwheel(left_hand_recorder_file, pitch_wheel_map)`**：先把所有手型记录的 `pitchwheel` 置 0；推弦事件按 `real_tick` 排序并按 tick 去重（同 tick 保留最后一条）；与手型 tick 重合的事件直接写入该手型；落在两个手型之间的按半开区间 `[current_tick, next_tick)` 复制当前手型插入；首个手型之前的事件用首个手型作为基础，最后一个之后用最后一个手型作为基础；结果保持按 tick 有序。
- **`animated_guitar_string()`**：`elapsed_frame = FPS / 8`；跳过 `press == 0` 或 `press == 5` 的非空弦指（空弦 `fingerIndex == -1` 的 `fret` 取 0）；为每根被拨动的弦写入 `ready(frame-1, influence=0)`、`start(frame, influence=0.5)`、`end(min(frame+elapsed, next_frame), influence=0)`；若 `end - frame > 2` 再在中点插入 `influence=1`。输出 `[{"frame", "stringIndex", "fret", "influence"}]`。

### 3.8 输出文件体系（`output/`，均被 `.gitignore` 忽略）

| 目录 | 文件名格式 | 内容 |
| --- | --- | --- |
| `midi_info/` | `<曲名>_<轨道>_notes_map.json` / `_messages.json` | 音符→位置映射原始数据、MIDI 消息 |
| `hand_recorder/` | `<曲名>_<轨道>_lefthand_recorder.json` / `_righthand_recorder.json` | 求解出的最优手型轨迹（与角色无关，只与 MIDI/定弦有关） |
| `hand_animation/` | `<角色>_<曲名>_<轨道>_lefthand_animation.json` / `_righthand_animation.json` | 逐帧控制器位置（与角色绑定） |
| `string_recorder/` | `<曲名>_<轨道>_guitar_string_recorder.json` | 弦振动逐帧数据 |
| `animation_config/` | `<角色>_<曲名>_<轨道>_animation_config.json` | 三个动画文件路径的总配置（绝对路径），供插件"一键生成全部动画" |

多轨道时 `<轨道>` 用下划线连接（如 `1_2`）；另 `export_midi_info()` 会写 `output/current_midi_info.txt`（第 0 轨原始消息）。注意：`hand_recorder` 与角色无关，同一 MIDI 换角色重跑时左手/右手求解会重复计算；`hand_animation` 才是角色相关产物。

各文件的主要字段：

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
  "guitar_string_recorder_file": "<绝对路径>",
  "left_hand_animation_file": "<绝对路径>",
  "right_hand_animation_file": "<绝对路径>"
}
```

### 3.9 角色配置与兼容层（`src/utils/avatar_adapter.py`）

- **加载与缓存**：`load_avatar_data(avatar)` 读取 `asset/controller_infos/<avatar>.json` 并缓存在 `_CACHE`；文件不存在抛 `FileNotFoundError`，空数据抛 `ValueError`。
- **格式探测**（必须在归一化之前进行）：`new`（`RIGHT_HAND_POSITIONS` 含 `Normal_P0_H_R`）→ `legacy_2025`（`RIGHT_HAND_LINES.right_hand_normal_p0` 存在）→ `old_ball`（含 `T_ball`）→ `legacy_2024`。`is_legacy_avatar()` 以 `Normal_P0_H_R`/`Normal_P3_H_R` 均缺失作为"旧版本"标记，仅供 CLI `list` 展示。
- **键名归一化**：
  - 手掌/IK：`h0/h3/h_end` → `Normal_P0/P3/Pend_H_R`；`P0/P3_HP_R` → `Normal_P0/P3_HP_R`；`P0/P3_TP_R` → `tp0/tp3`；`tpend` 回退到 `tp3/tp0`；缺失时发出 `warnings.warn`；
  - 每指状态：`<g>_end` → `<g>end`（`g ∈ {p, i, m, a, ch, h}`）；
  - 辅助线：`H_line`/`I_line`/`R_line`/`T_line`、`string_move_direction`、`guitar_surface` 补齐到 `right_hand_normal_p0/p3`、`right_finger_direct_p0/p3`、`right_thumb_direct_p0/p3`、`T_line`；
  - 旋转：`H_rotation_R.Normal` 缺失 `P3`/`Pend` 时回退到 `P0`。
- **横按可用性 `supports_barre()`**：`BARRE_LEFT_HAND_POSITIONS` 为非空字典且每个位置节点都含 `I_L` 才返回 True。
- **导出的角色 JSON 主要结构**（由插件 `export_controller_info()` 生成）：`NORMAL_LEFT_HAND_POSITIONS`/`OUTER_LEFT_HAND_POSITIONS`/`INNER_LEFT_HAND_POSITIONS`/`BARRE_LEFT_HAND_POSITIONS`（按 `P0~P3` → 控制器名 `H_L/HP_L/T_L/TP_L/I_L/M_L/R_L/P_L` 存放位置）、`LEFT_FINGER_POSITIONS`（`P0~P3`）、`RIGHT_HAND_POSITIONS`（`Normal_P{0,end,3}_H_R/HP_R`、`p/tp/i/m/a/ch` 各状态、`pend`/`iend` 等）、`ROTATIONS`（`H_rotation_L` 的 `Normal/Outer/Inner/Barre`、`H_rotation_R` 的 `Normal`）、`RIGHT_HAND_LINES`（各辅助线 `vector` 与 `location`）。旋转按记录器当前 `rotation_mode` 导出为四元数或欧拉角（消费端按长度 4/3 自动识别，加载时由 `avatar_adapter` 统一转为四元数）。

### 3.10 Blender 插件实现（`src/fret_dance_addon/`）

- **文件分工**：
  - `__init__.py`：`bl_info`（要求 Blender 4.5）、面板与操作器（`fret_dance.*`、`wm.mmd2blender_initialize`），负责调用下方模块；
  - `base_states.py`：`BaseState` 定义控制器/记录器命名、对象创建与集合、`check_objects_status`、Set/Load 传输、人物信息导出/导入、`bind_guitar_objects`；
  - `one_click_init.py`：定位点创建与校验、`Fret_P0~P3` 与右手三状态期望位置计算、基准状态记录、子父子关系配置（详见 `one_click_init.md`）；
  - `mmd2blender.py`：MMD 骨架改造（MCH/Tar 骨骼、IK 与约束）；
  - `make_animation.py`：读取动画 JSON 写入关键帧/形态键，以及清理关键帧；
  - `add_wave.py`、`tools/*.py`：辅助脚本（波浪约束、导出、DAZ 绑定、口型等），不参与主流程。
- **场景集合与对象类型**：`addons` 下分 `Controllers/{Left,Right}_Hand_Controllers` 与 `Recorders/{Left,Right}_Hand_Recorders`、`Recorders/Guidelines`；定位点在 `GuitarPoints`。位置控制器为立方体、旋转控制器为圆锥，位置记录器为空物体球体、旋转记录器为圆锥空物体，辅助线为单箭头；`Fret_P0~P3` 只创建 4 个（左手 `P4` 已彻底移除），`setup_all_objects()` 会清理旧场景残留的 `Fret_P4` / `*_P4_*` 记录器物体。
- **控制器/记录器命名**：左手 `H_L`、`HP_L`、`T_L`、`TP_L`、`I_L`、`M_L`、`R_L`、`P_L`；右手 `H_R`、`HP_R`、`T_R`、`TP_R`、`I_R`、`M_R`、`R_R`、`P_R`（电吉他只创建 `T_R`）；旋转 `H_rotation_L`/`H_rotation_R`。记录器键由 `状态名_位置_控制器名` 小写组成，值为 `状态_位置_控制器名`（如 `Normal_P0_H_R`、`p0`、`tp0`、`i0`、`a0`、`ch0`、`Normal_Pend_HP_R`）；旋转记录器为 `Normal_P3_H_rotation_R`、`Normal_Pend_H_rotation_R`、`Normal_P0_H_rotation_R` 等。
- **Set/Load 传输**：`copy_transfer()` 位置按**世界坐标** `matrix_world.translation` 复制（兼容控制器挂在其他控制器/角色骨骼下的情况），写入记录器前先解锁 `lock_location`/`lock_rotation`；旋转按控制器的**逻辑参考系**读写（`_uses_world_rotation_frame`：无父级或仅因绑定直接挂在吉他物体下 → 世界空间；骨骼父级 `HP_*`、骨架父级 `TP_L` 或挂在 `H_L/H_R` 下的 `H_rotation_*` → 局部空间；记录器统一保存为四元数世界朝向数据，加载时按目标控制器参考系还原），因此绑定前后加载结果一致；加载（`load`）到控制器前会清除目标上的旧 `action`，防止帧变化/界面重绘时动画曲线覆盖加载结果；无效组合（P0/P2 + Inner、P1/P3 + Outer）直接跳过并返回 False。
- **坐标系统一**：位置全程使用世界坐标——Set（`copy_transfer` → `matrix_world`）、导出（`export_controller_info` 读 `obj.matrix_world.translation`）、导入（`import_controller_info` 经 `_set_world_location` 写回）、动画（`insert_values` 通过 `matrix_world` 换算后写 `location`）；旋转数据的逻辑参考系见 `_uses_world_rotation_frame`，导出 `ROTATIONS` 存记录器世界朝向四元数（即控制器逻辑旋转数据，绑定不改变该值），导入经 `_set_world_rotation` 写回记录器世界朝向；动画只给 `H_rotation_L/R` 写旋转，直接写局部 `rotation_quaternion`（3 元素欧拉角按 XYZ 转四元数）；`RIGHT_HAND_LINES` 的 `vector`/`location` 取世界朝向与位置，导入时按父级世界旋转换算回局部四元数。这样控制器/记录器挂在骨骼、吉他或父控制器下都成立。
- **绑定到吉他 `bind_guitar_objects()`**：收集 `GUITAR_CONTROLLER_NAMES`（不含 `HP_*`/`TP_*`，它们挂角色骨骼）、所有 `S*_F*`/`S*_Right` 定位点、全部记录器以及独立吉他弦物体 `string{数字}`（存在时一并绑定）；重新挂父级/解绑时会把物体已有动作曲线的 `location`/`rotation_quaternion` 关键帧换算到新父级空间，保证动画的世界空间运动不因绑定而错位；先快照全部世界矩阵，再逐个挂父级并令 `matrix_parent_inverse` 为单位阵、恢复世界矩阵（重复绑定时会原地修正非单位逆矩阵）；已挂在其他控制器下的子控制器跳过，随父级一起跟随；解绑恢复世界位置。
- **关键帧写入 `make_animation.py`**：`animate_hand()` 逐帧 `frame_set` 并写入 `fingerInfos`——位置按世界坐标写入（经 `matrix_world` 换算为局部后写 `location`），旋转直接写局部 `rotation_quaternion`（`H_rotation_L/R` 相对 `H_L/H_R`，物体切换为 `QUATERNION` 模式，3 元素欧拉角按 XYZ 转四元数）；`animate_string()` 查找名为 `guitar` 或 `bass` 的物体，若存在带形态键的独立 `string{i}` 物体则按分离式处理，否则在吉他本体上处理；形态键名为 `s{stringIndex}fret{fret}`（缺失时回退 `s{stringIndex}fret20`），并可选写入自定义属性 `is_vib`；`clear_string_animation()` 通过正则 `^s(\d+)fret\d+$` 查找带弦形态键的物体并清理（不要求存在 `fret20`）；`clear_all_keyframe()` 对以 `Tar` 开头的物体只清 `location[2]` 与形态键，其余物体清空全部动画数据。
- **MMD 骨骼改造 `mmd2blender.py`**：为 `腕`/`ひじ` 创建 `MCH_腕`/`MCH_ひじ` 并调整父子；为 `親指/人指/中指/薬指/小指`（兼容半角/全角数字）创建 `MCH_` 复制骨骼；创建 `Tar_肩`/`Tar_手首`；`move_objs_to_bones()` 把 `H_*`/`H_rotation_*` 放到 `MCH_ひじ` 尾端、各手指控制器放到 `親指２/人指３/中指３/薬指３/小指３` 尾端，并把 `HP_*`/`TP_*` 骨骼父级到 `Tar_肩`/`Tar_手首`；`set_iks()` 给 `MCH_ひじ` 加手臂 IK（目标 `H_*`、极向 `HP_*`，链长可通过场景属性 `fret_dance_arm_ik_chain_length` 配置为 2（默认）或 3），给 `MCH_親指２` 等加链长 3 的手指 IK；另设置 `LOCKED_TRACK` 与 `COPY_ROTATION` 约束（`手首` 复制 `H_rotation_*`，`手捩` 局部复制 `手首` 的 Y 轴）。

## 4. 设计要点与约束

- **熵最小化搜索**：`HandPoseRecordPool(100)` 表示每一步只保留熵最小的 100 条候选轨迹，是速度/质量的核心权衡；左手/右手轨迹中断（找不到合法按法/拨法）时重复上一手型兜底。
- **左右手解耦**：右手求解读取已落盘的左手记录文件（而非内存传递），因此左手 JSON 是两者的接口。
- **角色差异集中在后缀分支**：`avatar.endswith("_E")` 决定电吉他路径，`_B`/其他走指弹路径，定弦默认值随角色后缀切换；`_B` 同时影响右手合法性校验（允许相邻同弦）。
- **横按数据兼容**：角色配置缺少 `BARRE_LEFT_HAND_POSITIONS`（或其中缺少 `I_L`）时，`leftHand2Animation` 会自动禁用横按并打印警告，避免读取横按数据时崩溃。
- **多版本角色数据兼容**：右手定位按原始键名自动选择 4 套方法；导入时先记录格式再归一化，避免补全键掩盖旧格式；旧格式拨弦幅度按弦数缩放以适配贝斯。
- **动画时长依赖 FPS**：`press_duration`、`elapsed_frame`、抬指、弦振动、右手拨弦时长均按 `FPS` 换算，所以不同 FPS 生成的帧数与中间帧不同；Blender 场景帧率需与生成时一致。
- **可复现性**：`--seed` 同时控制音符精简（`random.Random`）、左手动画抖动（`np.random.default_rng`）和旧版右手定位（`np.random.seed`）。
- **同帧合并**：低 FPS 下不同 tick 可能落在同一帧，保存左手记录时合并为一个和弦手型，避免同帧覆盖/抖动。
- **Blender 插件与生成端只通过 JSON 耦合**：插件不依赖 Python 端代码；控制器命名约定（`Fret_P0~P3`、`H_L`/`HP_L`/`T_R` 等）是两端的隐式协议，详见 [one_click_init.md](../src/fret_dance_addon/one_click_init.md) 的"面板与代码对照"一节。

## 5. 测试与 CI

- `tests/` 下共 12 个测试文件：`testUtils.py`（指法合法性、低音弦品数限制、slerp）、`test_music_note.py`（音名解析与八度命名）、`test_midi.py`（音符精简、帧换算、tempo 边界、多轨合并、velocity=0、降八度工具）、`test_recorder.py`（记录器保存与同帧合并）、`test_pipeline.py`（左右手兜底、横按多弦、无横按自动禁用、生成管线、电吉他右手）、`test_right_hand.py`（拨法枚举与合法性）、`test_animate.py`（推弦边界、结尾抬指）、`test_reproducibility.py`（`--seed` 可复现性）、`test_fps.py`（FPS 解析）、`test_cli.py`（CLI 参数/路径/兼容入口）、`test_avatar_adapter.py`（角色格式探测与缓存）、`test_gradio.py`（Gradio 参数对齐，未安装 `ui` 依赖时自动跳过）。
- CI（`.github/workflows/ci.yml`）在 Python 3.10/3.11/3.12 上安装 `.[ui,dev]` 后执行 `ruff check .` 与 `pytest -q`。
- **已知局限**：测试覆盖仍在完善中；插件相关逻辑（依赖 `bpy`/`mathutils`）没有单元测试，需要在 Blender 中实测；本仓库已停止功能开发，改动以保持兼容为主。
