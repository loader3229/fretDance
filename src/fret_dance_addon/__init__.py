# g:\fretDance\src\blender\__init__.py
import math
import os
import json
import bpy  # type: ignore
from bpy.types import Panel, Operator  # type: ignore
from bpy.props import EnumProperty, StringProperty, BoolProperty  # type: ignore
from bpy_extras.io_utils import ImportHelper, ExportHelper  # type: ignore
from .make_animation import clear_all_keyframe, clear_string_animation, animate_hand, animate_string

# 使用相对导入
from .base_states import (BaseState, Instruments, BasePositions, LeftHandStates,
                          RightHandStates, bind_guitar_objects)
from .mmd2blender import mmd2blender
from .musicdoll_import import (
    export_musicdoll_controller_info, find_musicdoll_performer,
    import_musicdoll_controller_info, is_musicdoll_electric_guitar)
from .musicdoll_animation import (
    animate_hand_musicdoll, animate_string_musicdoll,
    clear_hand_keyframes_musicdoll, clear_string_animation_musicdoll)
from .musicdoll_state import (
    load_musicdoll_left_hand_state, load_musicdoll_right_hand_state,
    set_musicdoll_left_hand_state, set_musicdoll_right_hand_state)
from .one_click_init import create_guitar_points, one_click_initialize, get_string_count

bl_info = {
    "name": "FretDance Controller Setup",
    "author": "BigHippo78",
    "version": (1, 0),
    "blender": (4, 5, 0),
    "location": "3D View > Sidebar > FretDance",
    "description": "Setup and check guitar controller objects for animation",
    "category": "Animation",
}


def _format_stats_warning(stats):
    """将 animate_hand / animate_string 返回的跳过/失败统计格式化为提示文本，无异常时返回 None"""
    if not isinstance(stats, dict):
        return None
    parts = []
    missing = stats.get('missing') or []
    if missing:
        preview = ', '.join(missing[:5])
        suffix = ' 等' if len(missing) > 5 else ''
        parts.append(f"{len(missing)}个目标不存在已跳过({preview}{suffix})")
    failed = stats.get('failed') or {}
    if failed:
        detail = '；'.join(f"{name}: {error}" for name, error in list(failed.items())[:3])
        parts.append(f"{len(failed)}个控制器写入失败({detail})")
    return "；".join(parts) if parts else None


def _extend_scene_frame_end(scene, stats):
    """按实际写入的最大帧扩展场景 frame_end（只扩展不缩短）"""
    if not isinstance(stats, dict):
        return
    last_frame = stats.get('last_frame')
    if last_frame is None:
        return
    required_end = int(math.ceil(float(last_frame)))
    if required_end > scene.frame_end:
        scene.frame_end = required_end


def _resolve_animation_path(config_path, file_path):
    """配置文件里的路径不存在时，按相对配置文件所在目录再解析一次。"""
    if not file_path or os.path.exists(file_path):
        return file_path
    if not os.path.isabs(file_path):
        candidate = os.path.normpath(
            os.path.join(os.path.dirname(config_path), file_path))
        if os.path.exists(candidate):
            return candidate
    return file_path


class FRET_DANCE_OT_setup_objects(Operator):
    """Setup all controller and recorder objects"""
    bl_idname = "fret_dance.setup_objects"
    bl_label = "设置控制与记录器"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        base_state = BaseState(Instruments(int(scene.fret_dance_instruments)))
        base_state.setup_all_objects()
        self.report({'INFO'}, "All objects have been setup")
        return {'FINISHED'}


class FRET_DANCE_OT_check_status(Operator):
    """Check the status of controller and recorder objects"""
    bl_idname = "fret_dance.check_status"
    bl_label = "检查状态"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        base_state = BaseState(Instruments(int(scene.fret_dance_instruments)))
        result = base_state.check_objects_status()
        ctrl = result['controllers']
        rec = result['recorders']
        overall = result['overall']
        summary = (f"控制器 {ctrl['existing']}/{ctrl['total']}，记录器 {rec['existing']}/{rec['total']}，"
                   f"对象总计 {overall['existing']}/{overall['total']}，完成度 {result['completion']:.1f}%")
        missing_names = result.get('missing_names', [])
        if overall['missing'] > 0:
            preview = '、'.join(missing_names[:8])
            suffix = f" 等共 {len(missing_names)} 个" if len(missing_names) > 8 else ''
            self.report(
                {'WARNING'}, f"检查完成：缺失 {overall['missing']} 个对象（{summary}）；缺失对象: {preview}{suffix}（完整列表见系统控制台）")
        else:
            self.report({'INFO'}, f"检查完成：全部对象齐全（{summary}）")
        return {'FINISHED'}


