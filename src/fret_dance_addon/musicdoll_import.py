"""从 MusicDoll 场景读取演奏者配置，导出 fretDance 管线可读的角色控制器信息 JSON。

MusicDoll 场景把演奏者状态保存在骨架自定义属性 ``fret_dance_controller_data`` 中
（局部坐标），对象名统一带 ``_{md_name}`` 后缀。本模块把它转换成 fretDance 的
控制器信息格式：

- 左手：沿用旧格式（位置列表 + ``ROTATIONS.H_rotation_L``），坐标统一换算到
  ``controller_root_offset`` 的局部空间；
- 右手：写成 ``musicdoll`` 右手格式（low/end/high 三状态，值为
  ``{"position": [...], "rotation": [...]}``），位置同样换算到上述空间；
  手指控制器按场景里的实际父子链合成（电吉他 I_R 挂在 T_R 下，指弹/贝斯五根手指都直接挂在 H_R 下）；
- ``T_line`` 由 Fret_P0~P2 三个锚点推导（电吉他拨片用，指弹的拨弦方向由三态位姿在管线内推导）；
- ``Fret_P4`` 不参与生成，场景里的物体保持原样不动。

``import_musicdoll_controller_info`` 做相反方向的转换：把控制器信息 JSON 写回
骨架的 ``fret_dance_controller_data``，并同步 ``Fret_P0~P3`` 锚点物体位置。
"""
import json
import os
from collections import defaultdict

import bpy  # type: ignore
from mathutils import Euler, Quaternion, Vector  # type: ignore

# 左手需要导出的控制器（MusicDoll 没有 TP_L）
_LEFT_CONTROLLERS = ("H_L", "HP_L", "T_L", "I_L", "M_L", "R_L", "P_L")
# 父级直接是 controller_root_offset 的左手控制器，其余挂在 H_L 下
_LEFT_CHILDREN_OF_ROOT = ("H_L", "HP_L")
# MusicDoll 状态名 -> (fretDance section, ROTATIONS 里的状态名)
_LEFT_STATE_SECTIONS = {
    "NORMAL": ("NORMAL_LEFT_HAND_POSITIONS", "Normal"),
    "OUTER": ("OUTER_LEFT_HAND_POSITIONS", "Outer"),
    "INNER": ("INNER_LEFT_HAND_POSITIONS", "Inner"),
    "BARRE": ("BARRE_LEFT_HAND_POSITIONS", "Barre"),
}
_FRET_POSITIONS = ("P0", "P1", "P2", "P3")
# 右手控制器 -> MusicDoll recorder_name 前缀
_RIGHT_FINGER_CHARS = {
    "T_R": "p",
    "I_R": "i",
    "M_R": "m",
    "R_R": "a",
    "P_R": "ch",
}
_RIGHT_STATES = ("low", "end", "high")


def _nested_dict():
    return defaultdict(_nested_dict)


def _vec(values):
    return Vector((float(values[0]), float(values[1]), float(values[2])))


def _quat(values):
    """把 [w, x, y, z]（或旧数据的 3 元素欧拉角）转成归一化四元数，并统一到 w >= 0 的表示。"""
    if len(values) == 3:
        quaternion = Euler(
            (float(values[0]), float(values[1]), float(values[2])), 'XYZ'
        ).to_quaternion()
    else:
        quaternion = Quaternion(
            (float(values[0]), float(values[1]), float(values[2]), float(values[3]))
        )
    quaternion = quaternion.normalized()
    if quaternion.w < 0:
        quaternion = Quaternion(
            (-quaternion.w, -quaternion.x, -quaternion.y, -quaternion.z)
        )
    return quaternion


def resolve_musicdoll_name(short_name: str, suffix: str) -> str:
    """把控制器/集合短名按演奏者后缀补全成场景里的完整名字。"""
    if not suffix or short_name == suffix or short_name.endswith("_" + suffix):
        return short_name
    return f"{short_name}_{suffix}"


def find_musicdoll_performer():
    """查找场景中的 MusicDoll 吉他演奏者集合，找不到返回 None。"""
    for collection in bpy.data.collections:
        if "md_name" not in collection:
            continue
        if collection.get("md_instrument") != "fret_dance":
            continue
        skeleton_name = collection.get("md_skeleton")
        skeleton = bpy.data.objects.get(skeleton_name)
        if skeleton is None or "fret_dance_controller_data" not in skeleton:
            continue
        name = collection.get("md_name")
        instrument_name = collection.get("md_instrument_obj")
        instrument = bpy.data.objects.get(instrument_name) if instrument_name else None
        if instrument is None:
            # MusicDoll 场景也可能把目标乐器记在场景属性 md_target_instrument 上
            scene_instrument = bpy.context.scene.get("md_target_instrument")
            if isinstance(scene_instrument, bpy.types.Object):
                instrument = scene_instrument
        return {
            "name": name,
            "suffix": name,
            "collection": collection,
            "skeleton": skeleton,
            "instrument": instrument,
        }
    return None


