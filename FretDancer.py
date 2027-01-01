"""FretDance core pipeline: turn a MIDI file into guitar hand animations.

基本思路：
1. midi 文件转化成和弦列表 ChordNotes（暂时不考虑时值节拍等问题，只考虑音高和先后顺序）。
2. 生成一个初始化的左手指型 dancer（第一把位，所有手指都在 3 弦，全部悬空）。
3. 用初始指型尝试去按第一个和弦 ChordNote：
   先得到当前和弦 ChordNote 所有可能的位置 Chord，把和弦里的每个音符 note 分解成可能的
   位置 position；组合所有可能的位置 Chords，过滤掉不可能在吉他上存在的位置组合；
   对每个位置 Chord 求解所有可能的按法，淘汰后只保留前 N 个行动力消耗最小的 dancer。
4. 用上一步得到的所有指型 dancer 处理接下来的和弦，并返回 N 个 dancer。
5. 依次处理完所有和弦，返回最终最优指型 dancer 并提取它的轨迹。
"""
import itertools
import json
import math
from pathlib import Path
from typing import List

import numpy as np
from mido import MidiFile
from tqdm import tqdm

from src.HandPoseRecorder import HandPoseRecordPool, HandPoseRecorder, RightHandRecorder
from src.animate.animate import leftHand2Animation, rightHand2Animation, ElectronicRightHand2Animation, addPitchwheel, animated_guitar_string
from src.guitar.Guitar import Guitar
from src.guitar.GuitarString import DEFAULT_MAX_FRET, createGuitarStrings, getKeynoteByValue
from src.guitar.MusicNote import MusicNote
from src.hand.LeftFinger import LeftFinger, get_string_indices
from src.hand.LeftHand import LeftHand
from src.hand.RightHand import RightHand, generatePossibleRightHands
from src.midi.midiToNote import calculate_frame, export_midi_info, get_tempo_changes, midiToGuitarNotes, processedNotes
from src.utils.avatar_adapter import get_right_hand_format, load_avatar_data
from src.utils.musicdoll_convert import convert_animation_to_musicdoll
from src.utils.paths import (
    MIDI_DIR,
    OUTPUT_ANIMATION_CONFIG_DIR,
    OUTPUT_HAND_ANIMATION_DIR,
    OUTPUT_HAND_RECORDER_DIR,
    OUTPUT_MIDI_INFO_DIR,
    OUTPUT_STRING_RECORDER_DIR,
    ensure_output_dirs,
    midi_path,
)
from src.utils.utils import convertChordTofingerPositions, convertNotesToChord

# 各吉他类型的默认弦音高（从高音弦到低音弦排列），根据角色名后缀自动选择：
# _E 后缀用电吉他，_B 后缀用贝斯，其它用古典吉他
GUITAR_TYPE_OPTIONS = {
    "guitar": ["e", "b", "G", "D", "A", "E1"],
    "bass": ["G1", "D1", "A1", "E2"],
}

# 最高可用品位的可调范围
MAX_FRET_MIN = 16
MAX_FRET_MAX = 30


def resolve_midi_path(midi_arg: str) -> Path:
    """解析 MIDI 路径，支持完整路径或 asset/midi 下的文件名（可省略 .mid 后缀）"""
    candidates = [
        Path(midi_arg),
        MIDI_DIR / midi_arg,
        MIDI_DIR / (midi_arg + ".mid"),
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError(
        f"找不到 MIDI 文件：{midi_arg}\n"
        f"尝试过的路径：{candidates}\n"
        f"提示：可以把 MIDI 文件放到 {MIDI_DIR} 目录下，然后用文件名（不含后缀）来引用。"
    )


def parse_string_notes(notes_str: str) -> list:
    """解析自定义弦音高字符串，如 "e, b, G, D, A, E1\""""
    notes = [n.strip() for n in notes_str.replace("，", ",").split(",") if n.strip()]
    for note in notes:
        if getKeynoteByValue(note) is False:
            raise ValueError(f"无效的弦音高：{note}")
    if len(notes) < 2:
        raise ValueError("弦音高至少需要两根弦")
    return notes


def parse_tracks(tracks_str: str) -> list:
    """解析轨道编号字符串，如 "0,1\""""
    try:
        tracks = [int(t.strip()) for t in tracks_str.split(",") if t.strip()]
    except ValueError:
        raise ValueError(f"无效的轨道编号：{tracks_str}（多个轨道请用逗号分隔，如 0,1）")
    if not tracks:
        raise ValueError("轨道编号不能为空")
    return tracks


def parse_fps(value) -> int | float:
    """解析 FPS：必须大于 0；整数值返回 int，否则返回 float（如 23.976）"""
    try:
        fps = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"无效的 FPS：{value}")
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError(f"FPS 必须大于 0，当前为：{value}")
    if fps.is_integer():
        return int(fps)
    return fps