class WM_OT_mmd2blender_initialize(bpy.types.Operator):
    """初始化MMD骨骼"""
    bl_idname = "wm.mmd2blender_initialize"
    bl_label = "初始化MMD骨骼"
    bl_description = "初始化MMD骨骼以适配Blender"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        chain_length = int(context.scene.fret_dance_arm_ik_chain_length)
        try:
            # 调用mmd2blender方法，手臂 IK 链长由面板选项决定（2 或 3）
            mmd2blender(arm_ik_chain_length=chain_length)
            self.report({'INFO'}, f"MMD骨骼初始化完成（手臂IK链长={chain_length}）")
        except Exception as e:
            self.report({'ERROR'}, f"初始化失败: {str(e)}")
            return {'CANCELLED'}
        return {'FINISHED'}


class FRET_DANCE_OT_create_guitar_points(Operator):
    """按当前乐器类型创建6个定位点空物体：1弦与最低弦的0品/12品(S1_F0、S1_F12、S6_F0、S6_F12，贝斯为S4)以及右手基准位置S1_Right、S6_Right(贝斯为S4)，创建后需将它们移动到吉他的实际位置"""
    bl_idname = "fret_dance.create_guitar_points"
    bl_label = "创建吉他定位点"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        instruments = Instruments(int(context.scene.fret_dance_instruments))
        created, existed = create_guitar_points(get_string_count(instruments))
        if created:
            self.report(
                {'INFO'}, f"已创建{created}个吉他定位点，请将它们移动到对应弦的0品/12品及右手基准位置")
        else:
            self.report(
                {'INFO'}, f"{existed}个吉他定位点均已存在，无需重复创建")
        return {'FINISHED'}


class FRET_DANCE_OT_one_click_init(Operator):
    """创建控制器与记录器，根据6个吉他定位点(S1_F0、S1_F12、S6_F0、S6_F12、S1_Right、S6_Right)自动摆放指板记录器Fret_P0~P3和右手Low/End/High三个状态的记录器，并按已配置角色场景的约定自动配置子父子关系（旋转控制器挂手掌、右手手指挂拇指/手掌）。勾选「记录基准状态」时，还会把控制器姿态记录为所有左右手基准状态（右手先摆到期望位置再记录）"""
    bl_idname = "fret_dance.one_click_init"
    bl_label = "一键初始化"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        instruments = Instruments(int(scene.fret_dance_instruments))
        result = one_click_initialize(
            instruments, record_states=scene.fret_dance_one_click_record_states)

        # Fret摆放详情打印到控制台
        if result['fret_placed']:
            print("一键初始化完成，Fret_P0~P3摆放位置:")
            for recorder_name, location in result['positions'].items():
                print(
                    f"  {recorder_name}: [{location.x:.4f}, {location.y:.4f}, {location.z:.4f}]")

        # 汇总报告
        status = 'INFO'
        parts = []
        if result['fret_placed']:
            parts.append("Fret_P0~P3已根据吉他定位点摆放")
        else:
            status = 'WARNING'
            if result.get('geometry_error'):
                parts.append(f"{result['geometry_error']}，未摆放Fret_P0~P3")
            elif len(result['missing']) == 6:
                parts.append(
                    "尚未创建吉他定位点，未摆放Fret_P0~P3。请先点击「创建吉他定位点」并将它们移动到吉他的实际位置")
            else:
                parts.append(
                    f"缺少定位点({', '.join(result['missing'])})，未摆放Fret_P0~P3")

        if result['right_hand_placed']:
            parts.append("右手Low/End/High记录器已摆到吉他期望位置")

        if result['states_recorded'] is not None:
            states = result['states_recorded']
            parts.append(
                f"基准状态已记录(左手{states['left']}组、右手{states['right']}个状态)")
            if result.get('right_states_skipped'):
                parts.append("缺少有效定位点，右手基准状态未记录；摆放定位点后请重新运行")

        # 子父子关系配置结果
        topology = result.get('topology') or {}
        if topology.get('sub_parented'):
            parts.append(
                f"子父子关系已配置({len(topology['sub_parented'])}个)")

        self.report({status}, "；".join(parts))
        return {'FINISHED'}


class FRET_DANCE_OT_bind_guitar(Operator):
    """先选中吉他物体再点击：把吉他定位点(S*_F*/S*_Right)、手/手指控制器、全部记录器以及独立吉他弦物体(string*)绑定到该物体上，吉他移动时它们跟随移动。手臂/拇指IK轴心(HP/TP)不绑定，应通过「初始化mmd骨骼」挂到角色肩/腕骨骼上跟随角色（绑定保持世界位置不变）"""
    bl_idname = "fret_dance.bind_guitar"
    bl_label = "绑定到吉他物体"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.object is not None

    def execute(self, context):
        guitar_obj = context.object
        result = bind_guitar_objects(guitar_obj, bind=True)
        bound = result['bound']
        fixed = result.get('fixed', [])
        skipped = result['skipped']
        parts = []
        if bound:
            parts.append(f"已把{len(bound)}个定位点/控制器/记录器/琴弦绑定到 {guitar_obj.name}")
        if fixed:
            parts.append(f"修正了{len(fixed)}个旧绑定的父级逆矩阵")
        if not parts:
            parts.append(
                f"没有可绑定的物体（{len(skipped)}个已绑定在 {guitar_obj.name} 上）。请先创建吉他定位点与控制器")
        self.report({'INFO' if bound or fixed else 'WARNING'}, "；".join(parts))
        return {'FINISHED'}


