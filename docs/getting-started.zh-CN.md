# 快速开始 / Getting Started

简体中文 | [English](getting-started.md)

FretDance 把 MIDI 文件转换成吉他/贝斯演奏动画数据（JSON），再由 Blender 插件导入生成关键帧动画。完整流程：**准备素材 → CLI 生成数据 → Blender 插件导入生成动画**。

## 1. 环境准备

- Python 3.10+（推荐用 [uv](https://docs.astral.sh/uv/) 管理依赖）
- Blender 4.5+（仅导入动画数据时需要）

```bash
uv sync    # 按 pyproject.toml 安装依赖
```

使用 Gradio 网页界面需额外安装 `ui` 依赖：`uv sync --extra ui`；运行测试和静态检查需 `dev` 依赖：`uv sync --extra dev`。

不使用 uv 的老用户可用 `pip install -r requirements.txt`（旧版 pinned 清单，更新不及时，推荐上面的方式）。

## 2. 素材准备

| 素材 | 位置 | 说明 |
| --- | --- | --- |
| MIDI 文件 | `asset/midi/*.mid` | 目录被 .gitignore 忽略，需自备 |
| 角色配置 | `asset/controller_infos/<角色名>.json` | 由 Blender 插件"导出人物信息"生成，同样被忽略 |

角色名后缀决定演奏方式：

- `<名>_E` — 电吉他（匹克演奏），需搭配电吉他谱面的 MIDI
- `<名>_B` — 贝斯（4 弦指弹）
- 其余 — 古典吉他/指弹（6 弦）

用 `uv run FretDanceOpenSource.py list` 可查看当前可用的角色及类型（旧版角色会带"旧版本"标记，程序会自动选择对应版本的计算方法）。

### 仓库目录速览

| 路径 | 内容 |
| --- | --- |
| `FretDancer.py` | 核心生成管线（CLI 与 Gradio 共用） |
| `FretDanceOpenSource.py` / `main.py` | CLI / Gradio 入口 |
| `src/midi/` | MIDI 解析与 tick→帧换算 |
| `src/guitar/` | 音名、弦、吉他、泛音模型 |
| `src/hand/` | 左右手求解与右手逐帧定位 |
| `src/HandPoseRecorder.py` | 手型记录器与候选池（top-N 剪枝、同帧合并） |
| `src/animate/` | 记录器数据→逐帧动画数据 |
| `src/utils/` | 路径、角色数据兼容层、插值与几何工具、降八度脚本 |
| `src/fret_dance_addon/` | Blender 插件（含 `readme.md` / `one_click_init.md`） |
| `tests/` | 单元测试（12 个文件） |
| `docs/` | 架构与使用文档（本目录） |
| `output/` | 全部生成产物（被 .gitignore 忽略） |

## 3. 生成动画数据（CLI）

```bash
# 查看 MIDI 文件的轨道、乐器、速度变化
uv run FretDanceOpenSource.py info lemon

# 生成动画数据（角色 asuka，MIDI lemon；lemon 的音符在第 1 轨）
uv run FretDanceOpenSource.py generate -a asuka -m lemon -t 1
```

`generate` 的完整流程：解析参数 → 读取 MIDI（按轨道/通道过滤、应用 `--note-offset` 与 `--capo`、合并同 tick 音符与推弦）→ 左手按弦熵最小化求解（top-100 候选轨迹）→ 左手动画（按 `Fret_P0~P3` 锚点插值 + 插帧）→ 右手求解/电吉他拨弦推导与右手动画 → 弦振动动画 → 写出 `animation_config`。细节见 [architecture.zh-CN.md](architecture.zh-CN.md#3-核心实现细节)。

### generate 全部参数

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `-a, --avatar` | 必填 | 角色名（`asset/controller_infos` 下的 json 文件名，不含后缀） |
| `-m, --midi` | 必填 | MIDI 路径，或 `asset/midi` 下文件名（可省略 `.mid`） |
| `-t, --tracks` | `0` | 使用的 MIDI 轨道编号，多轨逗号分隔（如 `0,1`） |
| `-c, --channel` | `-1` | MIDI 通道编号，`-1` 接受所有通道 |
| `--fps` | `24` | Blender 里的帧率，支持小数（如 `23.976`） |
| `-s, --string-notes` | 按角色后缀自动 | 自定义弦音高，从高音弦到低音弦，如 `"e, b, G, D, A, E1"`；贝斯默认 `"G1, D1, A1, E2"` |
| `--capo` | `0` | 原曲变调夹所在品数（从所有音符中减去该半音数） |
| `--note-offset` | `0` | MIDI 所有音符的偏移半音数（`-12` 等于降一个八度，支持正负整数） |
| `--disable-barre` | 关 | 禁用横按 |
| `--use-harm-note` | 关 | 启用泛音（5/7/12/4/9 品泛音位置） |
| `--max-fret` | `22` | 生成动作时允许使用的最高品位，可调范围 16~30（Gradio 中对应 `max fret`） |
| `--seed` | 无 | 随机种子（整数），使音符精简、左手动画抖动与旧版右手定位结果可复现 |

> 兼容说明：`--octave-down` 是隐藏的旧参数，等价于 `--note-offset -12`；输出文件名为 `{midi名}_{轨道号}_{用途}.json`（多轨用下划线连接，如 `lemon_1_2_…`），动画文件额外带 `{角色}_` 前缀。

### 输出结果

成功后数据写入仓库根目录的 `output/`，分为五个子目录：

- `output/midi_info/`：音符映射 `_notes_map.json` 与 MIDI 消息 `_messages.json`；`info` 或 `generate` 还会把第 0 轨原始消息写到 `output/current_midi_info.txt`。
- `output/hand_recorder/`：左手/右手最优手型轨迹 `_lefthand_recorder.json` / `_righthand_recorder.json`（与角色无关）。
- `output/hand_animation/`：逐帧控制器位置 `{角色}_…_lefthand_animation.json` / `_righthand_animation.json`。
- `output/string_recorder/`：弦振动数据 `…_guitar_string_recorder.json`。
- `output/animation_config/`：总配置 `{角色}_…_animation_config.json`，内含三个动画文件的绝对路径。

最后打印的 `output/animation_config/<角色>_<曲名>_<轨道>_animation_config.json` 是给 Blender 插件用的总配置。各 JSON 的字段结构见 [architecture.zh-CN.md](architecture.zh-CN.md) 的"输出文件体系"一节。

## 4. Gradio 网页界面（可选）

```bash
uv sync --extra ui
uv run main.py
```

Windows 下也可以直接双击仓库根目录的 `run_gradio.cmd`，脚本会自动切换到仓库根目录并优先通过 `uv run --extra ui main.py` 启动（找不到 uv 时回退到 `.venv\Scripts\python.exe`）。

浏览器自动打开本地页面，功能与 CLI 一致：扫描 MIDI 信息、选角色/轨道/通道/弦音高、音符偏移/变调夹/随机种子、禁用横按、启用泛音、提交生成。吉他类型默认 `auto`，会按角色后缀自动选择（`_B` 为贝斯，其余为吉他），也可手动指定或勾选自定义弦音高。运行期间新增素材后，可点击「refresh assets 刷新 MIDI 和角色列表」手动刷新下拉列表，当前已选值会保留。注意界面默认 FPS 为 **30**（CLI 默认 24）。

## 5. Blender 插件导入

1. 打包插件：把 `src/fret_dance_addon` 整个文件夹压缩成 zip
2. Blender 中 `编辑 > 首选项 > 插件 > 安装`，选择 zip 并启用 **FretDance Controller Setup**
3. 3D 视图右侧边栏打开 **FretDance** 选项卡：
   - 「初始化」区域选乐器类型 → 点「创建吉他定位点」生成 6 个定位点（`S1_F0`、`S1_F12`、`S6_F0`、`S6_F12` 与右手定位点 `S1_Right`、`S6_Right`，贝斯为 `S4_*`），把它们摆到吉他模型对应位置
   - 选中场景中的吉他（贝斯）物体，点「绑定到吉他物体」，让定位点/控制器/记录器/独立琴弦随吉他移动（再点「解绑吉他物体」恢复；绑定保持世界位置不变）
   - 点「一键初始化」创建控制器与记录器并自动摆放（详细原理见 [one_click_init.md](../src/fret_dance_addon/one_click_init.md)）
   - MMD 模型：选中骨架后点「初始化mmd骨骼」绑定手指与手臂轴心，再点一次「一键初始化」记录基准状态（已挂到角色的手臂/拇指 IK 轴心 `HP_R`/`TP_R` 保持原位，只记录当前位置）
4. 「生成动画」区域：点击「选择动画文件」选择第 3 步输出的 `animation_config` JSON，再分别生成左手/右手/弦动画或「一键生成全部动画」（生成前会自动清除对应集合的历史关键帧）

插件面板各功能详见 [插件说明书](../src/fret_dance_addon/readme.md)；面板控件与代码对照见 [one_click_init.md](../src/fret_dance_addon/one_click_init.md#面板与代码对照)。

### 插件面板按钮与操作器对照

| 面板按钮 | 操作器 | 作用 |
| --- | --- | --- |
| 设置控制与记录器 | `fret_dance.setup_objects` | 按当前乐器类型创建全部控制器与记录器（复用已有对象） |
| 检查状态 | `fret_dance.check_status` | 在系统控制台输出对象存在/缺失报告 |
| 创建吉他定位点 | `fret_dance.create_guitar_points` | 创建 6 个定位点空物体（`GuitarPoints` 集合） |
| 一键初始化 | `fret_dance.one_click_init` | 摆放 `Fret_P0~P3` 与右手三状态记录器，可选记录基准状态 |
| 绑定/解绑吉他物体 | `fret_dance.bind_guitar` / `fret_dance.unbind_guitar` | 定位点/控制器/记录器随吉他物体移动 |
| 初始化mmd骨骼 | `wm.mmd2blender_initialize` | 创建 MCH/Tar 骨骼、IK 与约束 |
| Set / Load | `fret_dance.set_state` / `fret_dance.load_state` | 控制器 → 记录器 / 记录器 → 控制器 |
| 导入 / 导出 | `fret_dance.import_info` / `fret_dance.export_info` | 人物控制器信息 JSON 的导入导出 |
| 生成动画 | `fret_dance.generate_*_animation` | 读取动画配置写入关键帧/形态键 |

## 6. 常见问题

- **找不到角色**：`asset/controller_infos/` 下没有对应 json。先用插件在 Blender 里为模型导出人物信息。
- **找不到 MIDI**：确认文件在 `asset/midi/` 下，或用完整路径传入。
- **生成时报所选轨道没有音符**：错误信息会列出所有轨道的名称和音符数，用 `-t` 指定有音符的轨道（仓库示例 MIDI 的音符通常在第 1 轨，即 `-t 1`）。
- **一键初始化提示缺少定位点**：场景里没有 6 个定位点或位置不对。先点「创建吉他定位点」，摆好后重试；缺失名单会显示在报告中。
- **提示没有合适的按法/拨法**：MIDI 谱面超出乐器音域或声部过密，检查角色类型与谱面是否匹配、是否需要 `--note-offset -12` 或自定义 `-s` 弦音高。
- **FPS 说明**：同一首曲子用不同 FPS 生成两次会得到不同帧数的动画数据，Blender 场景帧率需与生成时一致。
- **角色没有横按数据**：程序会自动禁用横按并打印警告，无需手动加 `--disable-barre`。
- **需要整体降八度素材**：可用仓库自带脚本 `uv run python src/utils/lower_octave.py <输入.mid> [-o <输出.mid>]`（默认输出 `<输入名>_lowered.mid`），或直接在生成时用 `--note-offset -12`。

## 7. 运行测试与静态检查

```bash
uv run python -m unittest discover -s tests -p "test*.py"   # 标准库 unittest
uv run pytest -q                                           # 或使用 pytest
uv run ruff check .                                        # 代码风格检查
```

测试覆盖左手按弦合法性校验、横按多弦拨弦、MIDI 解析与帧换算（含多轨同 tick 合并、tempo 边界、velocity=0）、推弦边界与结尾抬指、右手拨法、`--seed` 可复现性、CLI 路径与参数、公共生成管线、记录器同帧合并、音名解析、角色数据兼容与 FPS 解析，以及 Gradio 参数对齐（共 12 个测试文件；未安装 `ui` 依赖时 Gradio 测试会自动跳过）。CI 会安装 `ui` 与 `dev` 依赖后执行 `ruff check .` 与 `pytest -q`。