def parse_max_fret(value) -> int:
    """解析最高可用品位：必须为 16~30 之间的整数"""
    try:
        max_fret = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"无效的最高品位：{value}")
    if not math.isfinite(max_fret) or not max_fret.is_integer():
        raise ValueError(f"最高品位必须为整数：{value}")
    max_fret = int(max_fret)
    if max_fret < MAX_FRET_MIN or max_fret > MAX_FRET_MAX:
        raise ValueError(
            f"最高品位必须在 {MAX_FRET_MIN}~{MAX_FRET_MAX} 之间，当前为：{value}")
    return max_fret


def list_track_note_counts(midi_path: str) -> list:
    """列出 MIDI 文件每个轨道的名称和音符数，返回 (轨道号, 名称, 音符数) 列表"""
    mid_file = MidiFile(midi_path)
    tracks = []
    for index, track in enumerate(mid_file.tracks):
        note_count = sum(
            1 for msg in track if msg.type == "note_on" and msg.velocity > 0)
        name = track.name.strip() if track.name else ""
        tracks.append((index, name, note_count))
    return tracks


def generateLeftHandRecorder(guitarNote, guitar: Guitar, handPoseRecordPool: HandPoseRecordPool, current_recorder_num: int, previous_recorder_num: int, seed=None):
    notes = guitarNote.get("notes", False)
    if notes == False:
        return current_recorder_num, previous_recorder_num
    real_tick = guitarNote["real_tick"]
    min_note = guitar.guitarStrings[-1].getBaseNote()
    max_note = guitar.guitarStrings[0].getBaseNote() + guitar.max_fret
    notes = processedNotes(notes, min_note, max_note, seed)

    # calculate all possible chords, including the position information of notes on the guitar. 计算所有可能的和弦,包含音符在吉他上的位置信息。
    chords = convertNotesToChord(notes, guitar)

    # init current record list. 记录池先更新初始化当前记录列表。
    handPoseRecordPool.readyForRecord()
    fingerPositionsList = []
    handPoseRecordCount = 0

    # calculate all possible fingerings, including the position information of fingers on the guitar. 计算所有可能的按法，包含手指在吉他上的位置信息。
    for chord in chords:
        possibleFingerPositions = convertChordTofingerPositions(chord)
        if len(possibleFingerPositions) == 0:
            continue
        fingerPositionsList += possibleFingerPositions

    if len(fingerPositionsList) == 0:
        print(
            f"当前时间是{real_tick}，当前notes是{notes},没有找到合适的按法。这是所有的chords：{chords}。")

    for handPoseRecord, fingerPositions in itertools.product(handPoseRecordPool.preHandPoseRecordPool, fingerPositionsList):
        oldhand = handPoseRecord.currentHandPose()

        # Iterate through the list of fingerings, generate a new LeftHand object based on the fingering. 遍历按法列表，根据按法生成新的LeftHand对象。
        all_fingers, entropy, use_barre = oldhand.generateNextHands(
            guitar, fingerPositions)

        if all_fingers is not None:
            new_entropy = handPoseRecord.currentEntropy + entropy
            insert_index = handPoseRecordPool.check_insert_index(new_entropy)
            # 当新手型符合插入记录器条件时
            if insert_index != -1:
                newHandPoseRecord = HandPoseRecorder()
                new_hand = LeftHand(all_fingers, use_barre)

                newHandPoseRecord.handPoseList = handPoseRecord.handPoseList + \
                    [new_hand]
                newHandPoseRecord.currentEntropy = handPoseRecord.currentEntropy + entropy
                newHandPoseRecord.entropys = handPoseRecord.entropys + \
                    [new_entropy]
                newHandPoseRecord.real_ticks = handPoseRecord.real_ticks + \
                    [real_tick]

                handPoseRecordPool.insert_new_hand_pose_recorder(
                    newHandPoseRecord, insert_index)
                handPoseRecordCount += 1

    previous_recorder_num = current_recorder_num
    current_recorder_num = len(handPoseRecordPool.curHandPoseRecordPool)

    if current_recorder_num < previous_recorder_num:
        print(
            f"当前record数量是{current_recorder_num}，上一次record数量是{previous_recorder_num}，这一轮操作一共append了{handPoseRecordCount}个record。")
        print(f"此时的real_tick是{real_tick},此时的notes是：{notes},对应的音符是：")
        for note in notes:
            musice_note = MusicNote(note)
            print(musice_note.key)

    # 如果无法生成正常的按法，就重复最后一个record
    if current_recorder_num == 0:

        defalut_hand = handPoseRecordPool.preHandPoseRecordPool[-1].currentHandPose(
        )
        for hand_recorder in handPoseRecordPool.preHandPoseRecordPool:
            new_hand_recorder = HandPoseRecorder()
            new_hand_recorder.handPoseList = hand_recorder.handPoseList + \
                [defalut_hand]
            new_hand_recorder.currentEntropy = hand_recorder.currentEntropy
            new_hand_recorder.entropys = hand_recorder.entropys + [0]
            new_hand_recorder.real_ticks = hand_recorder.real_ticks + [real_tick]
            handPoseRecordPool.insert_new_hand_pose_recorder(
                new_hand_recorder, 0)

    return current_recorder_num, previous_recorder_num