class FRET_DANCE_OT_unbind_guitar(Operator):
    """先选中吉他物体再点击：解除定位点/控制器/记录器/独立琴弦与该物体的父子绑定，保持世界位置不变"""
    bl_idname = "fret_dance.unbind_guitar"
    bl_label = "解绑吉他物体"
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.object is not None

    def execute(self, context):
        guitar_obj = context.object
        result = bind_guitar_objects(guitar_obj, bind=False)
        unbound = result['unbound']
        if unbound:
            self.report(
                {'INFO'}, f"已解除{len(unbound)}个定位点/控制器/记录器/琴弦与 {guitar_obj.name} 的绑定")
        else:
            self.report(
                {'WARNING'}, f"没有绑定在 {guitar_obj.name} 上的定位点/控制器/记录器/琴弦，无需解绑")
        return {'FINISHED'}


_MUSICDOLL_INVALID_LEFT_STATES = {
    BasePositions.P0: [LeftHandStates.INNER],
    BasePositions.P2: [LeftHandStates.INNER],
    BasePositions.P1: [LeftHandStates.OUTER],
    BasePositions.P3: [LeftHandStates.OUTER],
}


def _right_hand_state_items(_self, _context):
    """右手状态下拉项：MusicDoll 电吉他角色额外提供摇把的 release/up/down。"""
    items = [
        ('0', "Low", "Low position"),
        ('end', "End", "End position"),
        ('3', "High", "High position"),
    ]
    performer = find_musicdoll_performer()
    if performer is not None and is_musicdoll_electric_guitar(performer):
        items.extend([
            ('release', "Release", "Vibrato bar release"),
            ('up', "Up", "Vibrato bar up"),
            ('down', "Down", "Vibrato bar down"),
        ])
    return items


class FRET_DANCE_OT_set_state(Operator):
    """Set hand states from controllers to recorders"""
    bl_idname = "fret_dance.set_state"
    bl_label = "Set"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        # 获取左手状态
        base_position = BasePositions(scene.fret_dance_base_positions)
        left_hand_state = LeftHandStates(scene.fret_dance_left_hand_states)
        right_hand_value = scene.fret_dance_right_hand_states

        performer = find_musicdoll_performer()
        if performer is not None:
            invalid_states = _MUSICDOLL_INVALID_LEFT_STATES.get(base_position, [])
            if left_hand_state in invalid_states:
                valid_states = ', '.join(
                    s.value for s in LeftHandStates if s not in invalid_states)
                self.report(
                    {'WARNING'}, f"左手不存在 {base_position.value} + {left_hand_state.value} 状态，已取消（{base_position.value} 可选状态: {valid_states}）")
                return {'CANCELLED'}
            try:
                set_musicdoll_left_hand_state(
                    base_position.value, left_hand_state.name, performer)
                set_musicdoll_right_hand_state(right_hand_value, performer)
            except Exception as e:
                self.report({'ERROR'}, f"设置 MusicDoll 状态失败: {str(e)}")
                return {'CANCELLED'}
            self.report({'INFO'}, "MusicDoll states have been set")
            return {'FINISHED'}

        base_state = BaseState(Instruments(int(scene.fret_dance_instruments)))

        # 获取右手状态
        right_hand_state = None
        for state in RightHandStates:
            if state.value == right_hand_value:
                right_hand_state = state
                break

        if right_hand_state is None:
            self.report({'ERROR'}, "Invalid right hand state")
            return {'CANCELLED'}

        # 左手状态组合不存在时直接提示并取消，避免误以为设置成功
        invalid_states = base_state.invalid_combinations.get(base_position, [])
        if left_hand_state in invalid_states:
            valid_states = ', '.join(
                s.value for s in LeftHandStates if s not in invalid_states)
            self.report(
                {'WARNING'}, f"左手不存在 {base_position.value} + {left_hand_state.value} 状态，已取消（{base_position.value} 可选状态: {valid_states}）")
            return {'CANCELLED'}

        # 设置左手状态
        base_state.transfer_left_hand_state(
            base_position, left_hand_state, direction="set")

        # 设置右手状态
        base_state.transfer_right_hand_state(right_hand_state, direction="set")

        self.report({'INFO'}, "States have been set")
        return {'FINISHED'}


