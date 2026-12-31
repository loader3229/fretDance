---
name: fret-dance-auto-bind
description: 在 Blender 里给 fretDance 的吉他/贝斯演奏者做整套控制器绑定与验收（装插件 → 建并人工摆放 6 个定位点 → 一键初始化建控制器/记录器 → 初始化 MMD 骨骼 → 记录基准状态 → 把定位点/控制器绑定到吉他物体 → 量化验收）。当用户说「给这个模型装 fretDance」「自动绑定吉他控制器」「初始化 mmd 骨骼并检查」「换了吉他要重新绑」「绑完检查有没有跳变」时使用。
---

# fretDance 自动绑定

> 脚本已实现于 `scripts/`（`probe.py` / `setup.py` / `verify.py` / `common.py`）。
> 结构参照 MusicDoll 的 `skills/music-doll-instrument-controls`，但**不依赖** `music_doll_blender` 包、演奏者命名空间或 `*_test` 控件。

## 这套东西解决什么

插件面板是给人点的：创建定位点、把点拖到琴弦上、一键初始化、初始化 MMD 骨骼、绑定到吉他。步骤之间存在顺序依赖，出错时往往没有报错，只是控制器位置悄悄偏了或动画跳变。Agent 能做的是：

- 把有顺序依赖的步骤按正确顺序无头执行；
- 每步之后做数值验收（父子关系、世界矩阵、跟随行为），而不是只看"没报错"；
- 把必须人判断的事（选骨架、选吉他、摆定位点）明确留成人工确认点。

## 什么时候别用它

- **骨架不是标准 MMD 命名**（没有 `腕`/`ひじ`/`手首`/`肩`/`Tar_*`）：[mmd2blender.py](../../src/fret_dance_addon/mmd2blender.py) 的骨名是写死的，盲跑会静默失败。先跑探测脚本，把候选骨名列给人，确认后再继续。
- **一个文件里有多套骨架**：先用 `--armature` 指定，不要让脚本猜。
- 只想给已有配置生成动画：不需要绑定，直接走插件的「生成动画」。
- 模型、吉他还没摆好位置：先摆好，再做绑定。
- 只想看状态、不改文件：用 `handle_check_status` 对应的 `BaseState.check_objects_status()`，不要跑写文件的流程。

## 前置条件

1. Blender 4.5（`bl_info` 声明 `(4, 5, 0)`），插件已安装并启用，模块名 `fret_dance_addon`。
2. 先另存副本：`<原名>_autobind.blend`。第 5 步会**覆盖已有基准状态**。
3. 人工确认三件事：当前乐器类型（指弹 / 电吉他 / 贝斯）、骨架对象、吉他（或贝斯）物体。
4. 6 个（贝斯 4 弦为 6 个点，最低弦是 `S4`）定位点必须由人摆到琴弦实际位置：`S1_F0`、`S1_F12`、`S6_F0`、`S6_F12`、`S1_Right`、`S6_Right`。脚本只负责创建和校验，不猜琴颈位置。
5. 无头运行（脚本开头会自动启用插件、把骨架设为 active）：

```bash
# 1) 只读探测
blender -b <模型.blend> --factory-startup -P skills/fret-dance-auto-bind/scripts/probe.py -- \
  --instrument finger --guitar <吉他物体名>

# 2) 绑定（默认不记录基准状态，确认无误后再加 --record-states）
blender -b <模型.blend> --factory-startup -P skills/fret-dance-auto-bind/scripts/setup.py -- \
  --instrument finger --armature <骨架名> --guitar <吉他物体名> --save

# 3) 只读验收
blender -b <模型.blend> --factory-startup -P skills/fret-dance-auto-bind/scripts/verify.py -- \
  --instrument finger --armature <骨架名> --guitar <吉他物体名>
```

从仓库源码直接跑时加 `--addon-path <仓库>/src`，不依赖插件是否已安装。

## 关键对象与命名

