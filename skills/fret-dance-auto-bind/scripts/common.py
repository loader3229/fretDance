"""fretDance 自动绑定脚本的公共工具。

所有脚本既可以无头运行：

    blender -b <模型.blend> --factory-startup -P <脚本>.py -- <参数>

也可以被 Blender MCP 直接 import 后调用 main([...])。
"""

import importlib
import os
import sys

import bpy  # type: ignore
from mathutils import Matrix  # type: ignore

ADDON_MODULE = "fret_dance_addon"

INSTRUMENT_ALIASES = {
    "finger": 0,
    "finger_style": 0,
    "finger_style_guitar": 0,
    "指弹": 0,
    "指弹吉他": 0,
    "electric": 1,
    "electric_guitar": 1,
    "电吉他": 1,
    "bass": 2,
    "贝斯": 2,
}

INSTRUMENT_LABELS = {0: "指弹吉他", 1: "电吉他", 2: "贝斯"}

# mmd2blender 依赖的关键骨骼，缺任何一根都不应继续
REQUIRED_BONES = ["腕.L", "腕.R", "ひじ.L", "ひじ.R", "手首.L", "手首.R", "肩.L", "肩.R"]

# 探测时按这些关键词列出候选骨，方便非标准骨架人工确认
BONE_HINTS = ["腕", "ひじ", "手首", "肩", "首", "上半身"]


def split_argv(argv=None):
    """取 `--` 之后的参数；MCP 直接调用 main([...]) 时原样返回。"""
    if argv is not None:
        return list(argv)
    if "--" in sys.argv:
        return sys.argv[sys.argv.index("--") + 1:]
    return []


def ensure_addon(addon_path=None):
    """确保插件已加载。addon_path 指向仓库的 src 目录时可直接从源码加载。"""
    if ADDON_MODULE in bpy.context.preferences.addons:
        return
    if addon_path:
        src_dir = os.path.abspath(addon_path)
        if src_dir not in sys.path:
            sys.path.append(src_dir)
        importlib.import_module(ADDON_MODULE).register()
        return
    bpy.ops.preferences.addon_enable(module=ADDON_MODULE)


def parse_instrument(value):
    key = str(value).strip().lower()
    if key in INSTRUMENT_ALIASES:
        return INSTRUMENT_ALIASES[key]
    if key.isdigit() and int(key) in INSTRUMENT_LABELS:
        return int(key)
    raise SystemExit(f"未知乐器类型: {value}（可用 finger / electric / bass）")


def scene_instrument():
    value = getattr(bpy.context.scene, "fret_dance_instruments", None)
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def instruments_enum(instrument_id):
    from fret_dance_addon.base_states import Instruments

    return Instruments(instrument_id)


def make_base_state(instrument_id):
    from fret_dance_addon.base_states import BaseState

    return BaseState(instruments_enum(instrument_id))


def find_armature(name=None):
    if name:
        obj = bpy.data.objects.get(name)
        return obj if obj is not None and obj.type == "ARMATURE" else None
    armatures = [obj for obj in bpy.data.objects if obj.type == "ARMATURE"]
    if len(armatures) == 1:
        return armatures[0]
    active = bpy.context.view_layer.objects.active
    if active is not None and active.type == "ARMATURE":
        return active
    return None


def find_guitar(name=None):
    return bpy.data.objects.get(name) if name else None


def ensure_object_mode():
    obj = bpy.context.view_layer.objects.active
    if obj is not None and obj.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def activate(obj):
    """设为活动且唯一选中对象；mmd2blender 依赖 active object。"""
    ensure_object_mode()
    for selected in list(bpy.context.selected_objects):
        selected.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


FINGER_BONE_PREFIX = {
    "T": "親指２",
    "I": "人指３",
    "M": "中指３",
    "R": "薬指３",
    "P": "小指３",
}


def wrist_bone_name(side):
    """手臂 IK 链的末端骨骼（肘→腕），它的尾端就是手腕位置。"""
    return f"MCH_ひじ.{side}"


def pose_head(armature, bone_name):
    pose_bone = armature.pose.bones.get(bone_name)
    return None if pose_bone is None else armature.matrix_world @ pose_bone.head