def update_recorder_pool(total_steps: int, guitar: Guitar, handPoseRecordPool: HandPoseRecordPool, notes_map, current_recorder_num, previous_recorder_num, seed=None):
    with tqdm(total=total_steps, desc="Processing", ncols=100, unit="step") as progress:
        for i in range(0, total_steps):
            guitarNote = notes_map[i]
            current_recorder_num, previous_recorder_num = generateLeftHandRecorder(
                guitarNote, guitar, handPoseRecordPool, current_recorder_num, previous_recorder_num, seed)
            progress.update(1)


def generateRightHandRecorder(item, rightHandRecordPool, current_recorder_num, previous_recorder_num, max_string_index):
    real_tick = item["real_tick"]
    leftHand = item["leftHand"]
    touchedStrings = []

    for finger in leftHand:
        if finger["fingerIndex"] == -1 or 5 > finger["fingerInfo"]["press"] > 0:
            for string_index in get_string_indices(finger["fingerInfo"]):
                touchedStrings.append(string_index)

    if touchedStrings == []:
        return
    rightHandRecordPool.readyForRecord()

    # usedStrings元素去重
    touchedStrings = list(set(touchedStrings))
    # usedStrings进行从高到低的排序
    touchedStrings.sort(reverse=True)

    # 右手模型固定为 p/i/m/a 四个位置，每个手指只能记录一根弦；
    # 重复的 p 会产生 5 个位置并导致下游 i/m/a 索引错位、漏弦，因此不再生成双 p 指法。
    allFingers = ["p", "i", "m", "a"]
    allstrings = list(range(max_string_index + 1))

    possibleCombinations = generatePossibleRightHands(
        touchedStrings, allFingers, allstrings)

    if len(possibleCombinations) == 0:
        print(f"当前要拨动的弦是{touchedStrings}，没有找到合适的右手拨法。")

    for combination, handRecorder in itertools.product(possibleCombinations, rightHandRecordPool.preHandPoseRecordPool):
        lastHand = handRecorder.currentHandPose()
        usedFingers = combination['usedFingers']
        rightFingerPositions = combination['rightFingerPositions']
        if not lastHand.validateRightHandByFingerPositions(usedFingers, rightFingerPositions, True):
            continue
        rightHand = RightHand(
            usedFingers, rightFingerPositions, lastHand.usedFingers, usedFingers == [])

        entropy = lastHand.calculateDiff(rightHand)
        new_entropy = handRecorder.currentEntropy + entropy
        insert_index = rightHandRecordPool.check_insert_index(
            new_entropy)
        if insert_index != -1:
            newRecorder = RightHandRecorder()
            newRecorder.handPoseList = handRecorder.handPoseList + \
                [rightHand]
            newRecorder.currentEntropy = handRecorder.currentEntropy + entropy
            newRecorder.entropys = handRecorder.entropys + [new_entropy]
            newRecorder.real_ticks = handRecorder.real_ticks + [real_tick]

            rightHandRecordPool.insert_new_hand_pose_recorder(
                newRecorder, insert_index)

    # 如果无法生成合法的右手拨法，沿用上一次手型，避免记录池为空
    if len(rightHandRecordPool.curHandPoseRecordPool) == 0 and rightHandRecordPool.preHandPoseRecordPool:
        print(f"当前要拨动的弦是{touchedStrings}，没有找到合法右手拨法，沿用上一次手型。")
        default_hand = rightHandRecordPool.preHandPoseRecordPool[-1].currentHandPose()
        for hand_recorder in rightHandRecordPool.preHandPoseRecordPool:
            newRecorder = RightHandRecorder()
            newRecorder.handPoseList = hand_recorder.handPoseList + [default_hand]
            newRecorder.currentEntropy = hand_recorder.currentEntropy
            newRecorder.entropys = hand_recorder.entropys + [hand_recorder.currentEntropy]
            newRecorder.real_ticks = hand_recorder.real_ticks + [real_tick]
            rightHandRecordPool.insert_new_hand_pose_recorder(newRecorder, 0)

    previous_recorder_num = current_recorder_num
    current_recorder_num = len(
        rightHandRecordPool.curHandPoseRecordPool)

    if current_recorder_num < previous_recorder_num:
        print(
            f"当前record数量是{current_recorder_num}，上一次record数量是{previous_recorder_num}")


