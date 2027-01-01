"""在 MusicDoll 场景中设置/加载左右手状态。

MusicDoll 把状态存在骨架自定义属性 ``fret_dance_controller_data`` 的 JSON 里：
- ``left_hand[P0..P4][NORMAL/OUTER/INNER/BARRE][控制器]`` = ``{"location": [...], "rotation": [w,x,y,z]}``
- ``right_hand[low/end/high/release/up/down][控制器]`` = 同上

值为相对父级的局部变换。这里处理 fretDance 使用的 P0~P3（P4 保持不动）。
"""
import json

import bpy  # type: ignore

from .musicdoll_animation import resolve_musicdoll_name
from .musicdoll_import import (
    find_musicdoll_performer, get_musicdoll_instrument_type,
    is_musicdoll_electric_guitar)

LEFT_HAND_CONTROLLERS = ("H_L", "HP_L", "T_L", "I_L", "M_L", "R_L", "P_L")
RIGHT_HAND_CONTROLLERS = ("H_R", "T_R", "I_R", "M_R", "R_R", "P_R")
# fretDance 面板右手状态值 -> MusicDoll 状态键
RIGHT_HAND_STATE_MAP = {
    "0": "low",
    "end": "end",
    "3": "high",
    "low": "low",
    "high": "high",
    "release": "release",
    "up": "up",
    "down": "down",
}
VIBRATO_RIGHT_HAND_STATES = ("release", "up", "down")


def _get_data(skeleton):
    raw = skeleton.get("fret_dance_controller_data")
    if not raw:
        return {}
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _set_data(skeleton, data):
    skeleton["fret_dance_controller_data"] = json.dumps(data, ensure_ascii=False)


def _read_controller(suffix, controller_name):
    ctrl = bpy.data.objects.get(resolve_musicdoll_name(controller_name, suffix))
    if ctrl is None:
        return {"location": [0.0, 0.0, 0.0], "rotation": [1.0, 0.0, 0.0, 0.0]}
    if ctrl.rotation_mode == "QUATERNION":
        quaternion = ctrl.rotation_quaternion
    else:
        quaternion = ctrl.rotation_euler.to_quaternion()
    return {
        "location": [ctrl.location.x, ctrl.location.y, ctrl.location.z],
        "rotation": [quaternion.w, quaternion.x, quaternion.y, quaternion.z],
    }


def _write_controller(suffix, controller_name, controller_data):
    ctrl = bpy.data.objects.get(resolve_musicdoll_name(controller_name, suffix))
    if ctrl is None:
        return False
    location = controller_data.get("location", [0.0, 0.0, 0.0])
    rotation = controller_data.get("rotation", [1.0, 0.0, 0.0, 0.0])
    ctrl.location = (location[0], location[1], location[2])
    ctrl.rotation_mode = "QUATERNION"
    ctrl.rotation_quaternion = (rotation[0], rotation[1], rotation[2], rotation[3])
    return True


def _update_settings(data, performer):
    data["instruments"] = int(get_musicdoll_instrument_type(performer))
    skeleton = performer["skeleton"]
    vibrato = skeleton.get("fret_dance_use_vibrato_bar")
    if vibrato is None:
        vibrato = bool(data.get("use_vibrato_bar", False))
    data["use_vibrato_bar"] = bool(vibrato)


def resolve_right_hand_state_key(selector: str, performer) -> str:
    """把面板右手状态值转换为 MusicDoll 状态键，并校验当前角色是否支持。"""
    state_key = RIGHT_HAND_STATE_MAP.get(selector)
    if state_key is None:
        raise ValueError(f"无效的右手状态: {selector}")
    if state_key in VIBRATO_RIGHT_HAND_STATES and not is_musicdoll_electric_guitar(performer):
        raise ValueError("当前 MusicDoll 角色不是电吉他，不支持 release/up/down 状态")
    return state_key


def set_musicdoll_left_hand_state(position_name: str, state_name: str, performer=None):
    """把当前左手控制器姿态写入骨架状态数据（state_name 为 NORMAL/OUTER/INNER/BARRE）。"""
    performer = performer or find_musicdoll_performer()
    if performer is None:
        raise RuntimeError("当前场景不是 MusicDoll 演奏者场景")
    suffix = performer["suffix"]
    skeleton = performer["skeleton"]
    data = _get_data(skeleton)
    left_hand = data.setdefault("left_hand", {})
    position_data = left_hand.setdefault(position_name, {})
    state_data = position_data.setdefault(state_name, {})
    for controller_name in LEFT_HAND_CONTROLLERS:
        state_data[controller_name] = _read_controller(suffix, controller_name)
    _update_settings(data, performer)
    _set_data(skeleton, data)
    return len(LEFT_HAND_CONTROLLERS)


def load_musicdoll_left_hand_state(position_name: str, state_name: str, performer=None):
    """从骨架状态数据读取左手状态并应用到控制器。"""
    performer = performer or find_musicdoll_performer()
    if performer is None:
        raise RuntimeError("当前场景不是 MusicDoll 演奏者场景")
    suffix = performer["suffix"]
    skeleton = performer["skeleton"]
    data = _get_data(skeleton)
    state_data = data.get("left_hand", {}).get(position_name, {}).get(state_name)
    if not isinstance(state_data, dict):
        raise RuntimeError(
            f"MusicDoll 状态数据里不存在 left_hand.{position_name}.{state_name}")
    loaded = 0
    for controller_name in LEFT_HAND_CONTROLLERS:
        controller_data = state_data.get(controller_name)
        if controller_data is None:
            continue
        if _write_controller(suffix, controller_name, controller_data):
            loaded += 1
    return loaded


def set_musicdoll_right_hand_state(state_selector: str, performer=None):
    """把当前右手控制器姿态写入骨架状态数据。"""
    performer = performer or find_musicdoll_performer()
    if performer is None:
        raise RuntimeError("当前场景不是 MusicDoll 演奏者场景")
    state_key = resolve_right_hand_state_key(state_selector, performer)
    suffix = performer["suffix"]
    skeleton = performer["skeleton"]
    data = _get_data(skeleton)
    right_hand = data.setdefault("right_hand", {})
    # HP_R / right_elbow 属于极向量侧控件，清掉旧状态里残留的记录
    for saved_state_data in right_hand.values():
        if isinstance(saved_state_data, dict):
            saved_state_data.pop("HP_R", None)
            saved_state_data.pop("right_elbow", None)
    state_data = right_hand.setdefault(state_key, {})
    for controller_name in RIGHT_HAND_CONTROLLERS:
        state_data[controller_name] = _read_controller(suffix, controller_name)
    _update_settings(data, performer)
    _set_data(skeleton, data)
    return len(RIGHT_HAND_CONTROLLERS)


def load_musicdoll_right_hand_state(state_selector: str, performer=None):
    """从骨架状态数据读取右手状态并应用到控制器。"""
    performer = performer or find_musicdoll_performer()
    if performer is None:
        raise RuntimeError("当前场景不是 MusicDoll 演奏者场景")
    state_key = resolve_right_hand_state_key(state_selector, performer)
    suffix = performer["suffix"]
    skeleton = performer["skeleton"]
    data = _get_data(skeleton)
    state_data = data.get("right_hand", {}).get(state_key)
    if not isinstance(state_data, dict):
        raise RuntimeError(f"MusicDoll 状态数据里不存在 right_hand.{state_key}")
    loaded = 0
    for controller_name in RIGHT_HAND_CONTROLLERS:
        controller_data = state_data.get(controller_name)
        if controller_data is None:
            continue
        if _write_controller(suffix, controller_name, controller_data):
            loaded += 1
    return loaded
