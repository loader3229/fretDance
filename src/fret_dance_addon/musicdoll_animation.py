"""在 MusicDoll 配置的场景中生成/清理手部与弦动画。

MusicDoll 场景的对象名带 ``_{suffix}`` 后缀，控制器位置/旋转是相对父级的局部变换；
弦动画写在演奏者登记的乐器物体上，形态键名带 up / down 方向后缀。

这些函数只处理 MusicDoll 场景，旧版 fretDance 场景仍走 ``make_animation`` 里的原逻辑。
"""
import json

import bpy  # type: ignore
import mathutils  # type: ignore

from .musicdoll_import import find_musicdoll_performer, resolve_musicdoll_name

_IDENTITY_ROTATION = [1.0, 0.0, 0.0, 0.0]
# MusicDoll 的弦形态键只建到 20 品
_MUSICDOLL_MAX_SHAPE_KEY_FRET = 20


# ── fcurve / action 工具（与 MusicDoll 插件一致：同名动作复用，清动画保留驱动器） ──

def get_or_create_action(datablock, action_name):
    anim_data = datablock.animation_data
    if anim_data is None:
        datablock.animation_data_create()
        anim_data = datablock.animation_data
    if anim_data is None:
        return None
    if anim_data.action is not None:
        return anim_data.action
    action = bpy.data.actions.get(action_name)
    if action is None:
        action = bpy.data.actions.new(action_name)
    anim_data.action = action
    return action


def get_or_create_fcurve(datablock, data_path, index=0):
    anim_data = datablock.animation_data
    if anim_data is None or anim_data.action is None:
        return None
    action = anim_data.action
    ensure = getattr(action, "fcurve_ensure_for_datablock", None)
    if ensure is not None:
        return ensure(datablock, data_path, index=index)
    for fcurve in action.fcurves:
        if fcurve.data_path == data_path and fcurve.array_index == index:
            return fcurve
    return action.fcurves.new(data_path, index=index)


def write_fcurve_points(fcurve, keyframes):
    if fcurve is None:
        return
    keyframes = list(keyframes)
    fcurve.keyframe_points.clear()
    if not keyframes:
        fcurve.update()
        return
    points = fcurve.keyframe_points
    points.add(count=len(keyframes))
    for point, (frame, value) in zip(points, keyframes):
        point.co = (float(frame), float(value))
        point.interpolation = 'BEZIER'
        point.handle_left_type = 'VECTOR'
        point.handle_right_type = 'VECTOR'
    fcurve.update()


def _discard_action_if_unused(action):
    if action is None:
        return
    try:
        owners = bpy.data.user_map(subset=[action]).get(action, set())
        for owner in owners:
            if owner.bl_rna.identifier in ('Object', 'Key'):
                return
        bpy.data.actions.remove(action)
    except (RuntimeError, ReferenceError, ValueError):
        pass


def _clear_animation_preserve_drivers(owner):
    """只摘掉关键帧动作与 NLA 轨道，保留物体/形态键上的驱动器。"""
    if owner is None:
        return
    anim_data = getattr(owner, "animation_data", None)
    if anim_data is None:
        return
    discarded_action = anim_data.action
    anim_data.action = None
    for track in list(anim_data.nla_tracks):
        anim_data.nla_tracks.remove(track)
    _discard_action_if_unused(discarded_action)


def _collect_collection_objects(collection, object_names):
    for obj in collection.objects:
        object_names.append(obj.name)
    for child in collection.children:
        _collect_collection_objects(child, object_names)


# ── 手部动画 ─────────────────────────────────────────────────

def _is_musicdoll_frames(frames) -> bool:
    """判断 fingerInfos 的值是不是 MusicDoll 的 {position, rotation} 字典。"""
    for frame_data in frames:
        finger_infos = frame_data.get("fingerInfos") or {}
        for value in finger_infos.values():
            return isinstance(value, dict)
    return True


def _quaternion_from_value(value):
    if len(value) == 4:
        return mathutils.Quaternion([float(x) for x in value])
    return mathutils.Euler([float(x) for x in value], 'XYZ').to_quaternion()


def _to_local_position(position, parent_position, parent_rotation):
    offset = mathutils.Vector([float(x) for x in position]) - mathutils.Vector(
        [float(x) for x in parent_position])
    return list(parent_rotation.inverted() @ offset)


