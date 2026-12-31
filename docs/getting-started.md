# 快速开始 / Getting Started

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

用 `uv run FretDanceOpenSource.py list` 可查看当前可用的角色及类型。

## 3. 生成动画数据（CLI）

```bash
# 查看 MIDI 文件的轨道、乐器、速度变化
uv run FretDanceOpenSource.py info lemon

# 生成动画数据（角色 asuka，MIDI lemon；lemon 的音符在第 1 轨）
uv run FretDanceOpenSource.py generate -a asuka -m lemon -t 1
```

### generate 全部参数

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `-a, --avatar` | 必填 | 角色名（`asset/controller_infos` 下的 json 文件名，不含后缀） |
| `-m, --midi` | 必填 | MIDI 路径，或 `asset/midi` 下文件名（可省略 `.mid`） |
| `-t, --tracks` | `0` | 使用的 MIDI 轨道编号，多轨逗号分隔（如 `0,1`） |
| `-c, --channel` | `-1` | MIDI 通道编号，`-1` 接受所有通道 |
| `--fps` | `24` | Blender 里的帧率，支持小数（如 `23.976`） |
| `-s, --string-notes` | 按角色后缀自动 | 自定义弦音高，从高音弦到低音弦，如 `"e, b, G, D, A, E1"`；贝斯默认 `"G1, D1, A1, E2"` |
| `--capo` | `0` | 原曲变调夹所在品数 |
| `--note-offset` | `0` | MIDI 所有音符的偏移半音数（`-12` 等于降一个八度，支持正负整数） |
| `--disable-barre` | 关 | 禁用横按 |
| `--use-harm-note` | 关 | 启用泛音 |
| `--seed` | 无 | 随机种子（整数），使音符精简与左手动画抖动结果可复现 |

### 输出结果

成功后数据写入仓库根目录的 `output/`（详见 [architecture.md](architecture.md#4-输出文件体系)）。最后打印的 `output/animation_config/<角色>_<曲名>_<轨道>_animation_config.json` 是给 Blender 插件用的总配置，其中的动画文件路径为绝对路径。

## 4. Gradio 网页界面（可选）

```bash
uv sync --extra ui
uv run main.py
```

Windows 下也可以直接双击仓库根目录的 `run_gradio.cmd`，脚本会自动切换到仓库根目录并优先通过 `uv run --extra ui main.py` 启动。

浏览器自动打开本地页面，功能与 CLI 一致：扫描 MIDI 信息、选角色/轨道/通道/弦音高、音符偏移/变调夹/随机种子、禁用横按、启用泛音、提交生成。吉他类型默认 `auto`，会按角色后缀自动选择（`_B` 为贝斯，其余为吉他），也可手动指定或勾选自定义弦音高。运行期间新增素材后，可点击「refresh assets 刷新 MIDI 和角色列表」手动刷新下拉列表。注意界面默认 FPS 为 **30**（CLI 默认 24）。

## 5. Blender 插件导入

1. 打包插件：把 `src/fret_dance_addon` 整个文件夹压缩成 zip
2. Blender 中 `编辑 > 首选项 > 插件 > 安装`，选择 zip 并启用 **FretDance Controller Setup**
3. 3D 视图右侧边栏打开 **FretDance** 选项卡：
   - 「初始化」区域选乐器类型 → 点「创建吉他定位点」生成 6 个定位点（`S1_F0`、`S1_F12`、`S6_F0`、`S6_F12` 与右手定位点 `S1_Right`、`S6_Right`，贝斯为 `S4_*`），把它们摆到吉他模型对应位置
   - 选中场景中的吉他（贝斯）物体，点「绑定到吉他物体」，让定位点/控制器/记录器跟随吉他移动
   - 点「一键初始化」创建控制器与记录器并自动摆放（详细原理见 [one_click_init.md](../src/fret_dance_addon/one_click_init.md)）
   - MMD 模型：选中骨架后点「初始化mmd骨骼」绑定手指与手臂轴心，再点一次「一键初始化」记录基准状态（已挂到角色的手臂/拇指 IK 轴心 `HP_R`/`TP_R` 保持原位，只记录当前位置）
4. 「生成动画」区域：选择第 3 步输出的 `animation_config` JSON → 一键生成全部动画

插件面板各功能详见 [插件说明书](../src/fret_dance_addon/readme.md)。

## 6. 常见问题

- **找不到角色**：`asset/controller_infos/` 下没有对应 json。先用插件在 Blender 里为模型导出人物信息。
- **找不到 MIDI**：确认文件在 `asset/midi/` 下，或用完整路径传入。
- **生成时报所选轨道没有音符**：错误信息会列出所有轨道的名称和音符数，用 `-t` 指定有音符的轨道（仓库示例 MIDI 的音符通常在第 1 轨，即 `-t 1`）。
- **一键初始化提示缺少定位点**：场景里没有 6 个定位点或位置不对。先点「创建吉他定位点」，摆好后重试；缺失名单会显示在报告中。
- **提示没有合适的按法/拨法**：MIDI 谱面超出乐器音域或声部过密，检查角色类型与谱面是否匹配、是否需要 `--note-offset -12` 或自定义 `-s` 弦音高。
- **FPS 说明**：同一首曲子用不同 FPS 生成两次会得到不同帧数的动画数据，Blender 场景帧率需与生成时一致。

## 7. 运行测试

```bash
uv run python -m unittest discover -s tests -p "test*.py"
```

测试覆盖左手按弦合法性校验、横按多弦拨弦、MIDI 解析与帧换算（含多轨同 tick 合并、tempo 边界、velocity=0）、推弦边界、右手拨法、`--seed` 可复现性、CLI 路径与参数、公共生成管线、记录器帧调整、音名解析，以及 Gradio 参数对齐（共 11 个测试文件；未安装 `ui` 依赖时 Gradio 测试会自动跳过）。CI 会安装 `ui` 与 `dev` 依赖后执行 `ruff check .` 与 `pytest -q`。