def pose_tail(armature, bone_name):
    pose_bone = armature.pose.bones.get(bone_name)
    return None if pose_bone is None else armature.matrix_world @ pose_bone.tail


def controller_target_bone(name):
    """控制器名 → 应贴合的骨骼。H/旋转控制器贴手腕，手指控制器贴对应指尖。"""
    if name.startswith("H_") and "_rotation" not in name:
        return wrist_bone_name(name[-1])
    if len(name) == 3 and name[1] == "_" and name[0] in FINGER_BONE_PREFIX:
        return f"{FINGER_BONE_PREFIX[name[0]]}.{name[-1]}"
    return None


def hand_targets(base_state):
    """按乐器类型列出需要贴合骨骼的控制器；电吉他右手只有 H_R / H_rotation_R / T_R。"""
    targets = []
    groups = [
        dict(base_state.left_hand_controllers, **base_state.left_finger_controllers),
        dict(base_state.right_hand_controllers, **base_state.right_finger_controllers),
    ]
    for group in groups:
        for name in group.values():
            bone = controller_target_bone(name)
            if bone:
                targets.append({"object": name, "bone": bone})
    for name in base_state.hand_rotation_controllers.values():
        targets.append({"object": name, "bone": wrist_bone_name(name[-1])})
    return targets


def hand_alignment_errors(armature, base_state):
    """返回每个手部控制器与目标骨骼尾端的距离；目标骨骼不存在时返回 None。"""
    errors = []
    for item in hand_targets(base_state):
        obj = bpy.data.objects.get(item["object"])
        target = pose_tail(armature, item["bone"])
        if obj is None or target is None:
            continue
        errors.append({
            "object": obj.name,
            "bone": item["bone"],
            "error": (obj.matrix_world.translation - target).length,
        })
    return errors


def align_hand_controllers(armature, base_state):
    """把手部控制器平移到目标骨骼尾端，保留各自的旋转与缩放。"""
    moved = []
    for item in hand_targets(base_state):
        obj = bpy.data.objects.get(item["object"])
        target = pose_tail(armature, item["bone"])
        if obj is None or target is None:
            continue
        matrix = obj.matrix_world.copy()
        offset = (matrix.translation - target).length
        matrix.translation = target
        obj.matrix_world = matrix
        moved.append({"object": obj.name, "bone": item["bone"], "offset": offset})
    bpy.context.view_layer.update()
    return moved


# 手臂 IK 轴心：HP 挂肩、TP 挂手腕，必须挂在角色骨骼上才会随 IK 移动
PIVOT_BONES = {
    "HP_L": "Tar_肩.L",
    "HP_R": "Tar_肩.R",
    "TP_L": "Tar_手首.L",
    "TP_R": "Tar_手首.R",
}


def _pivot_attached(obj, armature, bone_name):
    return (
        obj.parent == armature
        and obj.parent_type == "BONE"
        and obj.parent_bone == bone_name
    )


def pivot_alignment_errors(armature):
    """检查 HP/TP 是否挂在正确的 Tar_ 骨骼上、且贴合骨尾端。"""
    errors = []
    for name, bone_name in PIVOT_BONES.items():
        obj = bpy.data.objects.get(name)
        target = pose_tail(armature, bone_name)
        if obj is None or target is None:
            continue
        errors.append({
            "object": name,
            "bone": bone_name,
            "attached": _pivot_attached(obj, armature, bone_name),
            "error": (obj.matrix_world.translation - target).length,
        })
    return errors


def attach_ik_pivots(armature):
    """把 HP/TP 挂到 Tar_肩/Tar_手首 骨骼，世界位置移到骨尾端，保留旋转与缩放。"""
    moved = []
    for name, bone_name in PIVOT_BONES.items():
        obj = bpy.data.objects.get(name)
        target = pose_tail(armature, bone_name)
        if obj is None or target is None:
            continue
        attached = _pivot_attached(obj, armature, bone_name)
        offset = (obj.matrix_world.translation - target).length
        if attached and offset <= 1e-6 and matrix_is_identity(obj.matrix_parent_inverse):
            continue
        if not attached:
            obj.parent = armature
            obj.parent_type = "BONE"
            obj.parent_bone = bone_name
            obj.matrix_parent_inverse = Matrix.Identity(4)
            obj.location = (0.0, 0.0, 0.0)
            bpy.context.view_layer.update()
        matrix = obj.matrix_world.copy()
        matrix.translation = target
        obj.matrix_world = matrix
        bpy.context.view_layer.update()
        moved.append({"object": name, "bone": bone_name, "offset": offset})
    return moved