def update_right_hand_recorder_pool(left_hand_recorder_file, rightHandRecordPool, current_recorder_num, previous_recorder_num, max_string_index):
    with open(left_hand_recorder_file, "r", encoding="utf-8") as f:
        data = json.load(f)
        total_steps = len(data)
        current_recorder_num = 0
        previous_recorder_num = current_recorder_num

        with tqdm(total=total_steps, desc="Processing", ncols=100, unit="step") as progress:
            for i in range(total_steps):
                item = data[i]
                generateRightHandRecorder(
                    item, rightHandRecordPool, current_recorder_num, previous_recorder_num, max_string_index)
                progress.update(1)


def leftHand2ElectronicRightHand(left_hand_recorder_file, right_hand_recorder_file):
    result = []
    with open(left_hand_recorder_file, "r", encoding="utf-8") as f:
        data = json.load(f)
        total_steps = len(data)

        with tqdm(total=total_steps, desc="Processing", ncols=100, unit="step") as progress:
            for i in range(total_steps):
                item = data[i]
                pitchwheel = item.get("pitchwheel", 0)
                if pitchwheel != 0:
                    continue
                leftHand = item["leftHand"]
                frame = item["frame"]
                strings = []
                for finger in leftHand:
                    if finger["fingerIndex"] == -1 or 0 < finger["fingerInfo"]["press"] < 5:
                        strings.extend(get_string_indices(finger["fingerInfo"]))

                strings = sorted(set(strings))
                # 没有可拨弦的弦（例如全是保持/未按弦状态）时跳过，避免写出空记录
                if strings:
                    result.append({
                        'frame': frame,
                        'strings': strings,
                    })

                progress.update(1)

    with open(right_hand_recorder_file, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=4)


