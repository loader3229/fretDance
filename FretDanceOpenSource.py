# FretDance-OpenSource CLI
# 以 fretDancer.ipynb 为蓝本制作的命令行工具
import argparse
import json

from src.midi.midiToNote import export_midi_info, get_tempo_changes
from src.utils.paths import (
    CONTROLLER_INFO_DIR,
    MIDI_DIR,
    OUTPUT_DIR,
    controller_info_path,
)
from FretDancer import (
    GUITAR_TYPE_OPTIONS,
    parse_fps,
    parse_string_notes,
    parse_tracks,
    resolve_midi_path,
    run_generation_pipeline,
)

VERSION = "2609"


def is_legacy_avatar(avatar: str) -> bool:
    """判断角色数据是否为旧版本格式（缺少新版右手键名 Normal_P0_H_R / Normal_P3_H_R）"""
    with open(controller_info_path(avatar), encoding="utf-8") as f:
        data = json.load(f)
    positions = data.get("RIGHT_HAND_POSITIONS", {})
    return "Normal_P0_H_R" not in positions and "Normal_P3_H_R" not in positions


def list_avatars():
    """列出所有可用的角色配置"""
    if not CONTROLLER_INFO_DIR.is_dir():
        print(f"错误：找不到角色配置目录 {CONTROLLER_INFO_DIR}")
        return []
    files = sorted(p.stem for p in CONTROLLER_INFO_DIR.glob("*.json"))
    print(f"可用角色（{CONTROLLER_INFO_DIR} 目录下）：")
    for name in files:
        if name.endswith("_E"):
            tag = "电吉他"
        elif name.endswith("_B"):
            tag = "贝斯"
        else:
            tag = "古典吉他/指弹"
        display_name = f"{name}（旧版本）" if is_legacy_avatar(name) else name
        print(f"  {display_name}  ({tag})")
    print("\n提示：以 _E 结尾的角色使用电吉他（匹克演奏），以 _B 结尾的角色使用贝斯（指弹），请确保 MIDI 也是对应的谱子。")
    print("旧版本角色使用历史数据格式，会自动选择对应版本的动画计算方法，无需额外操作。")
    return files


def cmd_info(args):
    """查看 MIDI 文件信息（对应 ipynb 第一步中的 export_midi_info）"""
    midi_path = resolve_midi_path(args.midi)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    midi_name = midi_path.stem
    if midi_path.resolve().parent == MIDI_DIR.resolve():
        print(export_midi_info(midi_name))
    else:
        print(f"MIDI 文件：{midi_path}")
        print("提示：完整曲目信息（各轨道乐器）仅支持 asset/midi 目录下的文件。")

    tempo_changes, ticks_per_beat = get_tempo_changes(midi_path)
    print("全曲的速度变化是:")
    for track, tempo, tick in tempo_changes:
        print(f"在{track}轨，tick为{tick}时，速度变为{tempo}")
    print(f"\n全曲的每拍tick数是:{ticks_per_beat}")


def cmd_generate(args):
    """执行完整的动画生成流水线（CLI 参数解析与输出封装）"""
    avatar = args.avatar
    if not controller_info_path(avatar).is_file():
        print(f"错误：找不到角色配置文件 {controller_info_path(avatar)}\n")
        list_avatars()
        return

    midi_path = resolve_midi_path(args.midi)
    if args.string_notes:
        guitar_string_notes = parse_string_notes(args.string_notes)
    elif avatar.endswith("_B"):
        guitar_string_notes = GUITAR_TYPE_OPTIONS["bass"]
    else:
        guitar_string_notes = GUITAR_TYPE_OPTIONS["guitar"]

    note_offset = args.note_offset
    if args.octave_down:
        # 兼容旧参数：--octave-down 等价于 --note-offset -12
        note_offset -= 12

    result = run_generation_pipeline(
        avatar=avatar,
        midiFilePath=midi_path,
        track_number=parse_tracks(args.tracks),
        channel_number=args.channel,
        FPS=parse_fps(args.fps),
        guitar_string_notes=guitar_string_notes,
        note_offset=note_offset,
        capo_number=args.capo,
        seed=args.seed,
        disable_barre=args.disable_barre,
        use_harm_note=args.use_harm_note,
    )

    print(f'''全部执行完毕:
recorder文件被保存到了:
  - {result["left_hand_recorder_file"]}
  - {result["right_hand_recorder_file"]}
动画文件被保存到了:
  - {result["left_hand_animation_file"]}
  - {result["right_hand_animation_file"]}
吉他弦动画文件被保存到了:
  - {result["guitar_string_recorder_file"]}
Blender 插件动画配置文件（在插件"生成动画"中选择此文件即可一键生成全部动画）:
  - {result["animation_config_file"]}''')


