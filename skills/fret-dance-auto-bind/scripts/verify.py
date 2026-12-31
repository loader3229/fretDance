"""只读验收：父子关系、parent inverse、跟随行为、基准记录器。

    blender -b <模型.blend> --factory-startup -P verify.py -- \
        --instrument electric --guitar 吉他物体名 [--armature 骨架名] \
        [--require-points] [--skip-follow] [--json 报告.json] [--addon-path <仓库>/src]

跟随测试会临时平移吉他、旋转胸腔 5°，结束后恢复原状态。
退出码：0 全部通过（允许 WARN）；1 存在 FAIL；2 参数/场景不满足。
"""

import argparse
import json
import math
import os
import sys

import bpy  # type: ignore
from mathutils import Matrix, Vector  # type: ignore

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402

POSITION_TOLERANCE = 1e-5
PIVOT_MOVE_MIN = 1e-4


def parse_args(argv):
    parser = argparse.ArgumentParser(description="fretDance 自动绑定验收（只读）")
    parser.add_argument("--instrument", help="finger / electric / bass；缺省读场景属性")
    parser.add_argument("--armature", help="骨架对象名；缺省按唯一骨架/当前活动骨架")
    parser.add_argument("--guitar", required=True, help="吉他（或贝斯）物体名")
    parser.add_argument("--require-points", action="store_true", help="定位点缺失判为 FAIL")
    parser.add_argument("--skip-follow", action="store_true", help="跳过平移/旋转跟随测试")
    parser.add_argument("--json", help="把结果写成 JSON")
    parser.add_argument("--addon-path", help="插件源码目录（默认使用已安装插件）")
    return parser.parse_args(argv)


def follow_test(guitar, objects, delta):
    snapshot = common.snapshot_world([guitar] + list(objects))
    problems = []
    try:
        matrix = guitar.matrix_world.copy()
        matrix.translation = matrix.translation + delta
        guitar.matrix_world = matrix
        bpy.context.view_layer.update()
        for obj in objects:
            moved = obj.matrix_world.translation - snapshot[obj.name].translation
            error = (moved - delta).length
            if error > POSITION_TOLERANCE:
                problems.append(f"{obj.name} 位移偏差 {error:.6f} m")
    finally:
        common.restore_world(snapshot)
    return problems


def chest_test(armature, guitar, objects, pivots):
    pose_bone = armature.pose.bones.get("上半身2")
    if pose_bone is None:
        return None, []
    basis = pose_bone.matrix_basis.copy()
    snapshot = common.snapshot_world([guitar] + list(objects) + list(pivots))
    problems = []
    pivot_moves = []
    try:
        pose_bone.matrix_basis = Matrix.Rotation(math.radians(5.0), 4, "Z") @ pose_bone.matrix_basis
        bpy.context.view_layer.update()
        for obj in objects:
            moved = obj.matrix_world.translation - snapshot[obj.name].translation
            if moved.length > POSITION_TOLERANCE:
                problems.append(f"{obj.name} 跟随胸腔移动了 {moved.length:.6f} m")
        for obj in pivots:
            moved = obj.matrix_world.translation - snapshot[obj.name].translation
            pivot_moves.append((obj.name, moved.length))
        if pivot_moves and not any(length > PIVOT_MOVE_MIN for _, length in pivot_moves):
            detail = ", ".join(f"{name}={length:.6f}" for name, length in pivot_moves)
            problems.append(f"HP/TP 未跟随胸腔（{detail}）")
    finally:
        pose_bone.matrix_basis = basis
        bpy.context.view_layer.update()
    return problems, pivot_moves


def parent_bone_follow_test(armature, guitar, objects):
    """旋转吉他的挂接骨骼，绑定对象应与吉他保持刚性跟随（按吉他的世界变换增量判断）。"""
    attachment = common.guitar_attachment(guitar)
    if not attachment or not attachment.get("bone"):
        return None
    owner = bpy.data.objects.get(attachment["parent"])
    target_armature = owner if owner is not None and owner.type == "ARMATURE" else armature
    pose_bone = target_armature.pose.bones.get(attachment["bone"])
    if pose_bone is None:
        return [f"找不到吉他挂接骨骼 {attachment['bone']}"]
    basis = pose_bone.matrix_basis.copy()
    snapshot = common.snapshot_world([guitar] + list(objects))
    problems = []
    try:
        pose_bone.matrix_basis = Matrix.Rotation(math.radians(5.0), 4, "Z") @ pose_bone.matrix_basis
        bpy.context.view_layer.update()
        old_guitar = snapshot[guitar.name]
        new_guitar = guitar.matrix_world.copy()
        guitar_moved = any(
            abs(new_guitar[row][col] - old_guitar[row][col]) > 1e-6
            for row in range(4)
            for col in range(4)
        )
        if not guitar_moved:
            problems.append("吉他未随挂接骨骼移动")
            return problems
        # 刚性跟随：绑定对象的当前世界矩阵应等于「吉他世界变换增量 × 绑定前世界矩阵」
        delta_matrix = new_guitar @ old_guitar.inverted()
        for obj in objects:
            expected = delta_matrix @ snapshot[obj.name]
            error = (obj.matrix_world.translation - expected.translation).length
            if error > 1e-6:
                problems.append(f"{obj.name} 未随吉他刚性移动 {error:.6f} m")
    finally:
        pose_bone.matrix_basis = basis
        bpy.context.view_layer.update()
    return problems