def _convert_left_hand_frame(finger_infos):
    """fretDance 左手帧（世界坐标 + H_rotation_L）→ MusicDoll 局部坐标格式。"""
    hand_position = [float(x) for x in finger_infos["H_L"]]
    hand_rotation = _quaternion_from_value(finger_infos["H_rotation_L"])
    converted = {
        "H_L": {"position": hand_position, "rotation": list(hand_rotation)},
    }
    if "HP_L" in finger_infos:
        converted["HP_L"] = {
            "position": [float(x) for x in finger_infos["HP_L"]],
            "rotation": list(_IDENTITY_ROTATION),
        }
    for controller in ("T_L", "I_L", "M_L", "R_L", "P_L"):
        if controller not in finger_infos:
            continue
        converted[controller] = {
            "position": _to_local_position(
                finger_infos[controller], hand_position, hand_rotation),
            "rotation": list(_IDENTITY_ROTATION),
        }
    return converted


def _convert_right_hand_frame(finger_infos):
    """fretDance 右手帧（世界坐标 + H_rotation_R）→ MusicDoll 局部坐标格式。"""
    hand_position = [float(x) for x in finger_infos["H_R"]]
    hand_rotation = _quaternion_from_value(finger_infos["H_rotation_R"])
    converted = {
        "H_R": {"position": hand_position, "rotation": list(hand_rotation)},
    }
    # 指弹/贝斯的五根手指都直接挂在 H_R 下（电吉他只输出 T_R）
    for controller in ("T_R", "I_R", "M_R", "R_R", "P_R"):
        if controller not in finger_infos:
            continue
        converted[controller] = {
            "position": _to_local_position(
                finger_infos[controller], hand_position, hand_rotation),
            "rotation": list(_IDENTITY_ROTATION),
        }
    return converted


def convert_hand_frames_to_musicdoll(frames):
    """把 fretDance 插件格式的手部动画帧转换成 MusicDoll 格式（已是 MusicDoll 格式则原样返回）。"""
    if not frames or _is_musicdoll_frames(frames):
        return frames
    converted = []
    for frame_data in frames:
        finger_infos = frame_data.get("fingerInfos") or {}
        if "H_rotation_L" in finger_infos:
            new_infos = _convert_left_hand_frame(finger_infos)
        elif "H_rotation_R" in finger_infos:
            new_infos = _convert_right_hand_frame(finger_infos)
        else:
            new_infos = finger_infos
        converted.append({
            "frame": frame_data.get("frame"),
            "fingerInfos": new_infos,
        })
    return converted


def clear_hand_keyframes_musicdoll(collection_short_name: str, performer=None):
    """清除 MusicDoll 场景中某只手控制器集合的关键帧，保留驱动器。"""
    performer = performer or find_musicdoll_performer()
    if performer is None:
        return
    suffix = performer["suffix"]
    collection_name = resolve_musicdoll_name(collection_short_name, suffix)
    collection = bpy.data.collections.get(collection_name)
    if collection is None:
        print(f"Collection '{collection_name}' not found")
        return

    object_names = []
    _collect_collection_objects(collection, object_names)
    for object_name in object_names:
        obj = bpy.data.objects.get(object_name)
        if obj is None:
            continue
        shape_keys = getattr(obj.data, "shape_keys", None) if obj.data else None
        if shape_keys:
            for key_block in shape_keys.key_blocks:
                key_block.value = 0.0
            _clear_animation_preserve_drivers(shape_keys)
        _clear_animation_preserve_drivers(obj)

    try:
        bpy.ops.object.select_all(action='DESELECT')
    except RuntimeError:
        pass