def main():
    parser = argparse.ArgumentParser(
        prog="FretDanceOpenSource",
        description="FretDance-OpenSource CLI：把 MIDI 文件转换为吉他演奏动画数据（以 fretDancer.ipynb 为蓝本）",
    )
    parser.add_argument("--version", action="version", version=f"FretDance-OpenSource v{VERSION}")
    subparsers = parser.add_subparsers(dest="command")

    # list 子命令：列出所有可用角色
    subparsers.add_parser("list", help="列出所有可用的角色配置")

    # info 子命令：查看 MIDI 文件信息
    parser_info = subparsers.add_parser("info", help="查看 MIDI 文件信息（速度变化、轨道乐器等）")
    parser_info.add_argument("midi", help="MIDI 文件路径，或 asset/midi 目录下的文件名（可省略 .mid 后缀）")

    # generate 子命令：生成动画
    parser_generate = subparsers.add_parser("generate", help="生成吉他演奏动画数据")
    parser_generate.add_argument("-a", "--avatar", required=True,
                                 help="角色名称，为 asset/controller_infos 目录下的 json 文件名（不含后缀），如 asuka、Pei_E")
    parser_generate.add_argument("-m", "--midi", required=True,
                                 help="MIDI 文件路径，或 asset/midi 目录下的文件名（可省略 .mid 后缀）")
    parser_generate.add_argument("-t", "--tracks", default="0",
                                 help="要使用的 MIDI 轨道编号，多个轨道用逗号分隔（默认: 0）")
    parser_generate.add_argument("-c", "--channel", type=int, default=-1,
                                 help="MIDI 通道编号，-1 表示接受所有通道（默认: -1）")
    parser_generate.add_argument("--fps", type=parse_fps, default=24,
                                 help="Blender 中的 FPS（默认: 24，支持小数如 23.976）")
    parser_generate.add_argument("-s", "--string-notes", default=None,
                                 help='自定义弦音高，用逗号分隔，如 "e, b, G, D, A, E1"。默认根据角色名后缀自动选择：_E 用电吉他，_B 用贝斯，其它用古典吉他')
    parser_generate.add_argument("--note-offset", type=int, default=0,
                                 help="MIDI 所有音符的偏移半音数（默认: 0，-12 等于降一个八度）")
    parser_generate.add_argument("--octave-down", action="store_true",
                                 help=argparse.SUPPRESS)
    parser_generate.add_argument("--capo", type=int, default=0,
                                 help="原曲变调夹所在的品数（默认: 0）")
    parser_generate.add_argument("--disable-barre", action="store_true",
                                 help="禁用横按")
    parser_generate.add_argument("--use-harm-note", action="store_true",
                                 help="启用泛音")
    parser_generate.add_argument("--seed", type=int, default=None,
                                 help="随机种子，使音符精简和左手动画抖动结果可复现（默认: 不使用固定种子）")

    args = parser.parse_args()

    try:
        if args.command == "list":
            list_avatars()
        elif args.command == "info":
            cmd_info(args)
        elif args.command == "generate":
            cmd_generate(args)
        else:
            parser.print_help()
    except (ValueError, FileNotFoundError) as exc:
        print(f"错误：{exc}")


if __name__ == "__main__":
    main()
