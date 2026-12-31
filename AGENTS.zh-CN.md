# AGENTS.md — FretDance AI 协作手册

简体中文 | [English](AGENTS.md)

MIDI → 吉他/贝斯演奏动画数据生成器（Python 3.10+，uv 管理）。核心算法：左手按弦熵最小化求解 + 右手拨法搜索，输出 JSON 动画数据，由 Blender 插件导入生成关键帧。**本仓库原作者已停止更新**（继任者：MusicDoll 系列），改动以保持兼容为主，不做大重构。

## 入口文件

| 文件 | 作用 |
| --- | --- |
| `FretDancer.py` | 核心管线库（CLI 与 Gradio 共用） |
| `FretDaner.py` | 旧版拼写兼容入口（重新导出 `FretDancer` 的符号） |
| `FretDanceOpenSource.py` | CLI 入口（argparse，子命令 `list` / `info` / `generate`） |
| `main.py` | Gradio Web UI 入口 |
| `run_gradio.cmd` | Windows 下双击启动 Gradio 的批处理脚本 |
| `fretDancer.ipynb` | 最初的 notebook 版本 |
| `__init__.py`（根目录） | 只是算法思路注释，不是包入口 |

## 常用命令

```bash
uv sync                                          # 安装依赖
uv run FretDanceOpenSource.py list               # 列出角色
uv run FretDanceOpenSource.py info <midi名>      # 查看 MIDI 信息
uv run FretDanceOpenSource.py generate -a <角色> -m <midi名>
uv sync --extra ui                               # 安装 Gradio 依赖后运行界面
uv run main.py                                   # Gradio 界面
uv run python -m unittest discover -s tests -p "test*.py"   # 运行全部测试
uv run pytest -q                                 # 或使用 pytest
uv run ruff check .                              # 静态检查
uv run python src/utils/lower_octave.py <in.mid> [-o <out.mid>]   # MIDI 整体降八度
```

`generate` 默认 FPS=24；Gradio 界面默认 FPS=30。两处默认值不同是有意为之，改其中一处需检查另一处的文档。Gradio 与 CLI 共用 `FretDancer.run_generation_pipeline()`（Gradio 经 `FretDancer.main()` 封装），参数（含禁用横按、启用泛音、随机种子、最高品位等）已对齐。

## 目录约定