def get_musicdoll_instrument_type(performer=None) -> int:
    """读取 MusicDoll 演奏者的乐器类型（0 指弹吉他 / 1 电吉他 / 2 贝斯）。"""
    performer = performer or find_musicdoll_performer()
    if performer is None:
        return 0
    skeleton = performer.get("skeleton")
    if skeleton is not None:
        value = skeleton.get("fret_dance_instrument")
        if value is not None:
            try:
                return int(value)
            except (TypeError, ValueError):
                pass
        raw = skeleton.get("fret_dance_controller_data")
        if raw:
            try:
                data = json.loads(raw)
                if isinstance(data, dict) and "instruments" in data:
                    return int(data["instruments"])
            except (json.JSONDecodeError, TypeError, ValueError):
                pass
    return 0


def is_musicdoll_electric_guitar(performer=None) -> bool:
    """判断当前 MusicDoll 演奏者是否为电吉他。"""
    return get_musicdoll_instrument_type(performer) == 1


def _controller_parent_chain(controller: str, suffix: str):
    """返回 controller 沿场景父子链到 H_R（不含 H_R）的短名列表，按内层到外层排序。"""
    def object_name(short_name):
        return f"{short_name}_{suffix}" if suffix else short_name

    hand_object = bpy.data.objects.get(object_name("H_R"))
    controller_object = bpy.data.objects.get(object_name(controller))
    if hand_object is None or controller_object is None:
        return [controller]
    chain = []
    current = controller_object
    while current is not None and current is not hand_object:
        name = current.name
        if suffix and name.endswith("_" + suffix):
            name = name[: -len("_" + suffix)]
        chain.append(name)
        current = current.parent
    if current is hand_object and chain:
        return chain
    # 找不到完整父子链时退回直接挂在 H_R 下的默认布局
    return [controller]


def _compose_relative_pose(node, chain):
    """把状态数据里的局部变换沿父子链合成为相对 H_R 的位置与旋转。"""
    location = Vector((0.0, 0.0, 0.0))
    rotation = Quaternion((1.0, 0.0, 0.0, 0.0))
    for short_name in chain:
        controller_data = node.get(short_name)
        if not controller_data:
            continue
        local_location = _vec(controller_data.get("location", (0.0, 0.0, 0.0)))
        local_rotation = _quat(controller_data.get("rotation", (1.0, 0.0, 0.0, 0.0)))
        location = local_location + local_rotation @ location
        rotation = local_rotation @ rotation
    return location, rotation


