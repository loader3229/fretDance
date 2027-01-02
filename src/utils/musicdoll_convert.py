"""把 fretDance 插件格式的动画产物转换为 MusicDoll 插件可直接播放的格式。

支持电吉他与指弹吉他/贝斯的手部动画与弦振动：

- 手部动画：每帧 ``fingerInfos`` 的每个控制器改写为
  ``{"position": [...], "rotation": [...]}``；位置换算成相对父级的局部坐标
  （右手五根手指都按 H_R 的局部坐标写出）；
  ``H_rotation_L/R`` 合并到 ``H_L/H_R`` 的 rotation；
  ``TP_L``、``H_rotation_L/R`` 等 MusicDoll 场景中不存在的控制器会被去掉。
- 弦振动：沿用弦记录，补上 ``isUpDirection``（缺省 True）；MusicDoll 只建了
  fret 0~20 的形态键，超出的 fret 按旧插件的回退逻辑钳到 20。
"""
import json
from pathlib import Path
from typing import Any, Dict

import numpy as np

from .utils import rotation_to_quaternion

# MusicDoll 的 make_string_shape_keys 只生成 0~20 品
MUSICDOLL_MAX_SHAPE_KEY_FRET = 20
_IDENTITY_ROTATION = [1.0, 0.0, 0.0, 0.0]


def _conjugate(quaternion):
    return np.array(
        [quaternion[0], -quaternion[1], -quaternion[2], -quaternion[3]],
        dtype=float,
    )


def _rotate_vector(quaternion, vector):
    """用单位四元数旋转向量（四元数顺序 [w, x, y, z]）。"""
    q = np.asarray(quaternion, dtype=float)
    q = q / np.linalg.norm(q)
    w, x, y, z = q
    u = np.array([x, y, z], dtype=float)
    v = np.asarray(vector, dtype=float)
    return v + 2.0 * w * np.cross(u, v) + 2.0 * np.cross(u, np.cross(u, v))


def _to_local_position(position, parent_position, parent_rotation):
    """把同一坐标系下的位置换算成相对父级的局部位置。"""
    offset = np.asarray(position, dtype=float) - np.asarray(parent_position, dtype=float)
    return _rotate_vector(_conjugate(parent_rotation), offset).tolist()


def _convert_left_hand_frame(finger_infos: Dict[str, Any]) -> Dict[str, Dict[str, list]]:
    hand_position = np.asarray(finger_infos["H_L"], dtype=float)
    hand_rotation = np.asarray(
        rotation_to_quaternion(finger_infos["H_rotation_L"]), dtype=float)
    converted = {
        "H_L": {
            "position": hand_position.tolist(),
            "rotation": hand_rotation.tolist(),
        }
    }
    if "HP_L" in finger_infos:
        converted["HP_L"] = {
            "position": list(finger_infos["HP_L"]),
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


def _convert_right_hand_frame(finger_infos: Dict[str, Any]) -> Dict[str, Dict[str, list]]:
    hand_position = np.asarray(finger_infos["H_R"], dtype=float)
    hand_rotation = np.asarray(
        rotation_to_quaternion(finger_infos["H_rotation_R"]), dtype=float)
    converted = {
        "H_R": {
            "position": hand_position.tolist(),
            "rotation": hand_rotation.tolist(),
        }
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


def _convert_hand_animation(source_file: str, target_file: str, convert_frame) -> None:
    with open(source_file, "r", encoding="utf-8") as f:
        frames = json.load(f)
    converted = [
        {
            "frame": frame_data["frame"],
            "fingerInfos": convert_frame(frame_data["fingerInfos"]),
        }
        for frame_data in frames
    ]
    with open(target_file, "w", encoding="utf-8") as f:
        json.dump(converted, f, indent=4)


def convert_string_recorder(source_file: str, target_file: str) -> None:
    with open(source_file, "r", encoding="utf-8") as f:
        records = json.load(f)
    converted = []
    for record in records:
        converted_record = dict(record)
        converted_record["isUpDirection"] = bool(record.get("isUpDirection", True))
        if "fret" in record:
            converted_record["fret"] = min(
                int(record["fret"]), MUSICDOLL_MAX_SHAPE_KEY_FRET)
        converted.append(converted_record)
    with open(target_file, "w", encoding="utf-8") as f:
        json.dump(converted, f, indent=4)


def _musicdoll_output_path(source_path: str) -> Path:
    path = Path(source_path)
    return path.with_name(f"{path.stem}_musicdoll{path.suffix}")


def convert_animation_to_musicdoll(
    left_hand_animation_file: str,
    right_hand_animation_file: str,
    guitar_string_recorder_file: str,
    animation_config_file: str,
) -> Dict[str, str]:
    """生成 MusicDoll 格式的手部动画与弦振动，返回各产物路径。"""
    left_target = _musicdoll_output_path(left_hand_animation_file)
    right_target = _musicdoll_output_path(right_hand_animation_file)
    string_target = _musicdoll_output_path(guitar_string_recorder_file)
    # 插件现在直接读旧配置并自动转换，不再生成 *_animation_config_musicdoll.json
    # config_target = _musicdoll_output_path(animation_config_file)

    _convert_hand_animation(
        left_hand_animation_file, str(left_target), _convert_left_hand_frame)
    _convert_hand_animation(
        right_hand_animation_file, str(right_target), _convert_right_hand_frame)
    convert_string_recorder(guitar_string_recorder_file, str(string_target))

    # musicdoll_config = {
    #     "guitar_string_recorder_file": str(string_target),
    #     "left_hand_animation_file": str(left_target),
    #     "right_hand_animation_file": str(right_target),
    # }
    # with open(config_target, "w", encoding="utf-8") as f:
    #     json.dump(musicdoll_config, f, indent=4)

    return {
        "musicdoll_left_hand_animation_file": str(left_target),
        "musicdoll_right_hand_animation_file": str(right_target),
        "musicdoll_guitar_string_recorder_file": str(string_target),
        # "musicdoll_animation_config_file": str(config_target),
    }
