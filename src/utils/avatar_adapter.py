"""Avatar controller-data compatibility layer.

The repository ships controller-info JSON files in several older layouts while
the animation code expects the newer, normalized key names (e.g.
``Normal_P0_H_R``, ``tp0``, ``pend``). This module loads any supported layout
and fills in the normalized keys, falling back to sensible equivalents when a
piece of data is missing, instead of letting the pipeline raise ``KeyError``.

It also exposes :func:`supports_barre`, used to decide whether the dedicated
barre interpolation is available for an avatar.
"""
import json
import warnings
from typing import Any, Dict

from .paths import controller_info_path
from .utils import euler_to_quaternion

# Finger/hand groups whose "0 / 3 / end" poses are normalized below.
_POSE_GROUPS = ("p", "i", "m", "a", "ch", "h")

# Cache of normalized data, keyed by avatar name (the same file is otherwise
# re-read for every note during pick generation).
_CACHE: Dict[str, Dict[str, Any]] = {}


def _first_present(source: Dict[str, Any], *keys: str) -> Any:
    """Return the first value whose key exists in ``source`` (may be falsy)."""
    for key in keys:
        if key in source:
            return source[key]
    return None


def _normalize_right_hand_positions(data: Dict[str, Any]) -> None:
    rhp = data.setdefault("RIGHT_HAND_POSITIONS", {})

    # Hand (palm) positions and IK pivots.
    hand_map = {
        "Normal_P0_H_R": ("h0",),
        "Normal_P3_H_R": ("h3",),
        "Normal_Pend_H_R": ("h_end",),
        "Normal_P0_HP_R": ("P0_HP_R",),
        "Normal_P3_HP_R": ("P3_HP_R",),
        "Normal_Pend_HP_R": ("P3_HP_R", "P0_HP_R"),
        "tp0": ("P0_TP_R",),
        "tp3": ("P3_TP_R",),
        "tpend": ("P3_TP_R", "P0_TP_R"),
    }
    for target, candidates in hand_map.items():
        if target not in rhp:
            value = _first_present(rhp, *candidates)
            if value is not None:
                rhp[target] = value
            else:
                warnings.warn(
                    f"controller data is missing {target} and no fallback "
                    f"source {candidates} was found",
                    stacklevel=3,
                )

    # Per-finger poses: old layout uses "<g>_end" for the end pose.
    for group in _POSE_GROUPS:
        mapping = {
            f"{group}0": (f"{group}0",),
            f"{group}3": (f"{group}3",),
            f"{group}end": (f"{group}_end",),
        }
        for target, candidates in mapping.items():
            if target not in rhp:
                value = _first_present(rhp, *candidates)
                if value is not None:
                    rhp[target] = value


def _line_vector(lines: Dict[str, Any], key: str) -> Any:
    node = lines.get(key)
    if isinstance(node, dict) and "vector" in node:
        return node["vector"]
    return None


def _normalize_right_hand_lines(data: Dict[str, Any]) -> None:
    lines = data.setdefault("RIGHT_HAND_LINES", {})

    # Fallback direction sources available in the oldest layouts.
    move_vector = _line_vector(lines, "string_move_direction")
    surface_vector = _line_vector(lines, "guitar_surface")

    # target line key -> candidate source keys, plus a generic fallback vector.
    line_map = {
        "right_hand_normal_p0": (["right_hand_normal_p0", "H_line"], surface_vector),
        "right_hand_normal_p3": (["right_hand_normal_p3", "H_line"], surface_vector),
        "right_finger_direct_p0": (["right_finger_direct_p0", "I_line"], move_vector),
        "right_finger_direct_p3": (["right_finger_direct_p3", "R_line"], move_vector),
        "right_thumb_direct_p0": (["right_thumb_direct_p0", "T_line"], move_vector),
        "right_thumb_direct_p3": (["right_thumb_direct_p3", "T_line"], move_vector),
        "T_line": (["T_line"], move_vector),
    }
    for target, (candidates, fallback) in line_map.items():
        if target in lines:
            continue
        # Resolve candidate nodes through their "vector" field, then fall back.
        vector = None
        for candidate in candidates:
            vector = _line_vector(lines, candidate)
            if vector is not None:
                break
        if vector is None:
            vector = fallback
        if vector is not None:
            lines[target] = {"vector": vector}
        else:
            warnings.warn(
                f"controller data is unable to build direction line {target}",
                stacklevel=3,
            )