def export_musicdoll_controller_info(file_name: str, performer=None) -> None:
    """读取 MusicDoll 演奏者状态，导出带 musicdoll 右手格式的 fretDance 控制器信息 JSON。"""
    performer = performer or find_musicdoll_performer()
    if performer is None:
        raise RuntimeError(
            "当前场景中没有找到 MusicDoll 的 fret_dance 演奏者"
            "（需要带 md_name/md_instrument/md_skeleton 的集合，以及骨架上的 fret_dance_controller_data）"
        )

    suffix = performer["suffix"]
    skeleton = performer["skeleton"]
    raw_data = skeleton.get("fret_dance_controller_data")
    if not raw_data:
        raise RuntimeError(f"骨架 {skeleton.name} 上没有 fret_dance_controller_data")
    state_data = json.loads(raw_data)

    bpy.context.view_layer.update()

    root_offset_name = f"controller_root_offset_{suffix}" if suffix else "controller_root_offset"
    root_offset = bpy.data.objects.get(root_offset_name)
    root_offset_inverse = root_offset.matrix_world.inverted() if root_offset else None

    result = _nested_dict()

    # ── 左手：旧格式（位置列表 + ROTATIONS.H_rotation_L） ──
    left_hand = state_data.get("left_hand", {})
    for position_name in _FRET_POSITIONS:
        position_data = left_hand.get(position_name, {})
        for state_key, (section, rotation_state) in _LEFT_STATE_SECTIONS.items():
            node = position_data.get(state_key)
            if not node or "H_L" not in node:
                continue
            hand_local = _vec(node["H_L"].get("location", (0.0, 0.0, 0.0)))
            hand_rotation = _quat(node["H_L"].get("rotation", (1.0, 0.0, 0.0, 0.0)))
            for controller in _LEFT_CONTROLLERS:
                if controller not in node:
                    continue
                local_location = _vec(
                    node[controller].get("location", (0.0, 0.0, 0.0)))
                if controller in _LEFT_CHILDREN_OF_ROOT:
                    position = local_location
                else:
                    position = hand_local + hand_rotation @ local_location
                result[section][position_name][controller] = list(position)
            result["ROTATIONS"]["H_rotation_L"][rotation_state][position_name] = list(
                hand_rotation)

    # ── 指板锚点：P0~P3 与 fretDance 语义相同（按弦点），P4 忽略 ──
    for position_name in _FRET_POSITIONS:
        object_name = f"Fret_{position_name}_{suffix}" if suffix else f"Fret_{position_name}"
        marker = bpy.data.objects.get(object_name)
        if marker is None:
            raise RuntimeError(f"MusicDoll 场景缺少指板锚点物体: {object_name}")
        world_position = marker.matrix_world.translation.copy()
        if root_offset_inverse is not None:
            world_position = root_offset_inverse @ world_position
        result["LEFT_FINGER_POSITIONS"][position_name] = list(world_position)

    # ── 右手：musicdoll 格式（low/end/high，值为 {position, rotation}） ──
    right_hand = state_data.get("right_hand", {})
    for state_value in _RIGHT_STATES:
        node = right_hand.get(state_value)
        if not node or "H_R" not in node:
            continue
        hand_location = _vec(node["H_R"].get("location", (0.0, 0.0, 0.0)))
        hand_rotation = _quat(node["H_R"].get("rotation", (1.0, 0.0, 0.0, 0.0)))
        result["RIGHT_HAND_POSITIONS"][f"Normal_P{state_value}_H_R"] = {
            "position": list(hand_location),
            "rotation": list(hand_rotation),
        }
        # 电吉他 I_R 挂在 T_R 下，指弹/贝斯五根手指都直接挂在 H_R 下，按场景实际父子链合成
        for controller, finger_char in _RIGHT_FINGER_CHARS.items():
            if controller not in node:
                continue
            relative_location, relative_rotation = _compose_relative_pose(
                node, _controller_parent_chain(controller, suffix))
            position = hand_location + hand_rotation @ relative_location
            rotation = hand_rotation @ relative_rotation
            result["RIGHT_HAND_POSITIONS"][f"{finger_char}{state_value}"] = {
                "position": list(position),
                "rotation": list(rotation),
            }

    # ── T_line：电吉他拨弦方向，由弦面横向与品丝方向合成 ──
    p0 = _vec(result["LEFT_FINGER_POSITIONS"]["P0"])
    p1 = _vec(result["LEFT_FINGER_POSITIONS"]["P1"])
    p2 = _vec(result["LEFT_FINGER_POSITIONS"]["P2"])
    across_strings = (p0 - p1).normalized()
    along_frets = (p2 - p0).normalized()
    t_line = (across_strings * 0.85 + along_frets * 0.5).normalized()
    result["RIGHT_HAND_LINES"]["T_line"]["vector"] = list(t_line)

    with open(file_name, "w", encoding="utf-8") as f:
        json.dump(result, f, default=list, indent=4)
    print(f"MusicDoll 控制器信息已导出到 {file_name}")


# 右手状态 -> 控制器信息里的键名别名（musicdoll 导出用 low/end/high，旧格式用 0/end/3）
_RIGHT_STATE_ALIASES = {
    "low": ("low", "0"),
    "end": ("end", "end"),
    "high": ("high", "3"),
}
# 旧格式右手旋转存在 ROTATIONS.H_rotation_R.Normal 下的位置名
_LEGACY_RIGHT_ROTATION_KEYS = {"low": "P0", "end": "Pend", "high": "P3"}


def _pose_from_entry(entry, fallback_rotation=None):
    """解析控制器信息里的一个位姿条目，返回 (位置, 四元数)；无法解析返回 None。"""
    if isinstance(entry, dict) and "position" in entry:
        return _vec(entry["position"]), _quat(
            entry.get("rotation", (1.0, 0.0, 0.0, 0.0)))
    if isinstance(entry, (list, tuple)) and len(entry) >= 3:
        return _vec(entry), _quat(fallback_rotation or (1.0, 0.0, 0.0, 0.0))
    return None


def _relative_to_parent(pose, parent_pose):
    """把同一空间下的位姿换算为相对父级位姿的局部变换；parent_pose 为 None 时原样返回。"""
    if parent_pose is None:
        return pose
    position, rotation = pose
    parent_position, parent_rotation = parent_pose
    inverse = parent_rotation.inverted()
    return inverse @ (position - parent_position), inverse @ rotation


