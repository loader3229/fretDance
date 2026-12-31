import gradio as gr

from FretDancer import (
    DEFAULT_MAX_FRET,
    GUITAR_TYPE_OPTIONS,
    main,
    parse_fps,
    parse_max_fret,
    parse_string_notes,
    parse_tracks,
    resolve_midi_path,
)
from src.midi.midiToNote import export_midi_info
from src.utils.paths import CONTROLLER_INFO_DIR, MIDI_DIR


def scan_midi_info(midi_name):
    """扫描 MIDI 文件信息，支持 asset/midi 下文件名或完整路径"""
    try:
        path = resolve_midi_path(midi_name)
    except Exception as exc:
        return f"错误：{exc}"
    if path.resolve().parent != MIDI_DIR.resolve():
        return f"MIDI 文件：{path}\n提示：完整曲目信息（各轨道乐器）仅支持 asset/midi 目录下的文件。"
    return export_midi_info(path.stem)


def check_and_exec(avatar, midiFilePath, track_numbers, channel_number, FPS, guitar_type, use_custom_string_notes, custom_string_notes, note_offset, capo_number, seed, disable_barre, use_harm_note, max_fret=DEFAULT_MAX_FRET) -> str:
    try:
        # 根据复选框的值决定使用哪个弦音高
        if use_custom_string_notes:
            guitar_string_notes = parse_string_notes(custom_string_notes)
        else:
            if guitar_type == "auto":
                resolved_guitar_type = "bass" if avatar.endswith("_B") else "guitar"
            else:
                resolved_guitar_type = guitar_type
            guitar_string_notes = GUITAR_TYPE_OPTIONS[resolved_guitar_type]

        track_number_list = parse_tracks(track_numbers)
        midi_path = resolve_midi_path(midiFilePath)

        if channel_number is None or FPS is None or capo_number is None or note_offset is None or max_fret is None:
            return "错误：通道、FPS、音符偏移、变调夹、最高品位不能为空"

        seed_value = None if seed is None else int(seed)
        result = main(
            avatar,
            str(midi_path),
            track_number_list,
            int(channel_number),
            parse_fps(FPS),
            guitar_string_notes,
            int(note_offset),
            int(capo_number),
            seed_value,
            disable_barre=bool(disable_barre),
            use_harm_note=bool(use_harm_note),
            max_fret=parse_max_fret(max_fret),
        )
        return result
    except Exception as exc:
        return f"错误：{exc}"


# 获取指定路径下的所有 JSON 和 MIDI 文件
def load_asset_files():
    json_files = sorted(
        f.stem for f in CONTROLLER_INFO_DIR.glob("*.json")
    ) if CONTROLLER_INFO_DIR.is_dir() else []
    midi_files = sorted(
        f.stem for f in MIDI_DIR.glob("*.mid")
    ) if MIDI_DIR.is_dir() else []
    return json_files, midi_files


def refresh_asset_files(current_midi, current_avatar):
    """手动刷新 MIDI 与角色下拉列表，保留当前已选值"""
    global json_files, midi_files
    json_files, midi_files = load_asset_files()
    return (
        gr.update(choices=midi_files, value=current_midi),
        gr.update(choices=json_files, value=current_avatar),
    )


json_files, midi_files = load_asset_files()

with gr.Blocks() as demo:
    with gr.Row() as avatar_selection_container:
        with gr.Column():
            refresh_assets_button = gr.Button(
                "refresh assets 刷新 MIDI 和角色列表")
            midi_dropdown = gr.Dropdown(
                midi_files,
                allow_custom_value=True,
                label="select midi 选择在目录asset/midi下面的MIDI 文件（也可直接输入完整路径）")
            submit_check_midi_button = gr.Button(
                "scan midi info扫描 MIDI 文件信息")
            midi_info_text = gr.Textbox(
                label="MIDI 文件信息", lines=4, max_lines=9)
            submit_check_midi_button.click(fn=scan_midi_info, inputs=[
                midi_dropdown], outputs=midi_info_text)

        with gr.Column() as avatar_container:
            track_numbers = gr.Textbox(
                value="0", label="select tracks 可以选择轨道，如果是多个轨道，请用逗号分隔")
            channel_number = gr.Number(
                minimum=-1, maximum=100, value=-1, step=1, precision=0,
                label="select channel 选择 MIDI 文件的通道编号，如果为-1表示接受所有通道")
            fps_number = gr.Number(
                minimum=1, maximum=120, value=30, step=0.001,
                label="set fps 设定 Blender 里的 FPS（支持小数，如 23.976）")
            # MIDI 所有音符的偏移半音数
            note_offset_number = gr.Number(
                minimum=-127, maximum=127, value=0, step=1, precision=0,
                label="note offset MIDI 所有音符的偏移半音数（默认 0，-12 等于降一个八度）")
            # 原曲变调夹是在几品
            capo_number = gr.Number(
                minimum=0, maximum=12, value=0, step=1, precision=0,
                label="capo number 原曲变调夹是在几品")
            # 随机种子：固定后同一输入可复现结果，留空则随机
            seed_number = gr.Number(
                minimum=0, maximum=2**31 - 1, value=None, step=1, precision=0,
                label="seed 随机种子（整数，留空则不固定种子）")
            max_fret_number = gr.Number(
                minimum=16, maximum=30, value=DEFAULT_MAX_FRET, step=1, precision=0,
                label="max fret 生成动作时允许使用的最高品位（16~30，默认 22）")
            disable_barre_checkbox = gr.Checkbox(
                label="disable barre 禁用横按")
            use_harm_note_checkbox = gr.Checkbox(
                label="use harmonic notes 启用泛音（默认关闭，与 CLI 一致）")

        # 创建一个新的容器
        with gr.Column() as custom_string_notes_container:
            avatar_dropdown = gr.Dropdown(
                json_files, label="select player 选择角色，后缀为_E的角色是使用的电吉他，要确保midi文件也是电吉他的谱子")  # type: ignore
            # 添加吉他类型的下拉菜单
            guitar_type_dropdown = gr.Dropdown(
                ["auto", "guitar", "bass"],
                value="auto",
                label="select guitar type 选择吉他类型（auto 按角色后缀：_B 为贝斯，其余为吉他）")
            # 将复选框和文本框添加到容器中
            use_custom_string_notes_checkbox = gr.Checkbox(
                label="use custom string notes 是否使用自定义弦音高。勾选这个以后，吉他类型的选择将变为无效")
            custom_string_notes_textbox = gr.Textbox(
                value="e, b, G, D, A, E1", label="custom string notes 可以自定义弦数量和音高，用逗号分隔，以下是标准吉他的定弦示范")

    with gr.Row() as output_container:
        submit_button = gr.Button(value="submit 提交")
        output_textbox = gr.Textbox(label="输出结果")

        submit_button.click(check_and_exec, inputs=[
            avatar_dropdown, midi_dropdown, track_numbers, channel_number, fps_number,
            guitar_type_dropdown, use_custom_string_notes_checkbox,
            custom_string_notes_textbox, note_offset_number, capo_number,
            seed_number, disable_barre_checkbox, use_harm_note_checkbox,
            max_fret_number],
            outputs=[output_textbox])

        refresh_assets_button.click(
            fn=refresh_asset_files,
            inputs=[midi_dropdown, avatar_dropdown],
            outputs=[midi_dropdown, avatar_dropdown],
        )


if __name__ == "__main__":
    demo.launch(inbrowser=True)