class FRET_DANCE_OT_load_state(Operator):
    """Load hand states from recorders to controllers"""
    bl_idname = "fret_dance.load_state"
    bl_label = "Load"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        # 获取左手状态
        base_position = BasePositions(scene.fret_dance_base_positions)
        left_hand_state = LeftHandStates(scene.fret_dance_left_hand_states)
        right_hand_value = scene.fret_dance_right_hand_states

        performer = find_musicdoll_performer()
        if performer is not None:
            invalid_states = _MUSICDOLL_INVALID_LEFT_STATES.get(base_position, [])
            if left_hand_state in invalid_states:
                valid_states = ', '.join(
                    s.value for s in LeftHandStates if s not in invalid_states)
                self.report(
                    {'WARNING'}, f"左手不存在 {base_position.value} + {left_hand_state.value} 状态，已取消（{base_position.value} 可选状态: {valid_states}）")
                return {'CANCELLED'}
            try:
                load_musicdoll_left_hand_state(
                    base_position.value, left_hand_state.name, performer)
                load_musicdoll_right_hand_state(right_hand_value, performer)
            except Exception as e:
                self.report({'ERROR'}, f"加载 MusicDoll 状态失败: {str(e)}")
                return {'CANCELLED'}
            self.report({'INFO'}, "MusicDoll states have been loaded")
            return {'FINISHED'}

        base_state = BaseState(Instruments(int(scene.fret_dance_instruments)))

        # 获取右手状态
        right_hand_state = None
        for state in RightHandStates:
            if state.value == right_hand_value:
                right_hand_state = state
                break

        if right_hand_state is None:
            self.report({'ERROR'}, "Invalid right hand state")
            return {'CANCELLED'}

        # 左手状态组合不存在时直接提示并取消，避免误以为加载成功
        invalid_states = base_state.invalid_combinations.get(base_position, [])
        if left_hand_state in invalid_states:
            valid_states = ', '.join(
                s.value for s in LeftHandStates if s not in invalid_states)
            self.report(
                {'WARNING'}, f"左手不存在 {base_position.value} + {left_hand_state.value} 状态，已取消（{base_position.value} 可选状态: {valid_states}）")
            return {'CANCELLED'}

        # 加载左手状态
        base_state.transfer_left_hand_state(
            base_position, left_hand_state, direction="load")

        # 加载右手状态
        base_state.transfer_right_hand_state(
            right_hand_state, direction="load")

        self.report({'INFO'}, "States have been loaded")
        return {'FINISHED'}


class FRET_DANCE_OT_export_info(Operator, ExportHelper):
    """Export controller information to JSON file"""
    bl_idname = "fret_dance.export_info"
    bl_label = "Export Controller Info"
    bl_options = {'REGISTER', 'UNDO'}

    # ExportHelper mixin class uses this
    filename_ext = ".json"

    __annotations__ = {
        "filter_glob": StringProperty(
            default="*.json",
            options={'HIDDEN'},
            maxlen=255,
        )
    }

    def execute(self, context):
        try:
            # 当前场景是 MusicDoll 配置的演奏者时，直接从 MusicDoll 状态导出
            performer = find_musicdoll_performer()
            if performer is not None:
                export_musicdoll_controller_info(self.filepath, performer)
                self.report(
                    {'INFO'}, f"MusicDoll 角色信息已按 musicdoll 右手格式导出到 {self.filepath}")
                return {'FINISHED'}

            scene = context.scene
            base_state = BaseState(Instruments(int(scene.fret_dance_instruments)))
            # 导出控制器信息
            base_state.export_controller_info(self.filepath)
        except Exception as e:
            self.report({'ERROR'}, f"导出控制器信息失败: {str(e)}")
            return {'CANCELLED'}

        self.report({'INFO'}, f"Controller info exported to {self.filepath}")
        return {'FINISHED'}


class FRET_DANCE_OT_import_info(Operator, ImportHelper):
    """Import controller information from JSON file"""
    bl_idname = "fret_dance.import_info"
    bl_label = "Import Controller Info"
    bl_options = {'REGISTER', 'UNDO'}

    # ExportHelper mixin class uses this
    filename_ext = ".json"

    __annotations__ = {
        "filter_glob": StringProperty(
            default="*.json",
            options={'HIDDEN'},
            maxlen=255,
        )
    }

    def execute(self, context):
        scene = context.scene
        # 当前场景是 MusicDoll 配置的演奏者时，写回骨架的 fret_dance_controller_data
        performer = find_musicdoll_performer()
        if performer is not None:
            try:
                result = import_musicdoll_controller_info(self.filepath, performer)
            except Exception as e:
                self.report({'ERROR'}, f"导入 MusicDoll 角色信息失败: {str(e)}")
                return {'CANCELLED'}
            warnings = result.get('warnings') or []
            skeleton_name = performer['skeleton'].name
            if warnings:
                preview = '；'.join(warnings[:3])
                suffix = f' 等{len(warnings)}项' if len(warnings) > 3 else ''
                self.report(
                    {'WARNING'}, f"MusicDoll 角色信息已写回骨架 {skeleton_name}，但部分数据被跳过: {preview}{suffix}")
            else:
                self.report(
                    {'INFO'}, f"MusicDoll 角色信息已写回骨架 {skeleton_name}（左手 {result['left']} 组、右手 {result['right']} 个状态）")
            return {'FINISHED'}

        base_state = BaseState(Instruments(int(scene.fret_dance_instruments)))

        try:
            # 导入控制器信息
            result = base_state.import_controller_info(self.filepath)
        except Exception as e:
            self.report({'ERROR'}, f"Import Controller Info Error: {str(e)}")
            return {'CANCELLED'}

        warnings = result.get('warnings') if isinstance(result, dict) else None
        if warnings:
            preview = '；'.join(warnings[:3])
            suffix = f' 等{len(warnings)}项' if len(warnings) > 3 else ''
            self.report(
                {'WARNING'}, f"Controller info imported from {self.filepath}，但部分数据被跳过: {preview}{suffix}")
        else:
            self.report({'INFO'}, f"Controller info imported from {self.filepath}")
        return {'FINISHED'}


