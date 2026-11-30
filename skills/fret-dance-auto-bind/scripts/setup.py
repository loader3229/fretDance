"""按固定顺序完成 fretDance 的控制器搭建、MMD 骨骼改造与吉他绑定。

    blender -b <模型.blend> --factory-startup -P setup.py -- \
        --instrument finger --guitar 吉他物体名 [--armature 骨架名] [--record-states] \
        [--force-rig] [--skip-points] [--save | --save-as 路径] [--addon-path <仓库>/src]

默认不记录基准状态（--record-states 显式开启），避免覆盖已有数据。
"""

import argparse
import os
import sys

import bpy  # type: ignore

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402


def parse_args(argv):
    parser = argparse.ArgumentParser(description="fretDance 自动绑定")
    parser.add_argument("--instrument", help="finger / electric / bass；缺省读场景属性")
    parser.add_argument("--armature", help="骨架对象名；缺省按唯一骨架/当前活动骨架")
    parser.add_argument("--guitar", required=True, help="吉他（或贝斯）物体名")
    parser.add_argument(
        "--record-states",
        action="store_true",
        help="把当前姿态记录为全部基准状态；会覆盖旧数据，默认关闭",
    )
    parser.add_argument("--force-rig", action="store_true", help="骨架已改造过也重跑 mmd2blender")
    parser.add_argument(
        "--align-hands",
        action="store_true",
        help="把手/手指控制器对齐到手腕与指尖骨骼（会覆盖手工微调）",
    )
    parser.add_argument("--skip-points", action="store_true", help="跳过定位点校验与依赖定位点的摆放")
    parser.add_argument("--dry-run", action="store_true", help="只打印将要执行的步骤，不改任何数据")
    parser.add_argument("--save", action="store_true", help="成功后保存当前文件")
    parser.add_argument("--save-as", help="成功后另存到指定路径")
    parser.add_argument("--addon-path", help="插件源码目录（默认使用已安装插件）")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(common.split_argv(argv))
    common.ensure_addon(args.addon_path)
    common.ensure_object_mode()

    instrument = (
        common.parse_instrument(args.instrument)
        if args.instrument
        else common.scene_instrument()
    )
    if instrument is None:
        print("[FAIL] 需要 --instrument，或场景里已设置 fret_dance_instruments")
        return 2
    enum = common.instruments_enum(instrument)
    base_state = common.make_base_state(instrument)
    print(f"乐器: {common.INSTRUMENT_LABELS[instrument]} ({instrument})")

    armature = common.find_armature(args.armature)
    guitar = common.find_guitar(args.guitar)
    if armature is None:
        print("[FAIL] 未找到骨架；请用 --armature 指定")
        return 2
    if guitar is None:
        print(f"[FAIL] 未找到吉他物体 {args.guitar}")
        return 2
    print(f"骨架: {armature.name} | 吉他: {guitar.name}")

    from fret_dance_addon.base_states import bind_guitar_objects  # noqa: E402
    from fret_dance_addon.mmd2blender import mmd2blender  # noqa: E402
    from fret_dance_addon.one_click_init import (  # noqa: E402
        create_guitar_points,
        get_string_count,
        one_click_initialize,
        read_guitar_points,
        validate_guitar_points,
    )

    rigged = (
        armature.data.bones.get("MCH_腕.L") is not None
        and armature.data.bones.get("Tar_肩.L") is not None
    )
    string_count = get_string_count(enum)
    _, _, missing_points = read_guitar_points(string_count)

    if args.dry_run:
        print("[DRY-RUN] 不改任何数据，计划如下：")
        print(f"  1. 一键初始化（不记录基准状态）")
        print(
            f"  2. mmd2blender: "
            + ("已改造，将跳过（--force-rig 可强制）" if rigged else "将执行")
        )
        if args.align_hands:
            errors = common.hand_alignment_errors(armature, base_state)
            worst = max(errors, key=lambda item: item["error"]) if errors else None
            detail = f"，最大偏移 {worst['error']:.6f} m ({worst['object']})" if worst else ""
            print(f"  2.5 手部对齐: {len(errors)} 个控制器{detail}")
        from fret_dance_addon.one_click_init import SUB_PARENTS  # noqa: E402
        sub_issues = []
        for child_name, parent_name in SUB_PARENTS.items():
            child = bpy.data.objects.get(child_name)
            parent = bpy.data.objects.get(parent_name)
            if child is None or parent is None:
                continue
            if child.parent != parent or not common.matrix_is_identity(child.matrix_parent_inverse):
                sub_issues.append(f"{child_name}→{parent_name}")
        print(f"  2.4 子父子关系: 需修正 {len(sub_issues)} 个" + (f"（{', '.join(sub_issues)}）" if sub_issues else ""))
        pivot_issues = [
            item for item in common.pivot_alignment_errors(armature)
            if not item["attached"] or item["error"] > 1e-6
        ]
        print(f"  2.6 IK 轴心挂骨骼: 需修正 {len(pivot_issues)} 个（HP/TP）")
        print(f"  3. 一键初始化（记录基准状态={args.record_states}）")
        print(f"  4. 绑定 {guitar.name} 到吉他物体")
        attachment = common.guitar_attachment(guitar)
        if attachment and attachment["bone"]:
            line = f"  吉他挂接: {attachment['parent']} 的骨骼 {attachment['bone']}"
            if attachment.get("via"):
                line += f"（经 {attachment['via']}）"
            print(line)
        print(
            "  定位点: "
            + ("齐全" if not missing_points else f"缺少 {len(missing_points)} 个（需 --skip-points 才能继续）")
        )
        return 0

    if not args.skip_points:
        string_count = get_string_count(enum)
        create_guitar_points(string_count)
        points, right_points, missing = read_guitar_points(string_count)
        if missing:
            print("[FAIL] 定位点缺失: " + ", ".join(missing))
            print("       请先在 Blender 里把 6 个定位点移到琴弦实际位置，或确认 --guitar/--instrument")
            return 3
        error = validate_guitar_points(points, right_points, string_count)
        if error:
            print("[FAIL] " + error)
            return 3
        print("[PASS] 定位点几何校验通过")
    else:
        print("[WARN] 已跳过定位点校验；Fret/右手记录器将不会被重新摆放")

    print("[1/4] 一键初始化（不记录基准状态）")
    result = one_click_initialize(enum, record_states=False)
    topology = result.get("topology") or {}
    print(
        f"  Fret 摆放={result['fret_placed']} 右手摆放={result['right_hand_placed']} "
        f"子父子关系={len(topology.get('sub_parented', []))} "
        f"几何错误={result.get('geometry_error')}"
    )
    if result.get("geometry_error"):
        print("[FAIL] " + result["geometry_error"])
        return 4

    if rigged and not args.force_rig:
        print("[2/4] 检测到 MCH_/Tar_ 骨骼，跳过 mmd2blender（--force-rig 可强制重跑）")
    else:
        print("[2/4] 初始化 MMD 骨骼")
        common.activate(armature)
        mmd2blender()
        if armature.data.bones.get("MCH_腕.L") is None:
            print("[FAIL] mmd2blender 未生成 MCH_腕.L，请检查骨架命名")
            return 5
        print("  MMD 骨骼改造完成")

    # 旧文件可能把控制器直接绑在吉他上，这里强制恢复子父子关系（幂等）
    sub_fixed = common.ensure_sub_parents(armature)
    print(
        f"[2.4/4] 子父子关系: 修正 {len(sub_fixed)} 个"
        + (f"（{', '.join(sub_fixed)}）" if sub_fixed else "（已就绪）")
    )

    if args.align_hands:
        moved = common.align_hand_controllers(armature, base_state)
        worst = max(moved, key=lambda item: item["offset"]) if moved else None
        detail = f"，最大偏移 {worst['offset']:.6f} m ({worst['object']})" if worst else ""
        print(f"[2.5/4] 手部对齐: 调整 {len(moved)} 个控制器{detail}")

    # 跳过 mmd2blender 时 HP/TP 不会自动挂骨骼，这里统一补齐（幂等）
    pivots = common.attach_ik_pivots(armature)
    detail = ", ".join(f"{item['object']}→{item['bone']}" for item in pivots)
    print(f"[2.6/4] IK 轴心挂骨骼: 修正 {len(pivots)} 个" + (f"（{detail}）" if pivots else ""))

    # 记录基准状态会把右手控制器依次摆到 0/end/3 位置且不还原，
    # 先快照手部控制器，记录完成后恢复，避免记录完手部对齐反而变差。
    control_objs = [
        bpy.data.objects[item["object"]]
        for item in common.hand_targets(base_state)
        if item["object"] in bpy.data.objects
    ]
    control_objs += [
        bpy.data.objects[name] for name in common.PIVOT_BONES if name in bpy.data.objects
    ]
    hand_snapshot = common.snapshot_world(control_objs)

    print(f"[3/4] 一键初始化（记录基准状态={args.record_states}）")
    result = one_click_initialize(enum, record_states=args.record_states)
    if result.get("geometry_error"):
        print("[FAIL] " + result["geometry_error"])
        return 4
    if result.get("states_recorded"):
        states = result["states_recorded"]
        print(f"  基准状态: 左手 {states['left']} 组，右手 {states['right']} 个")
        if result.get("right_states_skipped"):
            print("  [WARN] 定位点无效，右手基准状态未记录")
    if args.record_states:
        common.restore_world(hand_snapshot)
        print("  已恢复手部控制器到记录前的位置")

    print("[4/4] 绑定到吉他物体")
    bind_result = bind_guitar_objects(guitar, bind=True)
    fixed = bind_result.get("fixed", [])
    print(
        f"  新绑定 {len(bind_result['bound'])} 个，修正 parent inverse {len(fixed)} 个，"
        f"跳过 {len(bind_result['skipped'])} 个"
    )
    if not bind_result["bound"] and not fixed:
        if bind_result["skipped"]:
            print("  全部对象已处于正确绑定状态")
        else:
            print("[FAIL] 没有对象被绑定，请检查控制器是否已创建、吉他是否选对")
            return 6

    if args.save_as:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(args.save_as))
        print(f"已另存: {args.save_as}")
    elif args.save:
        bpy.ops.wm.save_mainfile()
        print(f"已保存: {bpy.data.filepath}")

    print("[PASS] 自动绑定完成，建议继续运行 verify.py 做验收")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