def main(argv=None):
    args = parse_args(common.split_argv(argv))
    common.ensure_addon(args.addon_path)
    common.ensure_object_mode()

    results = []

    def record(name, ok, detail="", warn=False):
        status = "PASS" if ok else ("WARN" if warn else "FAIL")
        results.append({"name": name, "status": status, "detail": detail})
        print(f"[{status}] {name}" + (f": {detail}" if detail else ""))

    print("=" * 60)
    print("fretDance 自动绑定 — 验收")
    print("=" * 60)

    instrument = (
        common.parse_instrument(args.instrument)
        if args.instrument
        else common.scene_instrument()
    )
    if instrument is None:
        record("乐器类型", False, "需要 --instrument 或场景里的 fret_dance_instruments")
        return 2
    label = common.INSTRUMENT_LABELS[instrument]
    print(f"乐器: {label} ({instrument})")

    armature = common.find_armature(args.armature)
    guitar = common.find_guitar(args.guitar)
    if armature is None:
        record("骨架", False, "未找到；请用 --armature 指定")
    if guitar is None:
        record("吉他物体", False, f"未找到 {args.guitar}")
    if armature is None or guitar is None:
        return 2
    print(f"骨架: {armature.name} | 吉他: {guitar.name}")

    enum = common.instruments_enum(instrument)
    base_state = common.make_base_state(instrument)

    from fret_dance_addon.base_states import GUITAR_CONTROLLER_NAMES  # noqa: E402
    from fret_dance_addon.one_click_init import (  # noqa: E402
        SUB_PARENTS,
        get_string_count,
        read_guitar_points,
        validate_guitar_points,
    )

    # 定位点
    string_count = get_string_count(enum)
    points, right_points, missing_points = read_guitar_points(string_count)
    if missing_points:
        record(
            "定位点",
            False,
            f"缺少 {len(missing_points)} 个: {', '.join(missing_points[:8])}",
            warn=not args.require_points,
        )
    else:
        error = validate_guitar_points(points, right_points, string_count)
        record("定位点几何", error is None, error or "通过")

    # 控制器与记录器
    expected = common.expected_objects(base_state)
    expected_names = sorted(set(expected.values()))
    missing_objects = [name for name in expected_names if name not in bpy.data.objects]
    record(
        "控制器/记录器",
        not missing_objects,
        f"缺少 {len(missing_objects)} 个: {', '.join(missing_objects[:10])}" if missing_objects else "齐全",
    )

    # 子父子关系
    topology_problems = []
    for child_name, parent_name in SUB_PARENTS.items():
        child = bpy.data.objects.get(child_name)
        parent = bpy.data.objects.get(parent_name)
        if child is None or parent is None:
            continue
        if child.parent != parent:
            topology_problems.append(
                f"{child_name}->{child.parent.name if child.parent else None}（应为 {parent_name}）"
            )
    record("子父子关系", not topology_problems, "; ".join(topology_problems) or "通过")

    # IK 轴心挂骨骼（电吉他右手没有 TP_R，不能强求）
    pivot_expected = {
        "HP_L": "Tar_肩.L",
        "HP_R": "Tar_肩.R",
        "TP_L": "Tar_手首.L",
    }
    if "TP_R" in base_state.right_finger_controllers.values():
        pivot_expected["TP_R"] = "Tar_手首.R"
    pivot_problems = []
    pivots = []
    for name, bone_name in pivot_expected.items():
        obj = bpy.data.objects.get(name)
        if obj is None:
            pivot_problems.append(f"{name} 缺失")
            continue
        pivots.append(obj)
        if obj.parent != armature or obj.parent_type != "BONE" or obj.parent_bone != bone_name:
            actual = f"{obj.parent.name if obj.parent else None}/{obj.parent_type}/{obj.parent_bone or '-'}"
            pivot_problems.append(f"{name} -> {actual}（应为 {armature.name}/BONE/{bone_name}）")
    record("IK 轴心挂骨骼", not pivot_problems, "; ".join(pivot_problems) or "通过")

    # 手臂 IK 链：MCH_ひじ 的 IK 链长可为 2（默认，MCH_ひじ → MCH_腕）或 3（额外包含肩C，兼容旧版）
    ik_problems = []
    for side in ("L", "R"):
        pose_bone = armature.pose.bones.get(f"MCH_ひじ.{side}")
        if pose_bone is None:
            continue
        counts = [c.chain_count for c in pose_bone.constraints if c.type == "IK"]
        if counts and any(c not in (2, 3) for c in counts):
            ik_problems.append(f"MCH_ひじ.{side} chain_count={counts}（应为 2 或 3）")
    record("手臂 IK 链", not ik_problems, "; ".join(ik_problems) or "chain_count=2/3")

    # 手部对齐：H/旋转控制器贴手腕，手指控制器贴指尖
    hand_length = common.hand_length(armature)
    height = common.model_height(armature)
    if hand_length:
        print(f"模型高度≈{height:.4f} m | 手长≈{hand_length:.4f} m")
    hand_errors = common.hand_alignment_errors(armature, base_state)
    tolerance = max(1e-6, (hand_length or 0.0) * 0.02) if hand_length else 1e-4
    hand_problems = [
        f"{item['object']}→{item['bone']} {item['error']:.6f} m"
        for item in hand_errors
        if item["error"] > tolerance
    ]
    record("手部对齐", bool(hand_errors) and not hand_problems, "; ".join(hand_problems) or "通过")

    # 吉他挂接方式
    attachment = common.guitar_attachment(guitar)
    if attachment:
        text = f"{attachment['parent']}/{attachment['parent_type']}"
        if attachment.get("bone"):
            text += f"/{attachment['bone']}"
        if attachment.get("via"):
            text += f"（经 {attachment['via']}）"
        record("吉他挂接", True, text)

    # 绑定关系与 parent inverse
    direct = []
    indirect = []
    unbound = []
    for obj in common.bound_objects():
        if obj.parent == guitar:
            direct.append(obj)
        elif obj.parent is not None and obj.parent.name in GUITAR_CONTROLLER_NAMES:
            indirect.append(obj)
        else:
            unbound.append(obj)
    record(
        "绑定到吉他",
        bool(direct) and not unbound,
        f"直接绑定 {len(direct)} 个，间接 {len(indirect)} 个"
        + (f"，未绑定: {', '.join(obj.name for obj in unbound[:10])}" if unbound else ""),
    )

    bad_inverse = [
        obj.name
        for obj in direct + indirect
        if not common.matrix_is_identity(obj.matrix_parent_inverse)
    ]
    record(
        "parent inverse",
        not bad_inverse,
        ("非单位阵: " + ", ".join(bad_inverse[:10])) if bad_inverse else "全部为单位阵",
    )

    if not args.skip_follow:
        follow_problems = follow_test(guitar, direct + indirect, Vector((0.1, 0.0, 0.0)))
        record("跟随吉他平移", not follow_problems, "; ".join(follow_problems) or "通过")

        parent_problems = parent_bone_follow_test(armature, guitar, direct + indirect)
        if parent_problems is None:
            record("随挂接骨骼", False, "吉他没有骨骼挂接，跳过", warn=True)
        else:
            detail = "; ".join(parent_problems[:10]) or "通过"
            if len(parent_problems) > 10:
                detail += f"（共 {len(parent_problems)} 个；多为绑定后又被约束/驱动改写，或 parent inverse 非单位阵导致）"
            record("随挂接骨骼", not parent_problems, detail)

        parent_bone = attachment["bone"] if attachment else None
        ancestors = common.bone_ancestors(armature, parent_bone) if parent_bone else set()
        if "上半身2" in ancestors:
            record("胸腔干扰", False, "吉他在 上半身2 的子链上，旋转会带动吉他，跳过", warn=True)
        else:
            chest_problems, pivot_moves = chest_test(armature, guitar, direct + indirect, pivots)
            if chest_problems is None:
                record("胸腔跟随", False, "缺少骨骼 上半身2", warn=True)
            else:
                record("胸腔跟随", not chest_problems, "; ".join(chest_problems) or "通过")

    fails = [item for item in results if item["status"] == "FAIL"]
    warns = [item for item in results if item["status"] == "WARN"]
    print("-" * 60)
    print(f"结果: PASS {len(results) - len(fails) - len(warns)} / WARN {len(warns)} / FAIL {len(fails)}")

    if args.json:
        path = os.path.abspath(args.json)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "file": bpy.data.filepath,
                    "instrument": instrument,
                    "armature": armature.name,
                    "guitar": guitar.name,
                    "results": results,
                },
                handle,
                ensure_ascii=False,
                indent=2,
            )
        print(f"报告已写入: {path}")

    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