class FRET_DANCE_OT_select_animation_file(Operator, ImportHelper):
    """Select animation configuration file"""
    bl_idname = "fret_dance.select_animation_file"
    bl_label = "Select Animation Config"
    bl_options = {'REGISTER', 'UNDO'}

    # ImportHelper mixin class uses this
    filename_ext = ".json"

    __annotations__ = {
        "filter_glob": StringProperty(
            default="*.json",
            options={'HIDDEN'},
            maxlen=255,
        )
    }

    def execute(self, context):

        # 验证JSON文件结构
        try:
            with open(self.filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # 检查必需的键是否存在
            required_keys = [
                "guitar_string_recorder_file",
                "left_hand_animation_file",
                "right_hand_animation_file"
            ]

            missing_keys = []
            for key in required_keys:
                if key not in data:
                    missing_keys.append(key)

            if missing_keys:
                self.report(
                    {'ERROR'}, f"Missing keys in JSON file: {', '.join(missing_keys)}")
                return {'CANCELLED'}

            # 检查文件路径是否存在
            missing_files = []
            for key in required_keys:
                file_path = _resolve_animation_path(self.filepath, data[key])
                if not os.path.exists(file_path):
                    missing_files.append(file_path)

            if missing_files:
                self.report(
                    {'WARNING'}, f"Following files not found: {', '.join(missing_files)}")

            self.report({'INFO'}, "Animation config file loaded successfully")
            # 设置选中的文件路径
            context.scene.fret_dance_animation_file = self.filepath
            return {'FINISHED'}

        except json.JSONDecodeError as e:
            self.report({'ERROR'}, f"Invalid JSON format: {str(e)}")
            return {'CANCELLED'}
        except Exception as e:
            self.report({'ERROR'}, f"Error reading file: {str(e)}")
            return {'CANCELLED'}


class FRET_DANCE_OT_generate_left_hand_animation(Operator):
    """Generate left hand animation from selected config file"""
    bl_idname = "fret_dance.generate_left_hand_animation"
    bl_label = "Generate Left Hand Animation"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        config_path = scene.fret_dance_animation_file

        # 检查是否选择了配置文件
        if not config_path or not os.path.exists(config_path):
            self.report(
                {'ERROR'}, "Please select a valid animation configuration file")
            return {'CANCELLED'}

        try:
            # 读取配置文件
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)

            left_file = _resolve_animation_path(
                config_path, config.get('left_hand_animation_file'))
            if not left_file or not os.path.exists(left_file):
                self.report(
                    {'WARNING'}, "Left hand animation file not found or specified")
                return {'CANCELLED'}

            performer = find_musicdoll_performer()
            if performer is not None:
                # MusicDoll 场景：清关键帧保留驱动器，按局部坐标写入
                clear_hand_keyframes_musicdoll("Left_Hand_Controllers", performer)
                stats = animate_hand_musicdoll(left_file, performer)
            else:
                # 清除左手现有关键帧
                clear_all_keyframe("Left_Hand_Controllers")

                # 应用左手动画数据
                stats = animate_hand(left_file)
            _extend_scene_frame_end(scene, stats)
            warning = _format_stats_warning(stats)
            if warning:
                self.report(
                    {'WARNING'}, f"Left hand animation generation completed partially: {warning}")
            else:
                self.report(
                    {'INFO'}, "Left hand animation generation completed")
            return {'FINISHED'}

        except Exception as e:
            self.report(
                {'ERROR'}, f"Failed to generate left hand animation: {str(e)}")
            return {'CANCELLED'}


class FRET_DANCE_OT_generate_right_hand_animation(Operator):
    """Generate right hand animation from selected config file"""
    bl_idname = "fret_dance.generate_right_hand_animation"
    bl_label = "Generate Right Hand Animation"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        config_path = scene.fret_dance_animation_file

        # 检查是否选择了配置文件
        if not config_path or not os.path.exists(config_path):
            self.report(
                {'ERROR'}, "Please select a valid animation configuration file")
            return {'CANCELLED'}

        try:
            # 读取配置文件
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)

            right_file = _resolve_animation_path(
                config_path, config.get('right_hand_animation_file'))
            if not right_file or not os.path.exists(right_file):
                self.report(
                    {'WARNING'}, "Right hand animation file not found or specified")
                return {'CANCELLED'}

            performer = find_musicdoll_performer()
            if performer is not None:
                # MusicDoll 场景：清关键帧保留驱动器，按局部坐标写入
                clear_hand_keyframes_musicdoll("Right_Hand_Controllers", performer)
                stats = animate_hand_musicdoll(right_file, performer)
            else:
                # 清除右手现有关键帧
                clear_all_keyframe("Right_Hand_Controllers")

                # 应用右手动画数据
                stats = animate_hand(right_file)
            _extend_scene_frame_end(scene, stats)
            warning = _format_stats_warning(stats)
            if warning:
                self.report(
                    {'WARNING'}, f"Right hand animation generation completed partially: {warning}")
            else:
                self.report(
                    {'INFO'}, "Right hand animation generation completed")
            return {'FINISHED'}

        except Exception as e:
            self.report(
                {'ERROR'}, f"Failed to generate right hand animation: {str(e)}")
            return {'CANCELLED'}


