import bpy  # type: ignore
import json
import math
import re
import mathutils

# 弦动画形态键命名：s{弦序号}fret{品数}，品数不限（不要求必须有 fret20）
STRING_SHAPE_KEY_PATTERN = re.compile(r'^s(\d+)fret\d+$')


def set_scene_frame(frame_value: float) -> None:
    """把场景时间设为浮点帧（整数帧 + 亚帧），供写入关键帧前的依赖求值使用"""
    base_frame = math.floor(frame_value)
    bpy.context.scene.frame_set(base_frame, subframe=frame_value - base_frame)


def _keyframe_insert(owner, data_path: str, frame=None) -> None:
    """按指定浮点帧写入关键帧；frame 为 None 时落在当前场景帧"""
    if frame is None:
        owner.keyframe_insert(data_path=data_path)
    else:
        owner.keyframe_insert(data_path=data_path, frame=frame)


def collect_collection_objects(col, exclude_names, object_names):
    # 收集当前collection中的所有物体名称
    for obj in col.objects:
        # 检查物体是否在排除列表中
        if obj.name in exclude_names:
            print(f"Excluding object: {obj.name}")
            continue
        object_names.append(obj.name)
        print(f"Collected object: {obj.name}")  # 调试语句

    # 递归处理所有子collection
    for child_col in col.children:
        # 检查子集合是否在排除列表中
        if child_col.name in exclude_names:
            print(f"Excluding collection: {child_col.name}")
            continue
        collect_collection_objects(child_col, exclude_names, object_names)


def clear_all_keyframe(collection_name=None, exclude_names=None):
    """
    清除关键帧函数

    Args:
        collection_name: 要处理的集合名称
        exclude_names: 要排除的物体名称或集合名称列表
    """
    if exclude_names is None:
        exclude_names = []

    # 收集特定collection下的所有物体名称
    object_names = []
    if collection_name:
        # 获取指定collection
        collection = bpy.data.collections.get(collection_name)
        if collection:
            # 递归收集collection及其所有子collection中的物体名称
            collect_collection_objects(collection, exclude_names, object_names)
            # 调试语句
            print(f"Total collected objects: {len(object_names)}")
        else:
            print(f"Collection '{collection_name}' not found")
            return
    else:
        # 如果没有指定collection，则收集所有物体（排除列表中的除外）
        for obj in bpy.data.objects:
            if obj.name not in exclude_names:
                object_names.append(obj.name)
                print(f"Collected object: {obj.name}")

    # 清除所有关键帧 - 改进版本
    # 调试语句
    print(f"Processing {len(object_names)} objects for animation clearing")

    for obj_name in object_names:
        # 通过名称获取物体对象
        ob = bpy.data.objects.get(obj_name)
        if ob is None:
            print(f"Warning: Object {obj_name} not found")
            continue

        # 额外检查：确保物体不在排除列表中
        if ob.name in exclude_names:
            print(f"Skipping excluded object: {ob.name}")
            continue

        print(f"Processing object: {ob.name}")  # 调试语句

        # 特殊处理以"Tar"开头的对象
        if ob.name.startswith("Tar"):
            # 对于以Tar开头的物体，只清除Z轴动画数据
            print(
                f"Clearing only Z-axis animation for target object: {ob.name}")
            if ob.animation_data and ob.animation_data.action:
                # 删除Z轴(location[2])的关键帧
                fcurves_to_remove = []
                for fcurve in ob.animation_data.action.fcurves:
                    if fcurve.data_path == "location" and fcurve.array_index == 2:
                        fcurve.keyframe_points.clear()
                        # 如果这条fcurve已经没有关键帧，标记为待删除
                        if len(fcurve.keyframe_points) == 0:
                            fcurves_to_remove.append(fcurve)

                # 删除空的fcurve（可选）
                for fcurve in fcurves_to_remove:
                    ob.animation_data.action.fcurves.remove(fcurve)

            # 处理形态键（如果有的话）
            if hasattr(ob.data, "shape_keys") and ob.data.shape_keys:
                # 首先归零所有shape key的值
                for shape_key_block in ob.data.shape_keys.key_blocks:
                    shape_key_block.value = 0.0
                    print(f"Reset shape key {shape_key_block.name} to 0.0")

                # 然后清除形态键动画数据
                if ob.data.shape_keys.animation_data:
                    print(
                        f"Object {ob.name} has shape keys with animation data")
                    if ob.data.shape_keys.animation_data.action:
                        for fcurve in ob.data.shape_keys.animation_data.action.fcurves:
                            print(
                                f"Clearing {len(fcurve.keyframe_points)} shape key keyframes from {ob.name}")
                            fcurve.keyframe_points.clear()
                    # 清除形态键动画数据
                    ob.data.shape_keys.animation_data_clear()

            # 处理完Tar对象后直接跳到下一个对象
            continue

        # 清除对象变换关键帧（仅针对非Tar对象）
        if ob.animation_data:
            print(f"Object {ob.name} has animation_data")  # 调试语句
            if ob.animation_data.action:
                # 调试语句
                print(
                    f"Object {ob.name} has action with {len(ob.animation_data.action.fcurves)} fcurves")
                for fcurve in ob.animation_data.action.fcurves:
                    # 调试语句
                    print(
                        f"Clearing {len(fcurve.keyframe_points)} keyframes from {ob.name}")
                    fcurve.keyframe_points.clear()

         # 清除形态键关键帧并归零形态键值
        if hasattr(ob.data, "shape_keys"):
            if ob.data.shape_keys:
                # 首先归零所有shape key的值
                for shape_key_block in ob.data.shape_keys.key_blocks:
                    shape_key_block.value = 0.0
                    print(f"Reset shape key {shape_key_block.name} to 0.0")

                # 然后清除形态键动画数据
                if ob.data.shape_keys.animation_data:
                    # 调试语句
                    print(
                        f"Object {ob.name} has shape keys with animation data")
                    if ob.data.shape_keys.animation_data.action:
                        for fcurve in ob.data.shape_keys.animation_data.action.fcurves:
                            # 调试语句
                            print(
                                f"Clearing {len(fcurve.keyframe_points)} shape key keyframes from {ob.name}")
                            fcurve.keyframe_points.clear()

        # 尝试清除所有动画数据
        if ob.animation_data:
            print(f"Clearing animation data for {ob.name}")  # 调试语句
            ob.animation_data_clear()
        if hasattr(ob.data, "shape_keys") and ob.data.shape_keys:
            if ob.data.shape_keys.animation_data:
                # 调试语句
                print(f"Clearing shape key animation data for {ob.name}")
                ob.data.shape_keys.animation_data_clear()

    # 取消全选
    bpy.ops.object.select_all(action='DESELECT')