def run_generation_pipeline(
    avatar: str,
    midiFilePath: str | Path,
    track_number: List[int],
    channel_number: int,
    FPS: int | float,
    guitar_string_notes: List[str],
    note_offset: int,
    capo_number: int,
    seed: int | None = None,
    disable_barre: bool = False,
    use_harm_note: bool = False,
    max_fret: int = DEFAULT_MAX_FRET,
) -> dict:
    """CLI 与 Gradio 共用的完整生成管线，返回所有产物路径。"""
    ensure_output_dirs()
    FPS = parse_fps(FPS)
    max_fret = parse_max_fret(max_fret)
    if isinstance(note_offset, bool):
        # 兼容旧版布尔参数：False=0，True=-12
        note_offset = -12 if note_offset else 0
    note_offset = int(note_offset)
    if seed is not None:
        seed = int(seed)
        # 旧版右手定位方法使用全局 np.random，这里一并固定种子
        np.random.seed(seed)
    # Fail fast on an unknown avatar and warm the normalized-data cache.
    load_avatar_data(avatar)

    midiFilePath = str(midiFilePath)
    filename = Path(midiFilePath).stem
    track_number_string = "_".join([str(i) for i in track_number])
    notes_map_file = OUTPUT_MIDI_INFO_DIR / f"{filename}_{track_number_string}_notes_map.json"
    messages_file = OUTPUT_MIDI_INFO_DIR / f"{filename}_{track_number_string}_messages.json"
    left_hand_recorder_file = OUTPUT_HAND_RECORDER_DIR / f"{filename}_{track_number_string}_lefthand_recorder.json"
    left_hand_animation_file = OUTPUT_HAND_ANIMATION_DIR / f"{avatar}_{filename}_{track_number_string}_lefthand_animation.json"
    right_hand_recorder_file = OUTPUT_HAND_RECORDER_DIR / f"{filename}_{track_number_string}_righthand_recorder.json"
    right_hand_animation_file = OUTPUT_HAND_ANIMATION_DIR / f"{avatar}_{filename}_{track_number_string}_righthand_animation.json"
    guitar_string_recorder_file = OUTPUT_STRING_RECORDER_DIR / f"{filename}_{track_number_string}_guitar_string_recorder.json"
    animation_config_file = OUTPUT_ANIMATION_CONFIG_DIR / f"{avatar}_{filename}_{track_number_string}_animation_config.json"

    print("文件路径已初始化:")
    print(f"  音符映射文件: {notes_map_file}")
    print(f"  消息文件: {messages_file}")
    print(f"  左手记录文件: {left_hand_recorder_file}")
    print(f"  左手动画文件: {left_hand_animation_file}")
    print(f"  右手记录文件: {right_hand_recorder_file}")
    print(f"  右手动画文件: {right_hand_animation_file}")
    print(f"  吉他弦动画文件: {guitar_string_recorder_file}")

    tempo_changes, ticks_per_beat = get_tempo_changes(midiFilePath)
    notes_map, pitch_wheel_map, messages = midiToGuitarNotes(
        midiFilePath, useTracks=track_number, useChannel=channel_number, note_offset=note_offset, capo_number=capo_number)

    if not notes_map:
        track_lines = "\n".join(
            f"  轨道 {index}: {name or '(无名称)'} —— {count} 个音符"
            for index, name, count in list_track_note_counts(midiFilePath)
        )
        raise ValueError(
            f"所选轨道 {track_number}（通道 {channel_number}）中没有解析到任何音符。\n\n"
            f"所有轨道的名称和音符数如下：\n{track_lines}\n\n"
            "请使用 -t/--tracks 指定包含音符的轨道，例如 -t 1。"
        )

    with open(notes_map_file, "w", encoding="utf-8") as f:
        json.dump(notes_map, f, indent=4)
    with open(messages_file, "w", encoding="utf-8") as f:
        json.dump(messages, f, indent=4)

    if Path(midiFilePath).resolve().parent == MIDI_DIR.resolve():
        print(export_midi_info(filename))

    print("全曲的速度变化是:")
    for track, tempo, tick in tempo_changes:
        print(f"在{track}轨，tick为{tick}时，速度变为{tempo}")
    print(f"\n全曲的每拍tick数是:{ticks_per_beat}\n")

    total_tick = notes_map[-1]['real_tick']
    total_frame = calculate_frame(
        tempo_changes, ticks_per_beat, FPS, total_tick)
    total_time = total_frame / FPS
    print(
        f"如果以{FPS}的fps做成动画，一共是{total_tick} ticks, 合计{total_frame}帧, 约{total_time}秒")

    guitar_string_list = createGuitarStrings(guitar_string_notes)
    max_string_index = len(guitar_string_list) - 1
    for i, string in enumerate(guitar_string_list):
        print(f"弦{i}的音符范围是: {string.getBaseNote()} ~ {string.getBaseNote() + 12}")

    guitar = Guitar(guitar_string_list, use_harm_note, max_fret=max_fret)
    leftFingers = [
        LeftFinger(1, guitar_string_list[1], 5),
        LeftFinger(2, guitar_string_list[1], 6),
        LeftFinger(3, guitar_string_list[1], 7),
        LeftFinger(4, guitar_string_list[1], 8)
    ]
    initLeftHand = LeftHand(leftFingers)
    handPoseRecord = HandPoseRecorder()
    handPoseRecord.addHandPose(initLeftHand, 0, 0)
    handPoseRecordPool = HandPoseRecordPool(100)
    handPoseRecordPool.insert_new_hand_pose_recorder(handPoseRecord, 0)

    print("吉他和左手初始化完成")
    print(f"最大弦索引: {max_string_index}")
    print(f"初始手指位置: {[f'手指{f._fingerIndex}在{f.stringIndex}弦{f.fret}品' for f in leftFingers]}")

    current_recorder_num = 0
    previous_recorder_num = 0
    total_steps = len(notes_map)

    print("开始生成左手按弦数据")
    update_recorder_pool(total_steps, guitar, handPoseRecordPool, notes_map,
                         current_recorder_num, previous_recorder_num, seed=seed)

    bestHandPoseRecord = handPoseRecordPool.curHandPoseRecordPool[0]
    bestEntropy = bestHandPoseRecord.currentEntropy
    print(f"最小消耗熵为：{bestEntropy}")
    bestHandPoseRecord.save(left_hand_recorder_file,
                            tempo_changes, ticks_per_beat, FPS)
    print(f"总音符数应该为{total_steps}")
    print(f"实际输出音符数为{len(bestHandPoseRecord.handPoseList)}")

    if len(pitch_wheel_map) > 0:
        print("检测到推弦动作，正在处理...")
        for item in pitch_wheel_map:
            frame = calculate_frame(
                tempo_changes, ticks_per_beat, FPS, item['real_tick'])
            item['frame'] = frame
        addPitchwheel(left_hand_recorder_file, pitch_wheel_map)
        print(f"已处理{len(pitch_wheel_map)}个推弦动作")
    else:
        print("未检测到推弦动作")

    print("正在生成左手动画数据...")
    leftHand2Animation(avatar, left_hand_recorder_file,
                       left_hand_animation_file, FPS, max_string_index,
                       disable_barre=disable_barre, seed=seed)
    print("左手动画数据生成完成")

    print("开始生成右手演奏数据")
    if avatar.endswith("_E"):
        print("检测到电吉他角色，使用电吉他右手处理...")
        leftHand2ElectronicRightHand(
            left_hand_recorder_file, right_hand_recorder_file)
        ElectronicRightHand2Animation(
            avatar, right_hand_recorder_file, right_hand_animation_file, FPS, max_string_index)
        print("电吉他右手动画数据生成完成")
    else:
        is_playing_bass = max_string_index < 5
        print("使用古典吉他/finger bass右手处理...")
        initRightHand = RightHand(
            usedFingers=[], rightFingerPositions=[max_string_index, 2, 1, 0],
            preUsedFingers=[], is_playing_bass=is_playing_bass)

        initRightHandRecorder = RightHandRecorder()
        initRightHandRecorder.addHandPose(initRightHand, 0, 0)

        rightHandRecordPool = HandPoseRecordPool(100)
        rightHandRecordPool.insert_new_hand_pose_recorder(
            initRightHandRecorder, 0)

        update_right_hand_recorder_pool(
            left_hand_recorder_file, rightHandRecordPool, current_recorder_num, previous_recorder_num, max_string_index)

        if not rightHandRecordPool.curHandPoseRecordPool:
            raise RuntimeError("右手记录池为空，无法生成右手动画")
        bestHandPoseRecord = rightHandRecordPool.curHandPoseRecordPool[0]
        bestEntropy = bestHandPoseRecord.currentEntropy
        print(f"最小消耗熵为：{bestEntropy}")
        bestHandPoseRecord.save(right_hand_recorder_file,
                                tempo_changes, ticks_per_beat, FPS)

        print("正在生成古典吉他右手动画数据...")
        rightHand2Animation(avatar, right_hand_recorder_file,
                            right_hand_animation_file, FPS, max_string_index)
        print("古典吉他右手动画数据生成完成")

    print("开始生成吉他弦动画数据...")
    animated_guitar_string(left_hand_recorder_file,
                           guitar_string_recorder_file, FPS)
    print("吉他弦动画数据生成完成")

    animation_config = {
        "guitar_string_recorder_file": str(guitar_string_recorder_file),
        "left_hand_animation_file": str(left_hand_animation_file),
        "right_hand_animation_file": str(right_hand_animation_file),
    }
    with open(animation_config_file, "w", encoding="utf-8") as f:
        json.dump(animation_config, f, indent=4)

    # musicdoll 右手格式的角色：额外转换一份 MusicDoll 插件可直接播放的动画数据
    musicdoll_outputs = {}
    if get_right_hand_format(load_avatar_data(avatar)) == "musicdoll":
        print("检测到 musicdoll 右手格式，正在转换 MusicDoll 动画数据...")
        musicdoll_outputs = convert_animation_to_musicdoll(
            str(left_hand_animation_file),
            str(right_hand_animation_file),
            str(guitar_string_recorder_file),
            str(animation_config_file),
        )
        # 现在由插件直接读旧配置并自动转换，不再生成 *_animation_config_musicdoll.json
        # print(f"MusicDoll 动画配置已生成: {musicdoll_outputs['musicdoll_animation_config_file']}")
        print(f"MusicDoll 动画数据已生成: {musicdoll_outputs['musicdoll_left_hand_animation_file']} 等")

    return {
        "notes_map_file": notes_map_file,
        "messages_file": messages_file,
        "left_hand_recorder_file": left_hand_recorder_file,
        "left_hand_animation_file": left_hand_animation_file,
        "right_hand_recorder_file": right_hand_recorder_file,
        "right_hand_animation_file": right_hand_animation_file,
        "guitar_string_recorder_file": guitar_string_recorder_file,
        "animation_config_file": animation_config_file,
        **musicdoll_outputs,
    }