class FRET_DANCE_OT_generate_string_animation(Operator):
    """Generate string animation from selected config file"""
    bl_idname = "fret_dance.generate_string_animation"
    bl_label = "Generate String Animation"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        config_path = scene.fret_dance_animation_file

        # 检查是否选择了配置文件
        if not config_path or not os.path.exists(config_path):
            self.report(
                {'ERROR'}, "Please select a valid animation configuration file")
            return {'CANCELLED'}

        try:
            # 读取配置文件
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)

            string_file = _resolve_animation_path(
                config_path, config.get('guitar_string_recorder_file'))
            if not string_file or not os.path.exists(string_file):
                self.report(
                    {'WARNING'}, "String animation file not found or specified")
                return {'CANCELLED'}

            performer = find_musicdoll_performer()
            if performer is not None:
                # MusicDoll 场景：写到演奏者登记的乐器，兼容 up/down 形态键
                clear_string_animation_musicdoll(performer)
                stats = animate_string_musicdoll(string_file, performer)
            else:
                clear_string_animation()

                # 应用弦动画数据
                stats = animate_string(string_file)
            _extend_scene_frame_end(scene, stats)
            warning = _format_stats_warning(stats)
            if warning:
                self.report(
                    {'WARNING'}, f"String animation generation completed partially: {warning}")
            else:
                self.report({'INFO'}, "String animation generation completed")
            return {'FINISHED'}

        except Exception as e:
            self.report(
                {'ERROR'}, f"Failed to generate string animation: {str(e)}")
            return {'CANCELLED'}


class FRET_DANCE_OT_generate_all_animation(Operator):
    """Generate all animations from selected config file"""
    bl_idname = "fret_dance.generate_all_animation"
    bl_label = "Generate All Animations"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        scene = context.scene
        config_path = scene.fret_dance_animation_file

        # 检查是否选择了配置文件
        if not config_path or not os.path.exists(config_path):
            self.report(
                {'ERROR'}, "Please select a valid animation configuration file")
            return {'CANCELLED'}

        try:
            # 读取配置文件
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
        except Exception as e:
            self.report(
                {'ERROR'}, f"Failed to read animation config: {str(e)}")
            return {'CANCELLED'}

        left_file = _resolve_animation_path(
            config_path, config.get('left_hand_animation_file'))
        right_file = _resolve_animation_path(
            config_path, config.get('right_hand_animation_file'))
        string_file = _resolve_animation_path(
            config_path, config.get('guitar_string_recorder_file'))
        has_left = bool(left_file) and os.path.exists(left_file)
        has_right = bool(right_file) and os.path.exists(right_file)
        has_string = bool(string_file) and os.path.exists(string_file)

        if not (has_left or has_right or has_string):
            self.report({'ERROR'}, "No animation files found or specified")
            return {'CANCELLED'}

        performer = find_musicdoll_performer()
        success_count = 0
        warnings_parts = []

        # 先确认文件存在再清除对应关键帧，各项动画互不阻塞
        if has_left:
            try:
                if performer is not None:
                    clear_hand_keyframes_musicdoll("Left_Hand_Controllers", performer)
                    stats = animate_hand_musicdoll(left_file, performer)
                else:
                    clear_all_keyframe("Left_Hand_Controllers")
                    stats = animate_hand(left_file)
                _extend_scene_frame_end(scene, stats)
                success_count += 1
                warning = _format_stats_warning(stats)
                if warning:
                    warnings_parts.append(f"Left hand: {warning}")
            except Exception as e:
                warnings_parts.append(f"Left hand failed: {e}")
        else:
            self.report(
                {'WARNING'}, "Left hand animation file not found or specified")

        if has_right:
            try:
                if performer is not None:
                    clear_hand_keyframes_musicdoll("Right_Hand_Controllers", performer)
                    stats = animate_hand_musicdoll(right_file, performer)
                else:
                    clear_all_keyframe("Right_Hand_Controllers")
                    stats = animate_hand(right_file)
                _extend_scene_frame_end(scene, stats)
                success_count += 1
                warning = _format_stats_warning(stats)
                if warning:
                    warnings_parts.append(f"Right hand: {warning}")
            except Exception as e:
                warnings_parts.append(f"Right hand failed: {e}")
        else:
            self.report(
                {'WARNING'}, "Right hand animation file not found or specified")

        if has_string:
            try:
                if performer is not None:
                    clear_string_animation_musicdoll(performer)
                    stats = animate_string_musicdoll(string_file, performer)
                else:
                    clear_string_animation()
                    stats = animate_string(string_file)
                _extend_scene_frame_end(scene, stats)
                success_count += 1
                warning = _format_stats_warning(stats)
                if warning:
                    warnings_parts.append(f"String: {warning}")
            except Exception as e:
                warnings_parts.append(f"String failed: {e}")
        else:
            self.report(
                {'WARNING'}, "String animation file not found or specified")

        if success_count > 0:
            if warnings_parts:
                self.report(
                    {'WARNING'}, f"All animations generation completed with warnings: {'; '.join(warnings_parts)}")
            else:
                self.report({'INFO'}, "All animations generation completed")
            return {'FINISHED'}

        detail = '; '.join(warnings_parts) if warnings_parts else 'unknown error'
        self.report(
            {'ERROR'}, f"Failed to generate animations: {detail}")
        return {'CANCELLED'}