def _normalize_rotations(data: Dict[str, Any]) -> None:
    rotations = data.setdefault("ROTATIONS", {})
    if data.get("_right_hand_format") != "musicdoll":
        right_rotation = rotations.setdefault("H_rotation_R", {})
        normal = right_rotation.setdefault("Normal", {})

        # The animation code reads P0 / P3 / Pend; older files may only have P0.
        if "P0" not in normal:
            warnings.warn("right-hand rotation has no P0 pose", stacklevel=3)
        normal.setdefault("P3", normal.get("P0"))
        normal.setdefault("Pend", normal.get("P3", normal.get("P0")))

    # 旧角色数据里的旋转是 Blender 的 XYZ 欧拉角（3 个元素），统一转为四元数 [w, x, y, z]，
    # 使下游所有旋转插值都使用四元数 slerp
    for controller in rotations.values():
        if not isinstance(controller, dict):
            continue
        for poses in controller.values():
            if not isinstance(poses, dict):
                continue
            for pose_name, value in list(poses.items()):
                if isinstance(value, (list, tuple)) and len(value) == 3:
                    poses[pose_name] = euler_to_quaternion(value).tolist()


def _detect_right_hand_format(data: Dict[str, Any]) -> str:
    """根据原始数据键名判断右手数据布局。"""
    rhp = data.get("RIGHT_HAND_POSITIONS") or {}
    # MusicDoll 格式使用 low/end/high 状态名，值带 position/rotation
    if "Normal_Plow_H_R" in rhp or "Normal_Phigh_H_R" in rhp:
        return "musicdoll"
    if "Normal_P0_H_R" in rhp:
        return "new"
    lines = data.get("RIGHT_HAND_LINES") or {}
    if lines.get("right_hand_normal_p0"):
        return "legacy_2025"
    if "T_ball" in rhp:
        return "old_ball"
    return "legacy_2024"


def get_right_hand_format(data: Dict[str, Any]) -> str:
    """返回右手数据布局；规范化后的数据会保留原始布局信息。"""
    return data.get("_right_hand_format") or _detect_right_hand_format(data)


def is_legacy_avatar(avatar: str) -> bool:
    """判断角色原始数据是否缺少新版右手键名（用于 CLI 展示旧版本标记）。"""
    if avatar not in _CACHE:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            load_avatar_data(avatar)
    return bool(_CACHE[avatar].get("_is_legacy_avatar", False))


def supports_barre(data: Dict[str, Any]) -> bool:
    """Return True when the dedicated barre interpolation is usable.

    ``twiceLerpBarreFingers`` requires an ``I_L`` pose inside every barre
    position node. Avatars without the full barre data fall back to normal
    finger interpolation.
    """
    barre = data.get("BARRE_LEFT_HAND_POSITIONS")
    if not isinstance(barre, dict) or not barre:
        return False
    for node in barre.values():
        if not isinstance(node, dict) or "I_L" not in node:
            return False
    return True


def load_avatar_data(avatar: str) -> Dict[str, Any]:
    """Load and normalize the controller-info data for ``avatar``."""
    if avatar in _CACHE:
        return _CACHE[avatar]

    path = controller_info_path(avatar)
    if not path.exists():
        raise FileNotFoundError(
            f"controller info for avatar '{avatar}' not found: {path}. "
            f"Available files are in {path.parent}"
        )

    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)

    if not data:
        raise ValueError(f"角色数据为空：{path}")

    # 必须在规范化之前记录原始布局，否则补全的 Normal_* 键会掩盖旧格式
    rhp = data.get("RIGHT_HAND_POSITIONS") or {}
    right_hand_format = _detect_right_hand_format(data)
    data["_right_hand_format"] = right_hand_format
    data["_is_legacy_avatar"] = (
        right_hand_format not in ("new", "musicdoll")
        and "Normal_P0_H_R" not in rhp and "Normal_P3_H_R" not in rhp
    )

    if right_hand_format == "musicdoll":
        # musicdoll 右手数据自带 position/rotation 字典，不需要旧键名补全
        _normalize_rotations(data)
    else:
        _normalize_right_hand_positions(data)
        _normalize_right_hand_lines(data)
        _normalize_rotations(data)

    _CACHE[avatar] = data
    return data