def main(avatar: str, midiFilePath: str, track_number: List[int], channel_number: int, FPS: int | float, guitar_string_notes: List[str], note_offset: int, capo_number: int, seed: int | None = None, disable_barre: bool = False, use_harm_note: bool = False, max_fret: int = DEFAULT_MAX_FRET) -> str:
    """Gradio 入口使用的兼容封装，内部调用公共生成管线。"""
    result = run_generation_pipeline(
        avatar, midiFilePath, track_number, channel_number, FPS,
        guitar_string_notes, note_offset, capo_number,
        seed, disable_barre, use_harm_note, max_fret,
    )
    finall_info = (
        f"全部执行完毕:\n"
        f"recorder文件被保存到了:{result['left_hand_recorder_file']} 和 {result['right_hand_recorder_file']}\n"
        f"动画文件被保存到了:{result['left_hand_animation_file']} 和 {result['right_hand_animation_file']}\n"
        f"吉他弦动画文件被保存到了:{result['guitar_string_recorder_file']}\n"
        f"Blender 插件动画配置文件:{result['animation_config_file']}"
    )
    print(finall_info)
    return finall_info


if __name__ == "__main__":
    avatar = 'asuka'
    # Sunburst.mid 的音符位于第 1 轨（第 0 轨只有 tempo 等元数据）
    track_number = [1]
    channel_number = -1
    # 设定midi文件路径
    midiFilePath = str(midi_path("Sunburst"))
    # 设定blender里的FPS
    FPS = 30
    # 设定各弦音高
    guitar_string_notes = ["d", "b", "G", "D", "A", "D1"]
    note_offset = 0
    capo_number = 0

    main(avatar, midiFilePath, track_number, channel_number, FPS,
         guitar_string_notes, note_offset, capo_number)