def animate_hand(animation_file: str):
    # 读取json文件
    with open(animation_file, "r", encoding="utf-8") as f:
        handDicts = json.load(f)

    if not isinstance(handDicts, list):
        raise ValueError(f"动画数据格式错误（应为列表）: {animation_file}")

    missing_objects = set()
    failed_objects = {}
    total_values = 0
    written_values = 0
    last_frame = None

    # 将所有的帧存储在一个列表中（保留小数帧，避免截断到整数帧后同帧关键帧互相覆盖）
    frames = [float(hand["frame"]) for hand in handDicts]

    for i in range(len(frames)):
        frame = frames[i]
        fingerInfos = handDicts[i]["fingerInfos"]

        # 将blender时间帧设置到frame（整数帧 + 亚帧）
        set_scene_frame(frame)
        total_values += len(fingerInfos)
        frame_written = insert_values(
            fingerInfos, missing_objects, failed_objects, frame)
        written_values += frame_written
        if frame_written > 0 and (last_frame is None or frame > last_frame):
            last_frame = frame

    if missing_objects:
        print(f"警告: 以下控制器物体在场景中不存在，已跳过其动画: {', '.join(sorted(missing_objects))}")
    if failed_objects:
        detail = "; ".join(f"{name}: {error}" for name, error in sorted(failed_objects.items()))
        print(f"警告: 以下控制器写入关键帧失败: {detail}")

    # 所有控制器都找不到/写入失败时不再静默成功，直接报错
    if total_values > 0 and written_values == 0:
        if missing_objects:
            raise RuntimeError(
                f"动画数据中的所有控制器在场景中都不存在: {', '.join(sorted(missing_objects))}")
        raise RuntimeError("所有控制器的动画关键帧写入均失败")

    return {
        'frames': len(frames),
        'written': written_values,
        'missing': sorted(missing_objects),
        'failed': failed_objects,
        'last_frame': last_frame,
    }