class FRET_DANCE_PT_main_panel(Panel):
    """Creates a Panel in the 3D View sidebar"""
    bl_label = "FretDance Controller Setup"
    bl_idname = "FRET_DANCE_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "FretDance"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        performer = find_musicdoll_performer()

        # 第一大块：INIT（MusicDoll 角色自带控制器与状态，隐藏初始化面板）
        if performer is None:
            box = layout.box()
            box.label(text="初始化", icon='TOOL_SETTINGS')
            row = box.row()
            row.prop(scene, "fret_dance_instruments")

            # 一键初始化
            one_click_box = box.box()
            one_click_box.label(text="一键初始化", icon='CHECKMARK')
            one_click_box.label(text="先创建定位点并移到弦上，再一键初始化", icon='INFO')
            row = one_click_box.row()
            row.operator("fret_dance.create_guitar_points")
            row = one_click_box.row()
            row.prop(scene, "fret_dance_one_click_record_states")
            row = one_click_box.row()
            row.operator("fret_dance.one_click_init")
            # 绑定到吉他物体：选中吉他后点击，移动吉他时定位点与控制器跟随移动
            row = box.row(align=True)
            row.operator("fret_dance.bind_guitar")
            row.operator("fret_dance.unbind_guitar")

            row = box.row(align=True)
            row.operator("fret_dance.check_status")
            row.operator("fret_dance.setup_objects")
            row = box.row()
            row.prop(scene, "fret_dance_arm_ik_chain_length")
            row = box.row()
            row.operator("wm.mmd2blender_initialize", text="初始化mmd骨骼")

        # 第二大块：Choose left hand state
        box = layout.box()
        box.label(text="选择左手状态", icon='HAND')
        row = box.row()
        row.prop(scene, "fret_dance_base_positions")
        row = box.row()
        row.prop(scene, "fret_dance_left_hand_states")

        # 第三大块：Choose right hand state
        box = layout.box()
        box.label(text="选择右手状态", icon='RIGHTARROW_THIN')
        row = box.row()
        row.prop(scene, "fret_dance_right_hand_states")

        # 第四大块：Set and Load
        box = layout.box()
        box.label(text="设置与加载", icon='FILE_REFRESH')
        row = box.row(align=True)
        row.operator("fret_dance.set_state")
        row.operator("fret_dance.load_state")

        # 保存控制信息
        box = layout.box()
        box.label(text="导入/导出人物信息", icon='EXPORT')
        row = box.row(align=True)
        row.operator("fret_dance.import_info", text="导入")
        row.operator("fret_dance.export_info", text="导出")

        # 动画生成部分
        box = layout.box()
        box.label(text="生成动画", icon='PLAY')
        if performer is not None:
            box.label(text=f"MusicDoll 演奏者: {performer['name']}", icon='INFO')
        row = box.row()
        row.prop(scene, "fret_dance_animation_file", text="")
        row = box.row()
        row.operator("fret_dance.select_animation_file", text="选择动画文件")

        row = box.row(align=True)
        row.operator("fret_dance.generate_left_hand_animation",
                     text="左手动画")
        row.operator("fret_dance.generate_right_hand_animation",
                     text="右手动画")

        row = box.row(align=True)
        row.operator("fret_dance.generate_string_animation", text="弦动画")
        row = box.row()
        row.operator("fret_dance.generate_all_animation", text="一键生成全部动画")