def ensure_sub_parents(armature):
    """强制修正子父子关系（如 H_rotation→H、右手手指→T_R/H_R），保留世界变换。

    旧文件常把控制器直接绑到吉他上，一键初始化的拓扑步骤会跳过这类已有父级的对象。
    """
    from fret_dance_addon.one_click_init import SUB_PARENTS  # noqa: E402

    fixed = []
    for child_name, parent_name in SUB_PARENTS.items():
        child = bpy.data.objects.get(child_name)
        parent = bpy.data.objects.get(parent_name)
        if child is None or parent is None:
            continue
        if child.parent == parent and matrix_is_identity(child.matrix_parent_inverse):
            continue
        matrix_world = child.matrix_world.copy()
        child.parent = parent
        child.parent_type = "OBJECT"
        child.parent_bone = ""
        child.matrix_parent_inverse = Matrix.Identity(4)
        bpy.context.view_layer.update()
        child.matrix_world = matrix_world
        bpy.context.view_layer.update()
        fixed.append(f"{child_name}→{parent_name}")
    return fixed


def hand_length(armature):
    wrist = pose_tail(armature, wrist_bone_name("L"))
    tip = pose_tail(armature, "中指３.L")
    return None if wrist is None or tip is None else (tip - wrist).length


def model_height(armature):
    heights = [(armature.matrix_world @ bone.head).z for bone in armature.pose.bones]
    return max(heights) - min(heights) if heights else None


def guitar_attachment(guitar):
    """吉他的有效挂接：沿父级链向上找第一个骨骼挂接，找不到则返回最顶层父级。

    吉他常是「网格 → 背带骨架 → 根空物体」的链，真正挂到角色骨骼上的可能是根物体，
    所以不能只看吉他自己的 parent_bone。
    """
    first = None
    current = guitar
    while current is not None:
        info = {
            "parent": current.parent.name if current.parent else None,
            "parent_type": current.parent_type,
            "bone": current.parent_bone or None,
        }
        if first is None:
            first = info
        if current.parent_type == "BONE" and current.parent_bone:
            info["via"] = current.name
            return info
        current = current.parent
    return first


def bone_ancestors(armature, bone_name):
    names = set()
    bone = armature.data.bones.get(bone_name) if bone_name else None
    while bone is not None:
        names.add(bone.name)
        bone = bone.parent
    return names


def matrix_is_identity(matrix, tolerance=1e-6):
    return all(
        abs(matrix[row][col] - (1.0 if row == col else 0.0)) <= tolerance
        for row in range(4)
        for col in range(4)
    )


def snapshot_world(objects):
    return {obj.name: obj.matrix_world.copy() for obj in objects}


def restore_world(snapshot):
    for name, matrix in snapshot.items():
        obj = bpy.data.objects.get(name)
        if obj is not None:
            obj.matrix_world = matrix
    bpy.context.view_layer.update()


def bound_objects():
    from fret_dance_addon.base_states import collect_guitar_binding_objects

    return collect_guitar_binding_objects()


def expected_objects(base_state):
    """BaseState 中登记的全部控制器与记录器：{中文标签: 物体名}。"""
    mapping = {}
    for attr in (
        "left_hand_controllers",
        "right_hand_controllers",
        "hand_rotation_controllers",
        "left_finger_controllers",
        "right_finger_controllers",
        "guitar_fret_positions",
        "left_hand_position_recorders",
        "right_hand_position_recorders",
        "right_hand_rotation_recorders",
    ):
        mapping.update(getattr(base_state, attr))
    # P4 记录器早已废弃（动画只用 P0~P3），旧文件里没有属正常
    return {label: name for label, name in mapping.items() if "P4" not in name}


def vec_text(vector, digits=4):
    return "(" + ", ".join(f"{value:.{digits}f}" for value in vector) + ")"


def print_rows(title, rows, indent="  "):
    print(title)
    for row in rows:
        print(indent + " | ".join(str(item) for item in row))