def insert_values(fingerInfos, missing_objects=None, failed_objects=None, frame=None):
    """
    设置每个controller的值

    frame 为写入关键帧的浮点帧（None 时落在当前场景帧）；
    返回成功写入的控制器数量；找不到物体或写入失败会记录到
    missing_objects / failed_objects 中，未传入时打印警告，不再静默忽略
    """
    written = 0
    for fingerInfo in fingerInfos:
        obj = bpy.data.objects.get(fingerInfo)
        if obj is None:
            if missing_objects is not None:
                missing_objects.add(fingerInfo)
            else:
                print(f"警告: 场景中找不到物体 {fingerInfo}，跳过该控制器的动画")
            continue

        try:
            value = fingerInfos[fingerInfo]
            if "rotation" in fingerInfo:
                # 检查value是欧拉角(3个元素)还是四元数(4个元素)，统一转为四元数旋转模式：
                # 旧角色数据是3元素欧拉角，控制器是 QUATERNION 模式，直接写 rotation_euler 不生效
                if len(value) == 4:
                    rotation = mathutils.Quaternion(value)
                else:
                    rotation = mathutils.Euler(value, 'XYZ').to_quaternion()
                # 旋转数据是 H_rotation_L/R 相对父级（H_L/H_R）的局部旋转，直接写局部四元数
                obj.rotation_mode = 'QUATERNION'
                obj.rotation_quaternion = rotation
                _keyframe_insert(obj, "rotation_quaternion", frame)
            else:
                # 动画数据的位置统一为世界坐标，需按父级换算后写入 controller 的局部 location
                # （控制器/记录器可能挂在旋转/缩放的吉他物体或骨骼下）
                value = mathutils.Vector(value)
                matrix_world = obj.matrix_world.copy()
                matrix_world.translation = value
                obj.matrix_world = matrix_world
                _keyframe_insert(obj, "location", frame)
            written += 1
        except Exception as e:
            if failed_objects is not None:
                failed_objects.setdefault(fingerInfo, str(e))
            else:
                print(f"警告: 为 {fingerInfo} 写入关键帧失败: {e}")
    return written


def animate_string(string_recorder: str):
    guitar_name = 'guitar'
    bass_name = 'bass'
    guitar_obj = bpy.data.objects.get(guitar_name, None)
    if not guitar_obj:
        guitar_obj = bpy.data.objects.get(bass_name, None)

    # 先读取json文件，校验通过后再修改场景（避免文件异常时已经改动了形态键）
    with open(string_recorder, "r", encoding="utf-8") as f:
        stringDicts = json.load(f)

    if not isinstance(stringDicts, list):
        raise ValueError(f"弦动画数据格式错误（应为列表）: {string_recorder}")

    # 判断模型类型：分离式（弦和吉他分开）还是合并式（弦和吉他合并）
    model_type = "merged"  # 默认为合并式
    separate_strings = {}  # 存储分离的弦对象

    # 检查是否存在独立的弦对象
    for i in range(0, 10):
        string_obj = bpy.data.objects.get(f"string{i}", None)
        if string_obj and string_obj != guitar_obj and string_obj.data.shape_keys:
            separate_strings[i] = string_obj
            model_type = "separate"  # 如果找到独立弦对象，则为分离式

    if model_type != "separate" and (guitar_obj is None or not guitar_obj.data.shape_keys):
        raise RuntimeError("场景中未找到弦动画物体：既没有独立的 string0..stringN，也没有带形态键的 guitar/bass")

    # 从第0帧开始动画，否则会出现插值问题
    bpy.context.scene.frame_set(0)

    # 根据模型类型初始化shape key值
    if model_type == "separate":
        # 分离式：处理独立的弦对象
        for string_index, string_obj in separate_strings.items():
            for shape_key in string_obj.data.shape_keys.key_blocks:
                shape_key.value = 0
                shape_key.keyframe_insert(data_path="value")
    else:
        # 合并式：处理吉他对象上的shape key
        for shape_key in guitar_obj.data.shape_keys.key_blocks:
            shape_key.value = 0
            shape_key.keyframe_insert(data_path="value")

    print("model_type:", model_type)

    missing_strings = set()
    failed_objects = {}
    total_values = 0
    written_values = 0
    last_frame = None
    steps = len(stringDicts)

    for i in range(steps):
        item = stringDicts[i]
        if item["frame"] is None:
            continue

        if i % 100 == 0:  # 每隔100步打印一次进度
            print(f"processing step {i}/{steps}")

        frame = float(item["frame"])
        stringIndex = item["stringIndex"]
        fret = item["fret"]
        influence = item["influence"]

        # 设置时间（整数帧 + 亚帧）
        set_scene_frame(frame)

        if model_type == "separate":
            # 分离式模型处理
            current_string = separate_strings.get(stringIndex, None)
        else:
            # 合并式模型处理
            current_string = guitar_obj

        if current_string is None:
            missing_strings.add(f"string{stringIndex}")
            continue

        total_values += 1
        shape_key_name = f's{stringIndex}fret{fret}'
        try:
            # 新增功能：检查并设置自定义属性"is_vib"
            if "is_vib" in current_string:
                current_string["is_vib"] = influence
                _keyframe_insert(current_string, '["is_vib"]', frame)

            current_shape_key = current_string.data.shape_keys.key_blocks.get(
                shape_key_name, None) if current_string.data.shape_keys else None

            if current_shape_key is None:
                # 找不到对应品位的形态键时回退到最大品形态键，回退也失败则记录警告
                biggest_shape_key = current_string.data.shape_keys.key_blocks.get(
                    f's{stringIndex}fret20', None) if current_string.data.shape_keys else None
                if biggest_shape_key is None:
                    missing_strings.add(shape_key_name)
                    continue
                current_shape_key = biggest_shape_key

            # 设置形状关键帧
            current_shape_key.value = influence
            _keyframe_insert(current_shape_key, "value", frame)
            written_values += 1
            if last_frame is None or frame > last_frame:
                last_frame = frame
        except Exception as e:
            failed_objects.setdefault(f"{current_string.name}:{shape_key_name}", str(e))

    if missing_strings:
        print(f"警告: 以下弦物体/形态键在场景中不存在，已跳过: {', '.join(sorted(missing_strings))}")
    if failed_objects:
        detail = "; ".join(f"{name}: {error}" for name, error in sorted(failed_objects.items()))
        print(f"警告: 以下弦动画写入关键帧失败: {detail}")

    if total_values > 0 and written_values == 0:
        raise RuntimeError("所有弦动画关键帧都未能写入（目标弦物体或形态键不存在）")

    return {
        'frames': steps,
        'written': written_values,
        'missing': sorted(missing_strings),
        'failed': failed_objects,
        'last_frame': last_frame,
    }