def import_musicdoll_controller_info(file_name: str, performer=None) -> dict:
    """把 fretDance 控制器信息 JSON 写回骨架的 fret_dance_controller_data。

    与 export_musicdoll_controller_info 互逆：左手位置/旋转、Fret_P0~P3 锚点、
    右手 low/end/high 三态（兼容 musicdoll 格式与旧格式右手键名）都会换算回
    MusicDoll 场景使用的相对父级局部变换。场景里不存在的控制器不写入，
    并会清掉状态数据里对应的残留条目。
    返回 {'left': 写入的左手组合数, 'right': 写入的右手状态数, 'warnings': 跳过提示}
    """
    performer = performer or find_musicdoll_performer()
    if performer is None:
        raise RuntimeError(
            "当前场景中没有找到 MusicDoll 的 fret_dance 演奏者"
            "（需要带 md_name/md_instrument/md_skeleton 的集合，以及骨架上的 fret_dance_controller_data）")
    if not os.path.exists(file_name):
        raise FileNotFoundError(f"找不到文件: {file_name}")
    with open(file_name, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError(f"控制器信息格式错误（应为字典）: {file_name}")

    suffix = performer["suffix"]
    skeleton = performer["skeleton"]
    raw_data = skeleton.get("fret_dance_controller_data")
    try:
        state_data = json.loads(raw_data) if raw_data else {}
    except (json.JSONDecodeError, TypeError):
        state_data = {}
    if not isinstance(state_data, dict):
        state_data = {}

    warnings = []
    left_updated = 0
    right_updated = 0

    def object_exists(short_name):
        return bpy.data.objects.get(resolve_musicdoll_name(short_name, suffix)) is not None

    # ── 左手：写回相对父级的局部变换（H_L/HP_L 相对根，手指相对 H_L） ──
    left_hand = state_data.setdefault("left_hand", {})
    rotation_table = (data.get("ROTATIONS") or {}).get("H_rotation_L") or {}
    for position_name in _FRET_POSITIONS:
        for state_key, (section, rotation_state) in _LEFT_STATE_SECTIONS.items():
            section_data = data.get(section)
            if not isinstance(section_data, dict):
                continue
            position_values = section_data.get(position_name)
            if not isinstance(position_values, dict) or "H_L" not in position_values:
                continue
            existing_node = left_hand.get(position_name, {}).get(state_key)
            if not isinstance(existing_node, dict):
                existing_node = {}
            hand_position = _vec(position_values["H_L"])
            hand_rotation_values = (
                rotation_table.get(rotation_state) or {}).get(position_name)
            if hand_rotation_values is not None:
                hand_rotation = _quat(hand_rotation_values)
            else:
                existing_hand = existing_node.get("H_L")
                hand_rotation = (
                    _quat(existing_hand.get("rotation", (1.0, 0.0, 0.0, 0.0)))
                    if isinstance(existing_hand, dict)
                    else Quaternion((1.0, 0.0, 0.0, 0.0)))
            inverse_hand = hand_rotation.inverted()

            node = {}
            for controller in _LEFT_CONTROLLERS:
                if not object_exists(controller):
                    continue
                existing_entry = existing_node.get(controller)
                values = position_values.get(controller)
                if values is not None:
                    position = _vec(values)
                    local_position = (
                        position if controller in _LEFT_CHILDREN_OF_ROOT
                        else inverse_hand @ (position - hand_position))
                    if controller == "H_L":
                        local_rotation = hand_rotation
                    elif isinstance(existing_entry, dict):
                        local_rotation = _quat(
                            existing_entry.get("rotation", (1.0, 0.0, 0.0, 0.0)))
                    else:
                        local_rotation = Quaternion((1.0, 0.0, 0.0, 0.0))
                    node[controller] = {
                        "location": list(local_position),
                        "rotation": list(local_rotation),
                    }
                elif isinstance(existing_entry, dict):
                    node[controller] = existing_entry
            # 保留场景里存在、但当前格式不导出的控制器（如遗留的 TP_L）
            for controller, entry in existing_node.items():
                if (controller not in node and controller not in _LEFT_CONTROLLERS
                        and isinstance(entry, dict) and object_exists(controller)):
                    node[controller] = entry
            left_hand.setdefault(position_name, {})[state_key] = node
            left_updated += 1

    # ── 右手：写回 low/end/high 三态（H_R 相对根，手指按实际父子链换算局部变换） ──
    right_hand = state_data.setdefault("right_hand", {})
    right_positions = data.get("RIGHT_HAND_POSITIONS") or {}
    legacy_right_rotations = (
        (data.get("ROTATIONS") or {}).get("H_rotation_R") or {}).get("Normal") or {}
    for state_key, aliases in _RIGHT_STATE_ALIASES.items():
        existing_node = right_hand.get(state_key)
        if not isinstance(existing_node, dict):
            existing_node = {}
        hand_entry = None
        for alias in aliases:
            hand_entry = right_positions.get(f"Normal_P{alias}_H_R")
            if hand_entry is not None:
                break
        if hand_entry is None:
            continue
        hand_pose = _pose_from_entry(
            hand_entry, legacy_right_rotations.get(_LEGACY_RIGHT_ROTATION_KEYS[state_key]))
        if hand_pose is None:
            warnings.append(f"右手状态 {state_key} 的 H_R 位姿数据格式无法解析，已跳过")
            continue
        hand_position, hand_rotation = hand_pose
        inverse_hand = hand_rotation.inverted()

        # 解析 JSON 里各手指在 H_R 空间下的位姿，供子级链换算使用
        poses = {}
        for controller, finger_char in _RIGHT_FINGER_CHARS.items():
            if not object_exists(controller):
                continue
            entry = None
            for alias in aliases:
                entry = right_positions.get(f"{finger_char}{alias}")
                if entry is not None:
                    break
            if entry is None:
                continue
            pose = _pose_from_entry(entry)
            if pose is None:
                continue
            position, rotation = pose
            poses[controller] = (
                inverse_hand @ (position - hand_position),
                inverse_hand @ rotation,
            )

        node = {}
        if object_exists("H_R"):
            node["H_R"] = {
                "location": list(hand_position),
                "rotation": list(hand_rotation),
            }
        # 按父级链从外到内换算局部变换（电吉他 I_R 挂在 T_R 下）
        for controller in sorted(
                poses, key=lambda name: len(_controller_parent_chain(name, suffix))):
            chain = _controller_parent_chain(controller, suffix)
            parent_pose = poses.get(chain[1]) if len(chain) > 1 else None
            local_position, local_rotation = _relative_to_parent(
                poses[controller], parent_pose)
            node[controller] = {
                "location": list(local_position),
                "rotation": list(local_rotation),
            }
        # 补回 JSON 里没有、但场景中存在且已有记录的控制器
        for controller in _RIGHT_FINGER_CHARS:
            if controller in node or not object_exists(controller):
                continue
            existing_entry = existing_node.get(controller)
            if isinstance(existing_entry, dict):
                node[controller] = existing_entry
        for controller, entry in existing_node.items():
            if (controller not in node and controller != "H_R"
                    and controller not in _RIGHT_FINGER_CHARS
                    and isinstance(entry, dict) and object_exists(controller)):
                node[controller] = entry
        right_hand[state_key] = node
        right_updated += 1

    if left_updated == 0 and right_updated == 0:
        raise ValueError(f"文件中没有可导入的控制器状态数据: {file_name}")

    # ── 指板锚点：LEFT_FINGER_POSITIONS 是 controller_root_offset 局部坐标 ──
    fret_positions = data.get("LEFT_FINGER_POSITIONS") or {}
    root_offset_name = (
        f"controller_root_offset_{suffix}" if suffix else "controller_root_offset")
    root_offset = bpy.data.objects.get(root_offset_name)
    bpy.context.view_layer.update()
    root_matrix = root_offset.matrix_world.copy() if root_offset else None
    for position_name in _FRET_POSITIONS:
        values = fret_positions.get(position_name)
        if values is None:
            continue
        marker_name = (
            f"Fret_{position_name}_{suffix}" if suffix else f"Fret_{position_name}")
        marker = bpy.data.objects.get(marker_name)
        if marker is None:
            warnings.append(f"场景中缺少指板锚点物体 {marker_name}，已跳过")
            continue
        world_position = _vec(values)
        if root_matrix is not None:
            world_position = root_matrix @ world_position
        matrix_world = marker.matrix_world.copy()
        matrix_world.translation = world_position
        marker.matrix_world = matrix_world
    bpy.context.view_layer.update()

    if "instruments" not in state_data:
        state_data["instruments"] = int(get_musicdoll_instrument_type(performer))
    skeleton["fret_dance_controller_data"] = json.dumps(state_data, ensure_ascii=False)
    print(f"MusicDoll 控制器信息已从 {file_name} 写回骨架 {skeleton.name}")
    return {
        "left": left_updated,
        "right": right_updated,
        "warnings": warnings,
    }
