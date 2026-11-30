"""只读探测：骨架、关键骨骼、控制器、手部对齐、定位点、吉他候选。

    blender -b <模型.blend> --factory-startup -P probe.py -- \
        [--instrument finger|electric|bass] [--armature 骨架名] [--guitar 吉他名] \
        [--addon-path <仓库>/src]

退出码：0 正常；2 找不到骨架；3 关键骨骼缺失。
"""

import argparse
import os
import sys

import bpy  # type: ignore

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def parse_args(argv):
    parser = argparse.ArgumentParser(description="fretDance 绑定前只读探测")
    parser.add_argument("--instrument", help="finger / electric / bass；缺省读场景属性")
    parser.add_argument("--armature", help="骨架对象名；缺省按唯一骨架/当前活动骨架")
    parser.add_argument("--guitar", help="吉他物体名；缺省列出绑定对象的父级作为候选")
    parser.add_argument("--addon-path", help="插件源码目录（默认使用已安装插件）")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(common.split_argv(argv))
    common.ensure_addon(args.addon_path)
    common.ensure_object_mode()

    print("=" * 60)
    print("fretDance 自动绑定 — 场景探测（只读）")
    print("=" * 60)
    print(f"文件: {bpy.data.filepath or '(未保存)'}")
    units = bpy.context.scene.unit_settings
    print(f"单位: {units.system} / scale_length={units.scale_length}")

    instrument = (
        common.parse_instrument(args.instrument)
        if args.instrument
        else common.scene_instrument()
    )
    label = common.INSTRUMENT_LABELS.get(instrument, "未知")
    print(f"乐器: {label} ({instrument})")

    armature = common.find_armature(args.armature)
    if armature is None:
        print("[FAIL] 未找到骨架；请用 --armature 指定")
        return 2
    scale = tuple(round(value, 4) for value in armature.scale)
    print(f"骨架: {armature.name} | 骨骼 {len(armature.data.bones)} 根 | scale={scale}")

    missing_bones = [name for name in common.REQUIRED_BONES if armature.data.bones.get(name) is None]
    if missing_bones:
        print("[FAIL] 关键骨骼缺失: " + ", ".join(missing_bones))
    else:
        print("[PASS] 关键骨骼齐全")

    for hint in common.BONE_HINTS:
        candidates = [bone.name for bone in armature.data.bones if hint in bone.name][:12]
        print(f"  {hint}: {', '.join(candidates) if candidates else '无'}")

    mch = [bone.name for bone in armature.data.bones if bone.name.startswith("MCH_")]
    tar = [bone.name for bone in armature.data.bones if bone.name.startswith("Tar_")]
    rigged = bool(mch and tar)
    print(f"MMD 改造: MCH_ {len(mch)} 根, Tar_ {len(tar)} 根 -> {'已改造' if rigged else '未改造'}")

    if instrument is None:
        print("[WARN] 未取得乐器类型，跳过控制器/定位点检查")
        return 3 if missing_bones else 0

    base_state = common.make_base_state(instrument)
    expected = common.expected_objects(base_state)
    expected_names = sorted(set(expected.values()))
    missing_objects = [name for name in expected_names if name not in bpy.data.objects]
    print(f"控制器/记录器: 期望 {len(expected_names)} 个，缺少 {len(missing_objects)} 个")
    if missing_objects:
        print("  缺少: " + ", ".join(missing_objects[:40]))

    print("手/手指控制器父级:")
    controllers = (
        list(base_state.left_hand_controllers.items())
        + list(base_state.left_finger_controllers.items())
        + list(base_state.hand_rotation_controllers.items())
        + list(base_state.right_hand_controllers.items())
        + list(base_state.right_finger_controllers.items())
    )
    for label_name, name in controllers:
        obj = bpy.data.objects.get(name)
        if obj is None:
            print(f"  {name}: 缺失")
            continue
        parent = obj.parent.name if obj.parent else None
        print(
            f"  {name}: parent={parent} type={obj.parent_type} "
            f"bone={obj.parent_bone or '-'} "
            f"inverse_identity={common.matrix_is_identity(obj.matrix_parent_inverse)}"
        )

    height = common.model_height(armature)
    hand_length = common.hand_length(armature)
    if height is not None:
        if hand_length:
            print(f"模型高度≈{height:.4f} m | 手长≈{hand_length:.4f} m")
        else:
            print(f"模型高度≈{height:.4f} m")
    tolerance = max(1e-6, (hand_length or 0.0) * 0.02) if hand_length else 1e-4
    hand_errors = common.hand_alignment_errors(armature, base_state)
    over = [item for item in hand_errors if item["error"] > tolerance]
    if not hand_errors:
        print("手部对齐: [WARN] 无可用控制器或目标骨骼")
    elif over:
        detail = ", ".join(f"{item['object']}→{item['bone']}={item['error']:.6f}" for item in over[:12])
        print(f"手部对齐: [WARN] {len(over)} 个超过容差 {tolerance:.6f} m -> {detail}")
    else:
        worst = max(hand_errors, key=lambda item: item["error"])
        print(f"手部对齐: [PASS] 全部贴合（最大 {worst['error']:.6f} m @ {worst['object']}，容差 {tolerance:.6f} m）")

    right_group = dict(base_state.right_hand_controllers, **base_state.right_finger_controllers)
    right_group.update(
        {key: value for key, value in base_state.hand_rotation_controllers.items() if "right" in key}
    )
    print("右手控制器: " + ", ".join(sorted(right_group.values())) + f"（共 {len(right_group)} 个）")

    from fret_dance_addon.one_click_init import (  # noqa: E402
        get_string_count,
        read_guitar_points,
        validate_guitar_points,
    )

    enum = common.instruments_enum(instrument)
    string_count = get_string_count(enum)
    points, right_points, missing_points = read_guitar_points(string_count)
    if missing_points:
        print(f"定位点: 缺少 {len(missing_points)} 个 -> {', '.join(missing_points)}")
    else:
        error = validate_guitar_points(points, right_points, string_count)
        print("定位点: 齐全 | 几何校验 " + ("通过" if error is None else f"失败: {error}"))

    if args.guitar:
        guitar = bpy.data.objects.get(args.guitar)
        print(f"吉他: {args.guitar} -> {'存在' if guitar else '不存在'}")
        if guitar is not None:
            attachment = common.guitar_attachment(guitar)
            if attachment:
                text = f"{attachment['parent']}/{attachment['parent_type']}"
                text += f"/{attachment['bone']}" if attachment.get("bone") else ""
                print(f"  挂接: {text}")
            else:
                print("  挂接: 无父级")
    else:
        parents = {}
        for obj in common.bound_objects():
            if obj.parent is not None:
                parents[obj.parent.name] = parents.get(obj.parent.name, 0) + 1
        candidates = ", ".join(
            f"{name}({count})" for name, count in sorted(parents.items(), key=lambda item: -item[1])
        )
        print("吉他候选（绑定对象当前的父级）: " + (candidates or "无"))

    return 3 if missing_bones else 0


if __name__ == "__main__":
    raise SystemExit(main())