def animate_hand_musicdoll(animation_file: str, performer=None):
    """把 MusicDoll 格式（或旧格式，自动转换）的手部动画写入 MusicDoll 场景。"""
    performer = performer or find_musicdoll_performer()
    if performer is None:
        raise RuntimeError("当前场景不是 MusicDoll 演奏者场景")
    suffix = performer["suffix"]

    with open(animation_file, "r", encoding="utf-8") as f:
        frames = json.load(f)
    if not isinstance(frames, list):
        raise ValueError(f"动画数据格式错误（应为列表）: {animation_file}")
    frames = convert_hand_frames_to_musicdoll(frames)

    channels = {}
    missing_objects = set()
    failed_objects = {}
    total_values = 0

    for frame_data in frames:
        # 保留小数帧，避免截断到整数帧后不同帧落在同一个 x 上
        frame = float(frame_data["frame"])
        finger_infos = frame_data.get("fingerInfos") or {}
        for short_name, value in finger_infos.items():
            total_values += 1
            if not isinstance(value, dict) or "position" not in value or "rotation" not in value:
                failed_objects.setdefault(short_name, "数据不是 {position, rotation} 格式")
                continue
            position = [float(x) for x in value["position"][:3]]
            rotation = [float(x) for x in value["rotation"][:4]]
            if len(position) != 3 or len(rotation) != 4:
                failed_objects.setdefault(short_name, "位置或四元数维度不正确")
                continue
            object_name = resolve_musicdoll_name(short_name, suffix)
            obj = bpy.data.objects.get(object_name)
            if obj is None:
                missing_objects.add(object_name)
                continue
            entry = channels.setdefault(object_name, {
                "location_frames": [], "locations": [],
                "rotation_frames": [], "rotations": [],
                "previous_quaternion": None,
            })
            # 同一控制器相邻帧四元数保持同号，避免旋转插值绕远路
            previous = entry["previous_quaternion"]
            if previous is not None and sum(a * b for a, b in zip(previous, rotation)) < 0:
                rotation = [-x for x in rotation]
            entry["previous_quaternion"] = rotation
            entry["location_frames"].append(frame)
            entry["locations"].append(position)
            entry["rotation_frames"].append(frame)
            entry["rotations"].append(rotation)

    written_values = 0
    last_frame = None
    for object_name, entry in channels.items():
        obj = bpy.data.objects.get(object_name)
        if obj is None:
            continue
        try:
            if obj.animation_data is None:
                obj.animation_data_create()
            get_or_create_action(obj, f"{object_name}_anim")
            for axis in range(3):
                fcurve = get_or_create_fcurve(obj, "location", index=axis)
                write_fcurve_points(fcurve, zip(
                    entry["location_frames"],
                    [location[axis] for location in entry["locations"]]))
            obj.rotation_mode = 'QUATERNION'
            for axis in range(4):
                fcurve = get_or_create_fcurve(obj, "rotation_quaternion", index=axis)
                write_fcurve_points(fcurve, zip(
                    entry["rotation_frames"],
                    [quaternion[axis] for quaternion in entry["rotations"]]))
            written_values += 1
            entry_last_frame = max(entry["location_frames"])
            if last_frame is None or entry_last_frame > last_frame:
                last_frame = entry_last_frame
        except Exception as e:
            failed_objects.setdefault(object_name, str(e))

    if missing_objects:
        print(f"警告: 以下控制器物体在场景中不存在，已跳过其动画: {', '.join(sorted(missing_objects))}")
    if failed_objects:
        detail = "; ".join(f"{name}: {error}" for name, error in sorted(failed_objects.items()))
        print(f"警告: 以下控制器写入关键帧失败: {detail}")
    if total_values > 0 and written_values == 0:
        if missing_objects:
            raise RuntimeError(
                f"动画数据中的所有控制器在场景中都不存在: {', '.join(sorted(missing_objects))}")
        raise RuntimeError("所有控制器的动画关键帧写入均失败")

    return {
        "frames": len(frames),
        "written": written_values,
        "missing": sorted(missing_objects),
        "failed": failed_objects,
        "last_frame": last_frame,
    }


# ── 弦动画 ───────────────────────────────────────────────────

def _resolve_musicdoll_instrument(performer):
    instrument = performer.get("instrument") if performer else None
    if instrument is not None:
        return instrument
    # 集合上没有 md_instrument_obj 时，MusicDoll 场景把乐器记在 md_target_instrument 上
    scene_instrument = bpy.context.scene.get("md_target_instrument")
    if isinstance(scene_instrument, bpy.types.Object):
        return scene_instrument
    suffix = performer.get("suffix", "") if performer else ""
    candidates = []
    if suffix:
        candidates.append(f"Hippo_Guitar_{suffix}")
    candidates.extend(["guitar", "bass"])
    for name in candidates:
        obj = bpy.data.objects.get(name)
        if obj is not None:
            return obj
    return None


def _string_shape_key_candidates(string_index: int, fret: int, is_up_direction: bool):
    """依次尝试：带方向后缀 → 不带后缀 → 20 品回退（对齐旧插件行为）。"""
    direction_suffix = "up" if is_up_direction else "down"
    base_name = f"s{string_index}fret{fret}"
    candidates = [f"{base_name}{direction_suffix}", base_name]
    if fret != _MUSICDOLL_MAX_SHAPE_KEY_FRET:
        candidates.extend([
            f"s{string_index}fret{_MUSICDOLL_MAX_SHAPE_KEY_FRET}{direction_suffix}",
            f"s{string_index}fret{_MUSICDOLL_MAX_SHAPE_KEY_FRET}",
        ])
    return candidates