| 类别 | 名称 | 来源 |
| --- | --- | --- |
| 左手控制器 | `H_L` `HP_L` `T_L` `TP_L` | [base_states.py](../../src/fret_dance_addon/base_states.py#L45-L55) |
| 右手控制器 | `H_R` `HP_R` `T_R` `TP_R` `I_R` `M_R` `R_R` `P_R` | 同上（电吉他只有 `T_R`） |
| 手掌旋转 | `H_rotation_L` `H_rotation_R` | [base_states.py](../../src/fret_dance_addon/base_states.py#L57-L61) |
| 指板记录器 | `Fret_P0` ~ `Fret_P3`（`BasePositions` 仅 P0~P3，无 `Fret_P4`） | [base_states.py](../../src/fret_dance_addon/base_states.py#L86-L89) |
| 状态记录器 | `Normal_P0_H_R`、`p0`、`i0` 等（由 `BaseState` 生成） | [base_states.py](../../src/fret_dance_addon/base_states.py#L96-L156) |
| 定位点 | `S{弦}_F{品}`、`S{弦}_Right` | [one_click_init.py](../../src/fret_dance_addon/one_click_init.py#L34-L41) |
| MMD 改造产物 | `MCH_腕/.L`、`MCH_ひじ/.L`、`Tar_肩/.L`、`Tar_手首/.L` | [mmd2blender.py](../../src/fret_dance_addon/mmd2blender.py) |

## 流程

```
输入：模型 .blend + 乐器类型 + 骨架对象 + 吉他物体
  1. 探测（只读）        → 骨名候选、场景物体、定位点现状、手部对齐误差
  2. 建定位点（人工摆）  → create_guitar_points()，人把点拖到琴弦
  3. 一键初始化（不记状态）→ one_click_initialize(instruments, record_states=False)
  4. MMD 骨骼改造        → mmd2blender()
  4.5 手部对齐（可选）   → align_hand_controllers()  # --align-hands
  4.6 IK 轴心挂骨骼      → attach_ik_pivots()       # 总是执行，幂等
  5. 一键初始化（记状态）→ one_click_initialize(instruments, record_states=True)  # 需显式 --record-states
  6. 绑定到吉他          → bind_guitar_objects(guitar, bind=True)
  7. 验收                → verify.py（只读）
```

顺序不能换：

- **第 4 步必须晚于第 3 步**：`mmd2blender` 会把 `H_L`/`T_L` 等控制器搬到骨骼位置，并把 `HP`/`TP` 挂成 `Tar_肩`/`Tar_手首` 的骨骼子物体；控制器不存在时它只会打印"未找到对象"。
- **第 4.5 步紧跟第 4 步**：`mmd2blender` 把 `H_L`/`H_R`/`H_rotation_*` 放到 `MCH_ひじ` 的尾端（即手腕），手指控制器放到对应指尖。`--align-hands` 会按同样的目标再校正一次，只平移不改旋转/缩放；手工微调过的控制器会被覆盖，不需要就别加。
- **第 4.6 步必须存在**：跳过 `mmd2blender`（骨架已改造）时 `HP`/`TP` 不会自动挂骨骼，`attach_ik_pivots()` 会把它们挂到 `Tar_肩`/`Tar_手首` 并贴骨尾端，幂等；否则 IK 轴心不随手臂移动、胸腔检查也会失败。
- **第 5 步必须晚于第 4 步**：`one_click_initialize` 发现 `HP`/`TP` 已挂到角色上时会保持它们的当前位置（见 [pivot_location](../../src/fret_dance_addon/one_click_init.py#L200-L210)），否则会按估算值把它们摆到错误一侧。
- **第 6 步放最后**：绑定会把定位点、控制器、记录器 parent 到吉他物体；之后再跑一键初始化虽然也能按世界坐标重摆，但没必要多一轮。

### 各步调用

```python
from fret_dance_addon.one_click_init import create_guitar_points, one_click_initialize, get_string_count
from fret_dance_addon.base_states import BaseState, Instruments, bind_guitar_objects
from fret_dance_addon.mmd2blender import mmd2blender

instruments = {"finger": Instruments.FINGER_STYLE_GUITAR,
               "electric": Instruments.ELECTRIC_GUITAR,
               "bass": Instruments.BASS}[args.instrument]

create_guitar_points(get_string_count(instruments))   # 已存在的复用
# —— 人工摆点、确认 validate_guitar_points() 返回 None ——
one_click_initialize(instruments, record_states=False)
bpy.context.view_layer.objects.active = armature      # mmd2blender 依赖 active
mmd2blender()
one_click_initialize(instruments, record_states=True)
bind_guitar_objects(guitar, bind=True)
```

`one_click_initialize` 返回字典（`missing` / `fret_placed` / `right_hand_placed` / `states_recorded` / `topology` / `geometry_error`），每一步都应按返回值判断，而不是只看有没有异常。

## 验收判据

独立脚本 `verify.py` 只读执行，任何一项失败退出码非 0。

| 项目 | 判据 | 容差 |
| --- | --- | --- |
| 定位点几何 | `validate_guitar_points()` 返回 `None`（不重合、不反向、不共线、跨弦比例合理） | 精确 |
| 控制器/记录器齐全 | `BaseState` 里列出的控制器与记录器全部存在（`P4` 已彻底移除，不在列表中） | 精确 |
| 子父子关系 | `H_rotation_L→H_L`、`H_rotation_R→H_R`、`I_R/M_R→T_R`、`R_R/P_R→H_R` | 精确 |
| IK 轴心挂骨骼 | `HP_L/TP_L/HP_R/TP_R` 的 `parent_type == 'BONE'`，骨骼名 `Tar_肩.L`/`Tar_手首.L`/`Tar_肩.R`/`Tar_手首.R` | 精确 |
| 绑定关系 | `collect_guitar_binding_objects()` 中每个可绑对象的 `parent` 是吉他物体（`HP/TP` 不在此列） | 精确 |
| **手部对齐** | `H_*`/`H_rotation_*` 贴合 `MCH_ひじ` 尾端（手腕），`T/I/M/R/P_*` 贴合对应 `親指２/人指３/中指３/薬指３/小指３` 尾端 | ≤ max(1e-6, 手长×2%) |
| **吉他挂接方式** | 报告 `parent/parent_type/bone`；香澄模型是 `BONE` 挂在 `上半身`（不要改成 `上半身2`，否则动画里吉他不跟胸腔） | 信息项 |
| **随挂接骨骼** | 旋转吉他挂接骨 5°，吉他必须移动，且绑定对象按吉他的世界变换增量刚性跟随（`new_guitar × old_guitar⁻¹ × 旧世界矩阵`） | 偏差 ≤ 1e-6 m |
| **parent inverse** | 绑定后 `matrix_parent_inverse` 必须是单位阵 | 最大元素偏差 ≤ 1e-6 |
| 世界位置不变 | 绑定前后同一对象 `matrix_world` 差值 | ≤ 1e-6 m / 1e-4° |
| 跟随吉他 | 吉他平移 0.1 m 后，绑定对象同向同量移动 | ≤ 1e-5 m |
| 不跟随胸腔 | `上半身2` 转 5°，绑定对象位移近 0；`HP/TP` 因挂骨骼应有明显位移（> 1e-4 m）。若挂接骨本身在 `上半身2` 的子链上（旋转会带动吉他），则跳过并 WARN | ≤ 1e-5 m / > 1e-4 m |
| 基准状态已写 | `states_recorded['left']`、`['right']` 与有效组合数一致；`right_states_skipped` 为 False | 精确 |
| rest 姿态（可选） | 未实现，`verify.py` 目前不检查 | — |

跟随测试做完必须恢复原变换，避免污染文件。

## 脚本

| 脚本 | 作用 |
| --- | --- |
| `scripts/common.py` | 公共工具：启用插件、解析乐器、查找骨架/吉他、矩阵与快照工具 |
| `scripts/probe.py` | 只读：列出骨架、骨名候选（`腕`/`ひじ`/`手首`/`肩`/`首`/`上半身`）、控制器父级、模型高度/手长、手部对齐误差、右手控制器集合、定位点现状、吉他候选与挂接方式 |
| `scripts/setup.py` | 按顺序执行第 2~6 步；默认不记录基准状态，`--record-states` 显式开启 |
| `scripts/verify.py` | 只读验收，临时平移吉他、旋转挂接骨与胸腔 5° 后恢复，输出 PASS/WARN/FAIL 与退出码 |

常用参数：

| 参数 | 说明 |
| --- | --- |
| `--instrument finger\|electric\|bass` | 缺省读场景属性 `fret_dance_instruments` |
| `--armature` | 缺省按唯一骨架/当前活动骨架 |
| `--guitar` | 必填；probe 里可省略，改为列出绑定对象的父级作为候选 |
| `--record-states` | setup 专用，把当前姿态记录为全部基准状态（覆盖旧数据） |
| `--force-rig` | setup 专用，已存在 `MCH_`/`Tar_` 时也重跑 `mmd2blender` |
| `--align-hands` | setup 专用，把 `H/H_rotation` 对齐到 `MCH_ひじ` 尾端、手指控制器对齐到指尖（覆盖手工微调） |
| `--skip-points` | setup 专用，跳过定位点校验（已绑定、定位点已删除的文件） |
| `--dry-run` | setup 专用，只打印计划，不改数据 |
| `--save` / `--save-as PATH` | setup 成功后保存 |
| `--require-points` | verify 专用，定位点缺失由 WARN 升级为 FAIL |
| `--skip-follow` | verify 专用，跳过平移/旋转跟随测试 |
| `--addon-path <仓库>/src` | 从源码加载插件，不依赖已安装版本 |

通用约定：argparse、输出中文、失败时打印具体对象名与数值、不修改未指定的文件。

## 参考：户山香澄模型实测配置

`asset/blender/户山香澄 (4) - 副本.blend`（电吉他，骨架 `Kasumi1 V4_arm`，吉他 `Random Star 1.0x_mesh`）作为电吉他 + MMD 骨架的参照：

| 项目 | 实测值 |
| --- | --- |
| 角色高度 / 手长 | ≈0.49 m / ≈0.0185 m（**迷你尺度**，绝对容差必须按手长算，别用 1 cm） |
| `H_L`/`H_R` 距 `MCH_ひじ.L/R` 尾端 | 2e-6 / 4e-6 m |
| `T_L/I_L/M_L/R_L/P_L/T_R` 距对应指尖 | 0 |
| `H_rotation_L/R` | 与 `H_L/H_R` 同位置 |
| `HP_L/R` 距肘 | 0.049 / 0.055 m（`Tar_肩`，**不是**贴点，属正常） |
| `TP_L/R` 距拇指根 | 0.020 / 0.016 m（`Tar_手首`） |
| 吉他挂接 | `BONE` / `上半身`（旋转 `上半身` 带动吉他，`上半身2` 不影响） |
| 右手控制器 | `H_R` `HP_R` `H_rotation_R` `T_R`（电吉他无 `TP_R/I_R/M_R/R_R/P_R`） |

用这个模型做回归时：手部对齐、吉他挂接、跟随吉他、胸腔跟随均应 PASS；`上半身2` 是 `上半身` 的**子级**，旋转它不影响挂在 `上半身` 上的吉他，所以 `胸腔跟随` 会正常执行并 PASS（只有挂接骨在 `上半身2` 子链上时才 WARN 跳过）。旧文件若未重绑，`parent inverse` 与 `随挂接骨骼` 会 FAIL（两者都是旧写法的同一根因），用 `setup.py` 重跑绑定即可修正。定位点若已被删除，`定位点` 项默认 WARN。

## 与 MusicDoll skill 的对应关系

| MusicDoll（music-doll-instrument-controls） | 本仓库 |
| --- | --- |
| MusicDoll 初始化、演奏者命名空间、`*_Mia` 后缀 | 无，控制器是全局唯一名 |
| `controller_root` 对齐胸骨/颈骨 | 无根节点；改为把手/手指控制器挂到吉他物体 |
| 对齐 `*_test` 临时控件 | 无 test 控件；参照物是定位点计算结果和骨骼 rest 位置 |
| 替换人物约束里的 test 引用 | `mmd2blender` 直接建 IK/复制旋转，无替换环节 |
| 量化验收（位移/旋转/parent inverse/rest） | **直接沿用**，这是最值得移植的部分 |
| `music-doll-rig` 的认链与候选骨探测 | 用于替换 `mmd2blender` 的硬编码骨名（后续工作） |
| `music-doll-export-to-fbx`、`music-doll-assemble-in-unreal` | 不适用，本仓库输出 Blender 动画，不进 Unreal |

## 踩过的坑

1. **`matrix_parent_inverse` 只能是单位阵**。旧版 [bind_guitar_objects](../../src/fret_dance_addon/base_states.py#L1313-L1356) 用的是 `parent_inverse = 吉他世界矩阵的逆` 再赋 `matrix_world`，和 MusicDoll 2026-11-28 明确判定为坑的写法相同：Blender 里看着正常，local 里存的却是世界值，后续再挂父级或导出会翻倍。现已改成 `parent = X` → `parent_inverse = Identity` → `view_layer.update()` → `matrix_world = 原矩阵`，并在重复绑定时原地修正旧文件里的非单位 inverse（`fixed` 列表）。
2. **`record_states=True` 会覆盖旧基准**。重复运行前先用 `BaseState.export_controller_info()` 导出一份 JSON 备份，或保留 `.blend1`。
3. **`mmd2blender` 骨名写死**：非 `腕`/`ひじ`/`手首`/`肩` 命名的骨架会静默跳过；全角数字指骨（`人指１`）和半角（`人指1`）都要探测。
4. **子件不是漏绑**：`H_rotation_L`、`I_R/M_R/R_R/P_R` 已挂在其他控制器下，`bind_guitar_objects` 会主动跳过，让它们随父级跟随。验收时按 `collect_guitar_binding_objects()` 的实际返回判断。
5. **`TP_R` 曾误入绑定名单**：`GUITAR_CONTROLLER_NAMES` 里混进过 `TP_R`（左手 `TP_L` 就没有），会把右手拇指 IK 轴心绑到吉他上，破坏极向量。现已移除；`HP/TP` 一律挂角色骨骼，不参与吉他绑定。
6. **`HP/TP` 在吉他平移时会跟着动**：它们 bone-parent 在 `Tar_肩`/`Tar_手首` 上，吉他一动、手臂 IK 带着手腕走，轴心自然跟着走。这是设计行为，验收时不要断言"吉他平移时 HP/TP 不动"。
7. **无头模式没有 active object**：`mode_set`、`edit_bones`、`bpy.context.object` 都会失败，必须先设置选中状态。
8. **电吉他的右手只有一个 `T_R`**：`BaseState` 按乐器类型生成不同的记录器集合，验收数量要按类型算，不能统一按 6 弦指弹算。
9. **`H`/`H_rotation` 必须放 `MCH_ひじ` 尾端而不是 `ひじ` 尾端**：IK 的 target 取骨骼尾端位置，`MCH_ひじ` 的尾端才是手腕；`ひじ` 的尾端只在前臂中段，放上去控制器会离手腕一截。旧版 `mmd2blender.move_objs_to_bones` 写的是 `ひじ`，已修正。同时旧代码把旋转控制器名拼成 `H_rotationL`（少一个下划线），导致 `H_rotation_*` 从未被摆到手腕，也已修正为 `H_rotation_<side>`。
10. **批量改父级要先快照世界矩阵**：修正父级会瞬时改变所有子级的世界矩阵，逐条 `obj.matrix_world` 会读到中间值。`bind_guitar_objects` 现在先对全部对象做世界矩阵快照，再逐个用快照值挂父级，并在每次赋值后 `view_layer.update()`；否则子控制器（如 `H_rotation_R`）会被挪到几十厘米外。
11. **旋转跟随不能用"平移增量相等"判断**：刚性旋转下，离吉他原点越远的孩子平移量越大。`parent_bone_follow_test` 改为用 `new_guitar × old_guitar⁻¹ × 旧世界矩阵` 对比。
12. **记录基准状态会把手控制器留在最后一个状态**：`one_click_initialize(record_states=True)` 会依次把右手控制器摆到 `0/end/3` 再采样，结束后不还原，导致记录完手部对齐反而 FAIL。`setup.py` 现在在记录前快照手部控制器、记录后恢复。
13. **基准状态不能跨模型复制**：记录器存的是相对父级（吉他）的局部变换，和模型手长/吉他位置绑定。香澄、多惠只能用来核对"12 组左手 + 3 个右手状态"这类结构，数值不能直接搬。
14. **吉他常是「网格 → 背带骨架 → 根空物体」的链**：`guitar_attachment()` 会沿父级链向上找第一个骨骼挂接。要跟随角色时，把**根空物体**（如 `Strandberg Boden`）骨挂到 `上半身`，保留世界变换即可；不要直接骨挂网格，否则会和背带骨架的 Armature 修改器叠加。
15. **手臂 IK 的 `chain_count` 可配置为 2 或 3**：插件面板「手臂IK链长」/ 场景属性 `fret_dance_arm_ik_chain_length` 决定初始化 mmd 骨骼时的链长，默认 2（`MCH_ひじ → MCH_腕`），可选 3（额外包含肩C，兼容旧版；香澄、多惠旧文件为 3）。`verify.py` 接受两者，其他值报错。
16. **定位点的跨弦比例阈值是 50%**：0 品（弦枕）到 12 品，跨弦间距天然变宽（30~40% 正常，例如 32mm→43mm）。原 30% 阈值会把正确摆放误判为放错弦，已放宽到 50%。
17. **左手腕基准状态必须随 Fret 锚点变化**：动画端用 12 组状态做双线性插值来移动左手，若 P0~P3 都录成同一姿态，手不会沿琴颈移动。一键初始化记录每个 P 前会平移整套左手控制器，使 `I_L`（食指尖）对准 `Fret_P0~P3`，与香澄/多惠一致（实测食指尖误差 0mm）。右手 `H_R` 本来就按右手定位点摆放，无需额外处理。

## 待确认

- ~~是否把 `bind_guitar_objects` 的 parent inverse 改成单位阵~~：已完成，重复绑定会修正旧文件。
- 是否需要把 `mmd2blender` 的硬编码骨名改成"探测 + 显式参数"（可单独做，风险高于绑定本身）。
- 定位点能否从吉他 mesh 半自动推导（包围盒 + 弦向），目前按人工处理。
- `rest 姿态` 一项尚未实现自动检查，`verify.py` 目前不覆盖。