- `src/animate` 动画数据生成；`src/guitar` 吉他/弦/音符模型；`src/hand` 左右手求解；`src/midi` MIDI 解析；`src/utils` 工具
- `src/HandPoseRecorder.py` 平铺在 `src/` 根（不在子包内），导入路径为 `src.HandPoseRecorder`
- `src/fret_dance_addon/` 是 Blender 插件（打包为 zip 安装，目标 Blender 4.5），其中的 `readme.md` / `one_click_init.md` 随插件分发，**不要移到 docs/**。用 Blender MCP 实测插件时，先把改动文件复制到已安装目录 `%APPDATA%\Blender Foundation\Blender\4.5\scripts\addons\fret_dance_addon\` 再重载插件，否则测试的是旧代码
- `asset/controller_infos/*.json` 角色配置、`asset/midi/` MIDI 素材：新增文件被 .gitignore 忽略，仓库中仅保留部分已跟踪的示例素材
- `output/` 全部为生成产物，勿手改、勿提交

## 关键规则

1. **角色名后缀决定演奏方式**：`_E` 结尾 = 电吉他（匹克，右手由左手直接推导）；`_B` 结尾 = 贝斯（4 弦，默认定弦 `G1,D1,A1,E2`）；其余 = 古典吉他/指弹。MIDI 谱面必须与角色类型匹配。
2. **弦音高表示**：如 `"e, b, G, D, A, E1"`，从高音弦到低音弦；大小写与数字后缀表示八度，解析见 `FretDancer.py` 的 `parse_string_notes`（底层为 `src/guitar/GuitarString.py` 的 `getKeynoteByValue`）。
3. **依赖以 pyproject.toml 为准**（uv.lock 同步）；`requirements.txt` 是旧版 pinned 清单，仅老用户使用，新增依赖不加进去。
4. 代码注释、日志、CLI 输出均为中文（部分双语），保持风格一致。
5. 输出文件名格式固定为 `{midi名}_{轨道号}_{用途}.json`（动画文件带 `{角色}_` 前缀）；路径常量集中在 `src/utils/paths.py`，输出文件命名与拼接逻辑统一在 `FretDancer.py` 的 `run_generation_pipeline()`（CLI 与 Gradio 共用）。

## 模块地图（实现定位）

| 文件 | 关键类/函数 | 说明 |
| --- | --- | --- |
| `FretDancer.py` | `parse_string_notes`/`parse_tracks`/`parse_fps`/`resolve_midi_path`、`generateLeftHandRecorder`、`update_recorder_pool`、`generateRightHandRecorder`、`update_right_hand_recorder_pool`、`leftHand2ElectronicRightHand`、`run_generation_pipeline`、`main` | 参数解析、左右手搜索循环、产物命名与落盘；`GUITAR_TYPE_OPTIONS` 定义默认吉他/贝斯定弦 |
| `FretDanceOpenSource.py` | `list_avatars`、`cmd_info`、`cmd_generate`、`main` | CLI 子命令；`--octave-down` 为隐藏兼容参数（等价 `--note-offset -12`） |
| `main.py` | `scan_midi_info`、`check_and_exec`、`refresh_asset_files` | Gradio 表单与参数转发；默认 FPS 30 |
| `src/midi/midiToNote.py` | `get_tempo_changes`、`calculate_frame`、`midiToGuitarNotes`、`export_midi_info`、`processedNotes`/`compressNotes`/`simplifyNotes` | 音符解析（`note + note_offset - capo`）、同 tick 合并、tick→帧、>6 音精简（先删八度音再按 seed 随机删） |
| `src/guitar/MusicNote.py` | `KEYNOTES`（`C=48`）、`MusicNote`、`getCurrentKeynotes` | 音名↔MIDI 号；八度命名：0 大写、1 小写、>1 小写加数字、<0 大写加数字 |
| `src/guitar/GuitarString.py` | `DEFAULT_MAX_FRET`、`GuitarString`、`createGuitarStrings`、`getKeynoteByValue` | 弦基音、`0..max_fret` 品有效（默认 22）；字符串音高解析规则（`e`=高八度、`E1`=低八度、`#` 加半音） |
| `src/guitar/Guitar.py` | `Guitar`、`getHarmonicNotes` | `stringDistance=0.85`、`fullString=64.7954`（左手熵几何换算）、`max_fret=22`；泛音位置 5(+24)/7(+19)/12(+12)/4(+28)/9(+28) |
| `src/hand/LeftFinger.py` | `PRESSSTATE`、`FINGERS`、`get_string_indices`、`LeftFinger` | 按弦状态 0~5、手指编号 -1..4；`stringIndices` 记录横按全部触弦，旧记录回退 `stringIndex` |
| `src/hand/LeftHand.py` | `LeftHand.generateNextHands`、`verifyValid`、`calculateDiff`、`reArrangeFingers` | 手型生成（按弦/横按/保留指/休息指）、合法性校验、熵计算（换把抬指 + 手指位移 + 按弦附加） |
| `src/hand/RightHand.py` | `generatePossibleRightHands`、`RightHand`、`calculateRightHandFingers`、`calculateRightPick`、4 套 `*_finger_position_method` | p/i/m/a 拨法枚举与校验（吉他严格递减、贝斯允许同弦）、右手熵、按角色数据格式选择逐帧定位方法 |
| `src/HandPoseRecorder.py` | `HandPoseRecorder.save`、`RightHandRecorder.save`、`HandPoseRecordPool`、`_merge_left_hand_records` | top-N 候选池（`check_insert_index`/`insert_new_hand_pose_recorder`）、同帧和弦合并、记录器 JSON 序列化 |
| `src/animate/animate.py` | `leftHand2Animation`、`animatedLeftHand`、`twiceLerp`/`twiceLerpFingers`/`twiceLerpBarreFingers`/`twiceLerpBarreHand`、`rightHand2Animation`、`ElectronicRightHand2Animation`、`addPitchwheel`、`animated_guitar_string` | 左手插帧（press/action/rest 时序）、锚点双线性插值、右手 ready/played 帧、推弦插入、弦振动 influence |
| `src/utils/utils.py` | `convertNotesToChord`、`convertChordTofingerPositions`、`verifyValidCombination`、`slerp`、`lerp_by_fret`、`getStringTouchPosition` | 和弦位置枚举与指法合法性、四元数球面插值、品格插值、手指运动平面与弦求交 |
| `src/utils/avatar_adapter.py` | `load_avatar_data`、`get_right_hand_format`、`is_legacy_avatar`、`supports_barre` | 角色 JSON 缓存与归一化；格式探测 `new`/`legacy_2025`/`old_ball`/`legacy_2024` |
| `src/utils/paths.py` | 路径常量、`ensure_output_dirs`、`controller_info_path`、`midi_path` | 全部基于仓库根目录的绝对路径 |
| `src/fret_dance_addon/__init__.py` | `FRET_DANCE_OT_*`、`WM_OT_mmd2blender_initialize`、面板 | 插件入口与操作器；`bl_info` 要求 Blender 4.5 |
| `src/fret_dance_addon/base_states.py` | `BaseState`、`export_controller_info`、`import_controller_info`、`transfer_left_hand_state`、`transfer_right_hand_state`、`bind_guitar_objects` | 控制器/记录器命名与创建、Set/Load/导出/导入统一世界坐标、人物信息 JSON、吉他绑定（`matrix_parent_inverse` 保持单位阵） |
| `src/fret_dance_addon/one_click_init.py` | `create_guitar_points`、`validate_guitar_points`、`one_click_initialize`、`right_hand_state_locations`、`record_base_states` | 6 定位点 → `Fret_P0~P3`（1 弦/最低弦 × 1 品/12 品按弦点，取 0.5 品/11.5 品位置）与右手三状态期望位置；详见 `one_click_init.md` |
| `src/fret_dance_addon/mmd2blender.py` | `mmd2blender`、`move_objs_to_bones`、`set_iks` | MMD 骨骼改造：MCH/Tar 骨骼、手臂 IK（链长可配置为 2/3，默认 2）与手指 IK（链长 3）、约束 |
| `src/fret_dance_addon/make_animation.py` | `animate_hand`、`animate_string`、`clear_all_keyframe`、`clear_string_animation` | 写控制器关键帧（位置按世界坐标经 `matrix_world` 换算，旋转写局部四元数；加载前清除控制器旧 action）、形态键 `s{弦}fret{品}` 与 `is_vib`；清理旧关键帧（`Tar*` 只清 Z 位置与形态键） |

## 数据流与中间产物

```
MIDI → notes_map/pitch_wheel_map/messages
     → lefthand_recorder.json（与角色无关；同帧记录合并）
     → lefthand_animation.json（依赖角色控制器数据；含 frame/fingerInfos/pitchwheel）
     → righthand_recorder.json（读左手记录；电吉他直接推导 strings）
     → righthand_animation.json（依赖角色数据；frame/fingerInfos）
     → guitar_string_recorder.json（frame/stringIndex/fret/influence）
     → animation_config.json（三个动画文件绝对路径）
```

字段结构见 [docs/architecture.zh-CN.md](docs/architecture.zh-CN.md) 的"输出文件体系"一节（英文版：[architecture.md](docs/architecture.md)）。

## 关键实现参数与不变量

- **候选池大小**：`HandPoseRecordPool(100)`（左手与右手均 top-100）；无合法按法/拨法时复制上一手型兜底，避免池为空。
- **左手熵**：弦距 `0.85`、弦长 `64.7954`、离板附加 `0.025`；品向位置用 `lerp_by_fret(0, 0.5, fret)` 计算；换把时每个按弦旧指加 `0.025`。
- **左手约束**：低音弦（索引 > 2）普通按弦 ≤ 16 品；品位跨度低把位（<8）≤ 5、高把位 ≤ 6；非零品位不超过 4 个；`verifyValid` 校验手指/品位单调性与跨品限制；品位上限为 `max(max_fret - (4 - fingerIndex) - stringIndex, 16)`，其中 `max_fret` 默认 22，可通过 `--max-fret` / Gradio `max fret` 在 16~30 之间调整。
- **右手熵**：四指位置差 + 重复用指惩罚（`repeat_punish=10`，p 权重减半；其他手指双倍；`preUsedFingers` 再乘 0.5）。
- **右手定位**：`new` 格式 `hand_position = -0.6*avg+3.6`，历史格式 `0.6*avg-0.6`；`avg` 中 p 指权重 3；拨弦幅度新格式 `0.725*|P0-P1|/(max_string+1)`、历史格式 `0.003*6/(max_string+1)`。
- **左手动画时序**：`press_duration = FPS/16`，`elapsed_frame = 3*press_duration`，抬指 `1.2*press_duration`，`press_distance = |P0-P1|/5`；按与下一帧间隔决定插入保持/抬指/预备帧。
- **右手动画时序**：`elapsed_frame = int(FPS/15)`（电吉他为 `FPS/15`）；扫弦（`usedFingers==[]` 或电吉他弦数 > 3）时长翻倍。
- **弦动画**：`elapsed_frame = FPS/8`；`ready(frame-1, 0)` → `start(frame, 0.5)` → `end(min(frame+elapsed, next_frame), 0)`，跨度 > 2 时中点 `influence=1`。
- **推弦**：同 tick 保留最后一条；与手型重合直接写入，否则按 `[current_tick, next_tick)` 插入。
- **可复现性**：`--seed` 同时作用于 `random.Random`（音符精简）、`np.random.default_rng`（左手抖动）与 `np.random.seed`（旧版右手定位）。
- **角色数据格式**：`load_avatar_data` 必须先探测格式再归一化；`supports_barre` 为 False 时自动禁用横按并警告。
- **插件对象协议**：`Fret_P0`=1 弦 1 品按弦点、`Fret_P1`=最低弦 1 品按弦点、`Fret_P2`=1 弦 12 品按弦点、`Fret_P3`=最低弦 12 品按弦点；按弦点位于品格空间内（由 F0/F12 定位点按 0.5 品/11.5 品计算，不在品格丝上）；`HP/TP` 是 IK 极向目标，不参与吉他绑定、已挂角色时不被一键初始化搬动；左手 `P4` 已彻底移除（只存在 `Fret_P0~P3` 与 12 组左手状态组合），`setup_all_objects()` 会清理旧场景残留的 `Fret_P4` / `*_P4_*` 记录器物体。
- **绑定不变量**：`bind_guitar_objects` 先快照全部世界矩阵，父级 `matrix_parent_inverse` 必须为单位阵；已挂在其他控制器下的子控制器跳过（随父级跟随）；独立吉他弦物体 `string{数字}` 存在时也一并绑定到吉他物体；已有动作曲线的 `location`/`rotation_quaternion` 关键帧会按 `新有效父级矩阵^-1 @ 旧有效父级矩阵` 重新换算，避免绑定/解绑后播放时控制器错位。

## 常见改动定位

| 想改什么 | 改哪里 |
| --- | --- |
| CLI 参数/默认值 | `FretDanceOpenSource.py`（CLI）、`main.py`（Gradio，保持两边参数对齐） |
| 输出命名/目录 | `FretDancer.py` 的 `run_generation_pipeline()` + `src/utils/paths.py` |
| 音符解析/合并/精简规则 | `src/midi/midiToNote.py` |
| 音名解析/定弦默认值 | `src/guitar/GuitarString.py`、`FretDancer.GUITAR_TYPE_OPTIONS` |
| 左手按法枚举/合法性/熵 | `src/utils/utils.py`、`src/hand/LeftHand.py` |
| 右手拨法枚举/校验/熵 | `src/hand/RightHand.py`（`generatePossibleRightHands`、`RightHand.calculateDiff`） |
| 右手逐帧定位/兼容旧角色 | `src/hand/RightHand.py` 的 4 套 `*_finger_position_method`、`src/utils/avatar_adapter.py` |
| 左手动画插帧/时序 | `src/animate/animate.py` 的 `leftHand2Animation`、`interpolate_left_hand_frames` |
| 推弦/弦动画 | `src/animate/animate.py` 的 `addPitchwheel`、`animated_guitar_string` |
| 插件面板/操作器 | `src/fret_dance_addon/__init__.py` |
| 一键初始化/定位点几何 | `src/fret_dance_addon/one_click_init.py` + `one_click_init.md` |
| 状态记录器/导入导出/绑定 | `src/fret_dance_addon/base_states.py` |
| MMD 骨骼/IK | `src/fret_dance_addon/mmd2blender.py` |
| 写关键帧/形态键 | `src/fret_dance_addon/make_animation.py` |

## 易错点

- 改动动画时长/插帧常量会影响所有 FPS 的结果；测试 `test_pipeline` 断言同一输入与 seed 两次生成字节一致，改动随机或排序逻辑时先跑测试。
- 插件代码依赖 `bpy`/`mathutils`，仓库外无法 import；不要把它接进核心管线的导入链。`src/utils/utils.py` 对 `mathutils` 有 numpy 回退，但 `src/fret_dance_addon` 没有。
- 不要删除 `FretDaner.py` 或旧函数别名，`test_cli.py` 与老用户脚本依赖它们。
- `asset/` 下的素材被 .gitignore 忽略，测试依赖仓库中已跟踪的示例 `asuka.json`、`Sunburst.mid` 等，新增测试不要假设任意角色/歌曲存在。
- 修改输出字段名或记录器命名时，需要同时检查生成端、`avatar_adapter`、Blender 插件（`base_states.py`/`make_animation.py`）与 `one_click_init.md`。

## 深入文档

| 文档 | 内容 |
| --- | --- |
| [docs/getting-started.zh-CN.md](docs/getting-started.zh-CN.md)（英文版：[getting-started.md](docs/getting-started.md)） | 安装、CLI 全参数、Gradio 用法、输出说明、Blender 插件安装与完整工作流、常见问题 |
| [docs/architecture.zh-CN.md](docs/architecture.zh-CN.md)（英文版：[architecture.md](docs/architecture.md)） | 管线架构、模块职责、核心算法与插值实现、JSON 结构、插件实现、测试与 CI |
| [src/fret_dance_addon/readme.md](src/fret_dance_addon/readme.md) | 插件面板功能说明书 |
| [src/fret_dance_addon/one_click_init.md](src/fret_dance_addon/one_click_init.md) | 一键初始化原理（Fret 锚点插值、12 平均律推导、右手落位） |

<!-- neat-freak: initialized at 2026-10-19 -->
