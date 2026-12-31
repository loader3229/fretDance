## FretDance

电吉他演奏视频: [芙宁娜-少女绮想曲](https://www.bilibili.com/video/BV183t9zXEu6/)

古典吉他演奏视频: [婕德-鸟之诗](https://www.bilibili.com/video/BV1HmY6zEEwZ/)

具体使用方法和介绍，请看知乎专栏：[fretDance 专栏](https://www.zhihu.com/column/c_1932748054936684153)

B 站上的系列视频教程：[fretDance 教程](https://www.bilibili.com/video/BV1jYp8zQEh2/?spm_id_from=333.1387.0.0)

### 功能特性

- **MIDI → 动画数据**：解析 MIDI 轨道/通道/速度变化，合并同 tick 音符与推弦事件，按任意（可小数）FPS 把 tick 换算成帧。
- **左手求解**：枚举指板上的和弦位置与按法，以熵（动作消耗）最小化为目标保留前 100 条手型轨迹；支持横按、空弦、泛音、变调夹与音符偏移。
- **右手求解**：指弹吉他/贝斯搜索 p/i/m/a 拨弦分配；电吉他（`_E` 角色）直接由左手记录推导匹克拨弦。
- **动画数据导出**：依据角色控制器数据（`asset/controller_infos/*.json`）逐帧插值控制器位置，生成弦振动数据与推弦关键帧，并输出供 Blender 插件使用的 `animation_config.json`。
- **Blender 插件**：基于 6 个吉他定位点一键初始化、状态 Set/Load、MMD 骨骼改造（IK/Tar/MCH 骨骼）、绑定到吉他物体，以及批量写入关键帧与形态键。
- **兼容性**：自动探测并归一化多种历史角色 JSON 数据格式；角色名后缀决定演奏方式（`_E` 电吉他、`_B` 贝斯、其余古典吉他/指弹）。

### 快速开始（命令行）

需要 Python 3.10+。安装 [uv](https://docs.astral.sh/uv/) 后：

```bash
uv sync
uv run FretDanceOpenSource.py list        # 列出可用角色（asset/controller_infos）
uv run FretDanceOpenSource.py info lemon  # 查看 asset/midi 下 MIDI 文件信息
uv run FretDanceOpenSource.py generate -a asuka -m lemon -t 1   # 生成动画数据（lemon 的音符在第 1 轨）
```

`generate` 常用参数：`-t` 轨道编号、`-c` 通道、`--fps`（默认 24）、`-s` 自定义弦音高、`--capo` 变调夹品数、`--note-offset` MIDI 所有音符偏移半音数（默认 0，-12 等于降八度）、`--disable-barre` 禁用横按、`--use-harm-note` 启用泛音、`--seed` 随机种子。完整参数见 [docs/getting-started.zh-CN.md](docs/getting-started.zh-CN.md)（英文版：[getting-started.md](docs/getting-started.md)）。

另有 Gradio 网页界面（先 `uv sync --extra ui`，再 `uv run main.py`，默认 FPS 30；Windows 下也可直接双击 `run_gradio.cmd`）与最初的 notebook 版本（`fretDancer.ipynb`）。

### 输出文件

所有生成产物都写入 `output/`（已被 .gitignore 忽略）：

| 目录 | 文件名 | 内容 |
| --- | --- | --- |
| `output/midi_info/` | `<曲名>_<轨道>_notes_map.json`、`_messages.json` | 解析后的和弦/音符序列与 MIDI 消息 |
| `output/hand_recorder/` | `<曲名>_<轨道>_lefthand_recorder.json`、`_righthand_recorder.json` | 求解出的手型轨迹（与角色无关） |
| `output/hand_animation/` | `<角色>_<曲名>_<轨道>_lefthand_animation.json`、`_righthand_animation.json` | 逐帧控制器位置（与角色相关） |
| `output/string_recorder/` | `<曲名>_<轨道>_guitar_string_recorder.json` | 弦振动逐帧影响值 |
| `output/animation_config/` | `<角色>_<曲名>_<轨道>_animation_config.json` | 三个动画文件的绝对路径总配置，供 Blender 插件使用 |

### 仓库结构

| 路径 | 作用 |
| --- | --- |
| `FretDancer.py` | CLI 与 Gradio 共用的核心管线 |
| `FretDanceOpenSource.py` | CLI 入口（`list` / `info` / `generate`） |
| `main.py` | Gradio 网页界面入口 |
| `src/midi/` | MIDI 解析、音符精简、tick→帧换算 |
| `src/guitar/` | 音名、弦、吉他、泛音模型 |
| `src/hand/` | 左右手求解与右手逐帧定位 |
| `src/HandPoseRecorder.py` | 手型记录器、top-N 候选池、同帧合并 |
| `src/animate/` | 记录器数据 → 逐帧动画 JSON |
| `src/utils/` | 路径、角色数据兼容层、插值/几何工具、`lower_octave.py` |
| `src/fret_dance_addon/` | Blender 插件（详见目录内 `readme.md` / `one_click_init.md`） |
| `tests/` | 单元测试（12 个文件） |
| `docs/` | [架构说明](docs/architecture.zh-CN.md) 与 [快速开始](docs/getting-started.zh-CN.md)（英文版：[architecture.md](docs/architecture.md)、[getting-started.md](docs/getting-started.md)） |

### 插件说明

`src/fret_dance_addon` 文件夹下的内容是 blender 插件，使用方法是将整个文件夹压缩成一个 zip 文件，然后在 blender 的 addon 添加界面里找到这个 zip 文件并且添加即可。

插件的功能是为人物的初始化设置过程提供辅助。详见插件说明书：[src/fret_dance_addon/readme.md](src/fret_dance_addon/readme.md) 与一键初始化说明：[src/fret_dance_addon/one_click_init.md](src/fret_dance_addon/one_click_init.md)。

### 测试与 CI

```bash
uv sync --extra dev
uv run python -m unittest discover -s tests -p "test*.py"
uv run pytest -q
uv run ruff check .
```

CI 会在 Python 3.10–3.12 上安装 `ui` 与 `dev` 依赖，执行 `ruff check .` 与 `pytest -q`。

---

## 停止更新说明

本仓库已停止更新。如果您对 music doll 系列项目感兴趣，可以前往以下仓库：

- **Unreal 版本**：[highmore9501/MusicDoll](https://github.com/highmore9501/MusicDoll)
- **Blender 版本**：[highmore9501/music_doll_blender](https://github.com/highmore9501/music_doll_blender)

music doll 是一个通过 MIDI 生成动画的系列项目，fret dance（吉他）只是其中一种乐器。

需要说明的是，music doll 中负责生成动画的部分并不开源；上面两个开源库，只是用于与 Unreal 和 Blender 软件进行数据交换的插件。

更多 music doll 相关的视频和成品，可以前往 B 站作者的个人空间查看：[作者个人空间](https://space.bilibili.com/1954959)