def find_string_objects():
    """
    查找场景中带有弦动画形态键（s{弦序号}fret{品数}）的物体列表。
    按正则匹配形态键名，不要求形态键必须是 s{i}fret20，
    最大品不是 20（或缺少 fret20）的弦模型也能正确识别。

    Returns:
        list: 带有弦动画形态键的物体列表
    """
    objects_with_shape_keys = []
    for obj in bpy.data.objects:
        # 检查物体是否有shape keys
        if obj.data and hasattr(obj.data, 'shape_keys') and obj.data.shape_keys:
            if any(STRING_SHAPE_KEY_PATTERN.match(key_name)
                   for key_name in obj.data.shape_keys.key_blocks.keys()):
                objects_with_shape_keys.append(obj)
    return objects_with_shape_keys


def clear_string_animation():
    """
    查找场景中带有弦动画形态键（s{弦序号}fret{品数}，品数不限）的物体列表，
    并清理这些物体上所有shape key的关键帧及 is_vib 属性动画。

    Returns:
        list[str]: 包含目标shape key的物体名称列表

    Raises:
        RuntimeError: 如果找不到任何带有目标shape key的物体
    """
    objects_with_shape_keys = find_string_objects()

    # 清除找到的物体上所有shape key的动画
    for obj in objects_with_shape_keys:
        # 首先归零所有shape key的值
        for shape_key_block in obj.data.shape_keys.key_blocks:
            shape_key_block.value = 0.0

        # 清除所有shape key动画数据
        if obj.data.shape_keys.animation_data:
            if obj.data.shape_keys.animation_data.action:
                # 清除所有fcurve上的关键帧
                for fcurve in obj.data.shape_keys.animation_data.action.fcurves:
                    fcurve.keyframe_points.clear()

            # 清除形态键动画数据
            obj.data.shape_keys.animation_data_clear()

        # 处理 is_vib 自定义属性动画
        if "is_vib" in obj:
            obj["is_vib"] = 0.0
            if obj.animation_data and obj.animation_data.action:
                fcurves_to_remove = []
                for fcurve in obj.animation_data.action.fcurves:
                    if '["is_vib"]' in fcurve.data_path:
                        fcurve.keyframe_points.clear()
                        if len(fcurve.keyframe_points) == 0:
                            fcurves_to_remove.append(fcurve)

                # 删除空的fcurve
                for fcurve in fcurves_to_remove:
                    obj.animation_data.action.fcurves.remove(fcurve)

    # 如果没有找到任何物体
    if not objects_with_shape_keys:
        raise RuntimeError("找不到带有弦动画的物体")

    return [obj.name for obj in objects_with_shape_keys]


if __name__ == "__main__":

    # 从外部读取json文件
    avatar = '荧_B'
    midi_name = "妖怪之山"
    track_number = [8]

    track_number_string = "_".join([str(track) for track in track_number]) if len(
        track_number) > 1 else str(track_number[0])

    left_hand_animation_file = f"G:/fretDance/output/hand_animation/{avatar}_{midi_name}_{track_number_string}_lefthand_animation.json"
    right_hand_animation_file = f"G:/fretDance/output/hand_animation/{avatar}_{midi_name}_{track_number_string}_righthand_animation.json"
    guitar_string_recorder_file = f"G:/fretDance/output/string_recorder/{midi_name}_{track_number_string}_guitar_string_recorder.json"

    clear_all_keyframe()
    animate_hand(left_hand_animation_file)
    animate_hand(right_hand_animation_file)
    animate_string(guitar_string_recorder_file)