def register():
    # 注册枚举属性
    bpy.types.Scene.fret_dance_instruments = EnumProperty(
        name="Instrument",
        description="Select instrument type",
        items=[
            ('0', "Finger Style Guitar", "Finger style guitar"),
            ('1', "Electric Guitar", "Electric guitar"),
            ('2', "Bass", "Bass guitar"),
        ],
        default='0'
    )

    bpy.types.Scene.fret_dance_base_positions = EnumProperty(
        name="Position",
        description="Select base position",
        items=[
            ('P0', "P0", "Position 0"),
            ('P1', "P1", "Position 1"),
            ('P2', "P2", "Position 2"),
            ('P3', "P3", "Position 3"),
        ],
        default='P0'
    )

    bpy.types.Scene.fret_dance_left_hand_states = EnumProperty(
        name="State",
        description="Select left hand state",
        items=[
            ('Normal', "Normal", "Normal state"),
            ('Outer', "Outer", "Outer state"),
            ('Inner', "Inner", "Inner state"),
            ('Barre', "Barre", "Barre state"),
        ],
        default='Normal'
    )

    bpy.types.Scene.fret_dance_right_hand_states = EnumProperty(
        name="State",
        description="Select right hand state",
        items=_right_hand_state_items,
        default=0
    )

    bpy.types.Scene.fret_dance_animation_file = StringProperty(
        name="Animation Config File",
        description="Path to animation configuration JSON file",
        subtype='FILE_PATH'
    )

    bpy.types.Scene.fret_dance_one_click_record_states = BoolProperty(
        name="记录基准状态",
        description="一键初始化时，将当前控制器姿态记录为所有左手组合(P0~P3 × Normal/Outer/Inner/Barre，跳过无效组合)和右手3个状态的基准状态。注意: 重复运行会用当前姿态覆盖已记录的状态数据，仅更新Fret点时可取消勾选",
        default=True
    )

    bpy.types.Scene.fret_dance_arm_ik_chain_length = EnumProperty(
        name="手臂IK链长",
        description="初始化mmd骨骼时手臂 MCH_ひじ IK 约束的链长。2: 仅 MCH_ひじ → MCH_腕（默认）；3: 额外包含肩C，兼容旧版模型",
        items=[
            ('2', "2", "链长 2：MCH_ひじ → MCH_腕"),
            ('3', "3", "链长 3：包含肩C，兼容旧版模型"),
        ],
        default='2'
    )

    # 注册类
    bpy.utils.register_class(FRET_DANCE_OT_setup_objects)
    bpy.utils.register_class(FRET_DANCE_OT_check_status)
    bpy.utils.register_class(FRET_DANCE_OT_create_guitar_points)
    bpy.utils.register_class(FRET_DANCE_OT_one_click_init)
    bpy.utils.register_class(FRET_DANCE_OT_bind_guitar)
    bpy.utils.register_class(FRET_DANCE_OT_unbind_guitar)
    bpy.utils.register_class(FRET_DANCE_OT_set_state)
    bpy.utils.register_class(FRET_DANCE_OT_load_state)
    bpy.utils.register_class(FRET_DANCE_OT_export_info)
    bpy.utils.register_class(FRET_DANCE_OT_import_info)
    bpy.utils.register_class(WM_OT_mmd2blender_initialize)
    bpy.utils.register_class(FRET_DANCE_PT_main_panel)
    bpy.utils.register_class(FRET_DANCE_OT_select_animation_file)
    bpy.utils.register_class(FRET_DANCE_OT_generate_left_hand_animation)
    bpy.utils.register_class(FRET_DANCE_OT_generate_right_hand_animation)
    bpy.utils.register_class(FRET_DANCE_OT_generate_string_animation)
    bpy.utils.register_class(FRET_DANCE_OT_generate_all_animation)


def unregister():
    # 注销类
    bpy.utils.unregister_class(FRET_DANCE_PT_main_panel)
    bpy.utils.unregister_class(FRET_DANCE_OT_export_info)
    bpy.utils.unregister_class(FRET_DANCE_OT_import_info)
    bpy.utils.unregister_class(FRET_DANCE_OT_load_state)
    bpy.utils.unregister_class(FRET_DANCE_OT_set_state)
    bpy.utils.unregister_class(FRET_DANCE_OT_check_status)
    bpy.utils.unregister_class(FRET_DANCE_OT_setup_objects)
    bpy.utils.unregister_class(FRET_DANCE_OT_one_click_init)
    bpy.utils.unregister_class(FRET_DANCE_OT_create_guitar_points)
    bpy.utils.unregister_class(FRET_DANCE_OT_bind_guitar)
    bpy.utils.unregister_class(FRET_DANCE_OT_unbind_guitar)
    bpy.utils.unregister_class(WM_OT_mmd2blender_initialize)
    bpy.utils.unregister_class(FRET_DANCE_OT_select_animation_file)
    bpy.utils.unregister_class(FRET_DANCE_OT_generate_all_animation)
    bpy.utils.unregister_class(FRET_DANCE_OT_generate_string_animation)
    bpy.utils.unregister_class(FRET_DANCE_OT_generate_right_hand_animation)
    bpy.utils.unregister_class(FRET_DANCE_OT_generate_left_hand_animation)

    # 删除属性
    del bpy.types.Scene.fret_dance_instruments
    del bpy.types.Scene.fret_dance_base_positions
    del bpy.types.Scene.fret_dance_left_hand_states
    del bpy.types.Scene.fret_dance_right_hand_states
    del bpy.types.Scene.fret_dance_animation_file
    del bpy.types.Scene.fret_dance_one_click_record_states
    del bpy.types.Scene.fret_dance_arm_ik_chain_length


if __name__ == "__main__":
    register()