def clear_string_animation_musicdoll(performer=None):
    """清除 MusicDoll 目标乐器上的弦形态键动画（保留形态键与驱动器）。"""
    performer = performer or find_musicdoll_performer()
    instrument = _resolve_musicdoll_instrument(performer)
    if instrument is None:
        raise RuntimeError("找不到 MusicDoll 目标乐器（演奏者集合的 md_instrument_obj）")
    shape_keys = getattr(instrument.data, "shape_keys", None)
    if not shape_keys:
        raise RuntimeError(f"目标乐器 {instrument.name} 上没有 shape key")

    for key_block in shape_keys.key_blocks:
        key_block.value = 0.0
    _clear_animation_preserve_drivers(shape_keys)

    if "is_vib" in instrument:
        instrument["is_vib"] = 0.0
        anim_data = instrument.animation_data
        if anim_data and anim_data.action:
            for fcurve in anim_data.action.fcurves:
                if '["is_vib"]' in fcurve.data_path:
                    fcurve.keyframe_points.clear()
                    fcurve.update()
    return [instrument.name]


def animate_string_musicdoll(string_recorder: str, performer=None):
    """把弦振动记录写入 MusicDoll 目标乐器的形态键（兼容旧格式弦记录）。"""
    performer = performer or find_musicdoll_performer()
    instrument = _resolve_musicdoll_instrument(performer)
    if instrument is None:
        raise RuntimeError("找不到 MusicDoll 目标乐器（演奏者集合的 md_instrument_obj）")
    shape_keys = getattr(instrument.data, "shape_keys", None)
    if not shape_keys:
        raise RuntimeError(f"目标乐器 {instrument.name} 上没有 shape key")

    with open(string_recorder, "r", encoding="utf-8") as f:
        records = json.load(f)
    if not isinstance(records, list):
        raise ValueError(f"弦动画数据格式错误（应为列表）: {string_recorder}")

    key_blocks = shape_keys.key_blocks
    channels = {}
    is_vib_frames = []
    is_vib_values = []
    missing_names = set()
    failed_objects = {}
    total_values = 0

    for record in records:
        frame = record.get("frame")
        if frame is None:
            continue
        total_values += 1
        try:
            # 保留小数帧，避免截断到整数帧后不同帧落在同一个 x 上
            frame_number = float(frame)
            string_index = int(record.get("stringIndex", 0))
            fret = int(record.get("fret", 0))
            influence = float(record.get("influence", 0.0))
            is_up_direction = bool(record.get("isUpDirection", True))
        except (TypeError, ValueError) as e:
            failed_objects.setdefault(str(frame), str(e))
            continue

        shape_key_name = None
        for candidate in _string_shape_key_candidates(
                string_index, fret, is_up_direction):
            if candidate in key_blocks:
                shape_key_name = candidate
                break
        if shape_key_name is None:
            missing_names.add(f"s{string_index}fret{fret}")
            continue

        entry = channels.setdefault(shape_key_name, {"frames": [], "values": []})
        entry["frames"].append(frame_number)
        entry["values"].append(influence)
        is_vib_frames.append(frame_number)
        is_vib_values.append(influence)

    written_keyframes = 0
    last_frame = None
    try:
        if shape_keys.animation_data is None:
            shape_keys.animation_data_create()
        get_or_create_action(shape_keys, f"{instrument.name}_string_shape_keys")
        for shape_key_name in sorted(channels):
            entry = channels[shape_key_name]
            fcurve = get_or_create_fcurve(
                shape_keys, f'key_blocks["{shape_key_name}"].value')
            write_fcurve_points(fcurve, zip(entry["frames"], entry["values"]))
            written_keyframes += len(entry["frames"])
            entry_last_frame = max(entry["frames"])
            if last_frame is None or entry_last_frame > last_frame:
                last_frame = entry_last_frame
    except Exception as e:
        failed_objects.setdefault(instrument.name, str(e))

    if "is_vib" in instrument and is_vib_frames:
        try:
            if instrument.animation_data is None:
                instrument.animation_data_create()
            get_or_create_action(instrument, f"{instrument.name}_is_vib")
            vib_fcurve = get_or_create_fcurve(instrument, '["is_vib"]')
            write_fcurve_points(vib_fcurve, zip(is_vib_frames, is_vib_values))
        except Exception as e:
            failed_objects.setdefault(f"{instrument.name}:is_vib", str(e))

    if missing_names:
        print(f"警告: 以下弦形态键在目标乐器上不存在，已跳过: {', '.join(sorted(missing_names))}")
    if failed_objects:
        detail = "; ".join(f"{name}: {error}" for name, error in sorted(failed_objects.items()))
        print(f"警告: 以下弦动画写入关键帧失败: {detail}")
    if total_values > 0 and written_keyframes == 0 and not failed_objects:
        raise RuntimeError(
            f"所有弦动画关键帧都未能写入（目标乐器 {instrument.name} 上缺少对应形态键）")

    return {
        "frames": len(records),
        "written": written_keyframes,
        "missing": sorted(missing_names),
        "failed": failed_objects,
        "last_frame": last_frame,
    }
