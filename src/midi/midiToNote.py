from mido import MidiFile
from typing import List, Any
import random

from src.utils.paths import OUTPUT_DIR, midi_path

MIDI_INSTRUMENTS = [
    "Acoustic Grand Piano", "Bright Acoustic Piano", "Electric Grand Piano", "Honky-tonk Piano", "Electric Piano 1", "Electric Piano 2", "Harpsichord", "Clavi",
    "Celesta", "Glockenspiel", "Music Box", "Vibraphone", "Marimba", "Xylophone", "Tubular Bells", "Dulcimer",
    "Drawbar Organ", "Percussive Organ", "Rock Organ", "Church Organ", "Reed Organ", "Accordion", "Harmonica", "Tango Accordion",
    "Acoustic Guitar (nylon)", "Acoustic Guitar (steel)", "Electric Guitar (jazz)", "Electric Guitar (clean)", "Electric Guitar (muted)", "Overdriven Guitar", "Distortion Guitar", "Guitar Harmonics",
    "Acoustic Bass", "Electric Bass (finger)", "Electric Bass (pick)", "Fretless Bass", "Slap Bass 1", "Slap Bass 2", "Synth Bass 1", "Synth Bass 2",
    "Violin", "Viola", "Cello", "Contrabass", "Tremolo Strings", "Pizzicato Strings", "Orchestral Harp", "Timpani",
    "String Ensemble 1", "String Ensemble 2", "Synth Strings 1", "Synth Strings 2", "Choir Aahs", "Voice Oohs", "Synth Voice", "Orchestra Hit",
    "Trumpet", "Trombone", "Tuba", "Muted Trumpet", "French Horn", "Brass Section", "Synth Brass 1", "Synth Brass 2",
    "Soprano Sax", "Alto Sax", "Tenor Sax", "Baritone Sax", "Oboe", "English Horn", "Bassoon", "Clarinet",
    "Piccolo", "Flute", "Recorder", "Pan Flute", "Blown Bottle", "Shakuhachi", "Whistle", "Ocarina",
    "Lead 1 (square)", "Lead 2 (sawtooth)", "Lead 3 (calliope)", "Lead 4 (chiff)", "Lead 5 (charang)", "Lead 6 (voice)", "Lead 7 (fifths)", "Lead 8 (bass + lead)",
    "Pad 1 (new age)", "Pad 2 (warm)", "Pad 3 (polysynth)", "Pad 4 (choir)", "Pad 5 (bowed)", "Pad 6 (metallic)", "Pad 7 (halo)", "Pad 8 (sweep)",
    "FX 1 (rain)", "FX 2 (soundtrack)", "FX 3 (crystal)", "FX 4 (atmosphere)", "FX 5 (brightness)", "FX 6 (goblins)", "FX 7 (echoes)", "FX 8 (sci-fi)",
    "Sitar", "Banjo", "Shamisen", "Koto", "Kalimba", "Bagpipe", "Fiddle", "Shanai",
    "Tinkle Bell", "Agogo", "Steel Drums", "Woodblock", "Taiko Drum", "Melodic Tom", "Synth Drum", "Reverse Cymbal",
    "Guitar Fret Noise", "Breath Noise", "Seashore", "Bird Tweet", "Telephone Ring", "Helicopter", "Applause", "Gunshot"
]


def calculate_frame(tempo_changes, ticks_per_beat, FPS, real_tick) -> int:
    if not tempo_changes:
        raise ValueError("MIDI没有速度信息")
    total_frames = 0
    for i in range(len(tempo_changes)):
        current_track, current_tempo, current_time = tempo_changes[i]

        # 如果当前的时间已经超过了real_tick，那么就停止计算
        if current_time > real_tick:
            break

        # 获取下一个时间点，如果没有下一个时间点，或者下一个时间点超过了real_tick，那么就使用real_tick
        next_time = min(tempo_changes[i + 1][2] if i + 1 <
                        len(tempo_changes) else real_tick, real_tick)

        # 计算当前时间点和下一个时间点之间的秒数
        seconds = (next_time - current_time) * \
            current_tempo / (ticks_per_beat * 1000000)

        # 将秒数转换为帧数
        frames = seconds * FPS

        # 累加帧数
        total_frames += frames

    # Frame numbers are discrete integer indices, never fractional frames.
    return int(round(total_frames))


def get_tempo_changes(midiFilePath: str):
    midFile = MidiFile(midiFilePath)
    tick_per_beat: int = midFile.ticks_per_beat
    tempo_changes = []
    for i, track in enumerate(midFile.tracks):
        absolute_time = 0
        for msg in track:
            absolute_time += msg.time
            if msg.type == 'set_tempo':
                tempo_changes.append((i, msg.tempo, absolute_time))
    if not tempo_changes:
        raise ValueError("MIDI没有速度信息")
    # 多个轨道的 tempo 事件按 tick 排序；首个 tempo 若在 tick>0，按 tick=0 处理
    tempo_changes.sort(key=lambda item: (item[2], item[0]))
    if tempo_changes[0][2] > 0:
        track, tempo, _ = tempo_changes[0]
        tempo_changes[0] = (track, tempo, 0)
    return tempo_changes, tick_per_beat


def export_midi_info(midi_name: str) -> str:
    midiFilePath = midi_path(midi_name)
    result = ''
    midFile = MidiFile(midiFilePath)

    # 用于统计每个channel的note_on事件数量
    note_count_by_channel = {}

    # 存储每个(track, channel)组合最新的乐器
    channel_instruments = {}

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_DIR / 'current_midi_info.txt', 'w', encoding='utf-8') as f:
        for message in midFile.tracks[0]:
            f.write(str(message) + '\n')

    # 统计所有有效的 note_on 消息（velocity=0 表示 note_off）
    for i, track in enumerate(midFile.tracks):
        for msg in track:
            if msg.type == 'note_on' and msg.velocity > 0:
                channel = msg.channel
                if channel not in note_count_by_channel:
                    note_count_by_channel[channel] = 0
                note_count_by_channel[channel] += 1

    # 跟踪每个channel最后使用的乐器
    for i, track in enumerate(midFile.tracks):
        result += f'Track {i}: {track.name}\n'
        for msg in track:
            if msg.type == 'program_change':
                channel_instruments[(i, msg.channel)
                                    ] = MIDI_INSTRUMENTS[msg.program]

    # 生成带note数量的乐器信息
    # 先创建一个按channel聚合的乐器信息
    channel_latest_instrument = {}
    for (track, channel), instrument in channel_instruments.items():
        channel_latest_instrument[channel] = instrument

    # 输出每个channel的信息
    for channel in sorted(note_count_by_channel.keys()):
        note_count = note_count_by_channel[channel]
        if channel in channel_latest_instrument:
            instrument = channel_latest_instrument[channel]
            result += f'Channel {channel}: {instrument} ({note_count} notes)\n'
        else:
            result += f'Channel {channel}: Unknown instrument ({note_count} notes)\n'

    return result


def midiToGuitarNotes(midiFilePath: str, useTracks: List[int], useChannel: int = 0, note_offset: int = 0, capo_number: int = 0) -> Any:
    """    
    :param midiFilePath: path of input midi file. 输入midi文件路径
    :param useTrack: track number to use. 使用的轨道编号
    :param useChannel: channel number to use. 使用的通道编号，如果使用-1表示不限制
    :param note_offset: offset in semitones applied to all MIDI notes. 所有 MIDI 音符的偏移半音数
    :return: notes and beat in the midi file. 返回midi文件中指定轨道的音符和时间信息
    """
    midFile = MidiFile(midiFilePath)
    if not useTracks:
        raise ValueError("at least one track number must be provided")

    midTracks = []
    invalid_tracks = []
    for track in useTracks:
        if 0 <= track < len(midFile.tracks):
            midTracks.append(midFile.tracks[track])
        else:
            invalid_tracks.append(track)

    if invalid_tracks:
        raise ValueError(
            f"invalid track number(s) {invalid_tracks}: '{midiFilePath}' has "
            f"{len(midFile.tracks)} tracks (valid range 0.."
            f"{len(midFile.tracks) - 1})"
        )

    notes_map = []
    pitch_wheel_map = []
    messages = []

    for midTrack in midTracks:
        note = []
        real_tick: float = 0
        current_tick: float = 0  # 当前正在处理的音符时间点
        for message in midTrack:
            ticks = message.time
            real_tick += ticks

            if not hasattr(message, 'channel'):
                continue

            if message.channel == useChannel or useChannel == -1:
                messages.append(
                    {'message': str(message), 'real_tick': real_tick})

                if message.type == 'note_on' and message.velocity > 0:
                    # 如果当前时间与之前记录的时间不同，说明是新的一组音符
                    if current_tick != real_tick and len(note) > 0:
                        # 保存之前收集的音符
                        notes = sorted(note)
                        notes_map.append(
                            {"notes": notes, "real_tick": current_tick})
                        note = []  # 重置音符列表

                    # 更新当前时间点
                    current_tick = real_tick

                    # 添加新音符
                    message_note = message.note + note_offset
                    message_note -= capo_number
                    note.append(message_note)
                else:
                    # 处理非note_on事件，如果当前有音符则保存
                    if len(note) > 0:
                        notes = sorted(note)
                        notes_map.append(
                            {"notes": notes, "real_tick": current_tick})
                        note = []

                if message.type == 'pitchwheel':
                    pitch_wheel_map.append(
                        {"pitchwheel": message.pitch, "real_tick": real_tick})

        # 处理循环结束后可能剩余的音符
        if len(note) > 0:
            notes = sorted(note)
            notes_map.append({"notes": notes, "real_tick": current_tick})

    # notes_map，pitch_wheel_map,messages都按real_tick排序
    notes_map = sorted(notes_map, key=lambda x: x['real_tick'])
    # 多个轨道在同一 tick 的音符需要合并成同一个和弦事件
    merged_notes_map = []
    for item in notes_map:
        if merged_notes_map and merged_notes_map[-1]['real_tick'] == item['real_tick']:
            merged_notes_map[-1]['notes'] = sorted(
                set(merged_notes_map[-1]['notes'] + item['notes']))
        else:
            merged_notes_map.append({
                'notes': sorted(set(item['notes'])),
                'real_tick': item['real_tick'],
            })
    notes_map = merged_notes_map
    pitch_wheel_map = sorted(pitch_wheel_map, key=lambda x: x['real_tick'])
    # 多个轨道在同一 tick 的推弦事件合并，保留最后出现的一条
    merged_pitch_wheel_map = []
    for item in pitch_wheel_map:
        if merged_pitch_wheel_map and merged_pitch_wheel_map[-1]['real_tick'] == item['real_tick']:
            merged_pitch_wheel_map[-1] = item
        else:
            merged_pitch_wheel_map.append(item)
    pitch_wheel_map = merged_pitch_wheel_map
    messages = sorted(messages, key=lambda x: x['real_tick'])

    return notes_map, pitch_wheel_map, messages


def processedNotes(chordNotes: list[int], min: int, max: int, seed: int | None = None) -> list[int]:
    """
    :param chordNotes: multiple notes in a chord. 和弦中的多个音符
    :param seed: optional seed for reproducible random note removal. 随机精简的可选种子
    :return: simplified notes. 精简后的音符
    """
    compressed = compressNotes(chordNotes, min, max)
    simplified = simplifyNotes(compressed, seed)
    return simplified


def compressNotes(chordNotes: List[int], min: int = 36, max: int = 88) -> List[int]:
    """
    :param chordNotes: input notes. 输入音符
    :param min: minimum note on guitar. 吉他上的最低音符
    :param max: maximum note on guitar. 吉他上的最高音符
    :return: compressed notes. 压缩后的音符
    """
    newChord = []
    for note in chordNotes:
        while note < min:
            note += 12
        while note > max:
            note -= 12
        if note not in newChord:
            newChord.append(note)
    result = sorted(newChord)

    return result


def simplifyNotes(chordNotes: List[int], seed: int | None = None) -> List[int]:
    """
    here is the rule of simplifying notes:
    1. if the number of notes is not greater than 6, return the notes directly.
    2. remove the notes that are octaves of the lowest note or the highest note.
    3. if there are still notes to remove, randomly remove middle notes.

    精简音符的规则如下：
    1. 如果音符数量不大于6，直接返回音符。
    2. 移除与最低音或者最高音有八度关系的音符。
    3. 如果还有音符需要移除，随机从中间音符里挑出来需要移除的音符。

    :param seed: optional seed making the random removal reproducible.
    """
    if len(chordNotes) <= 6:
        return chordNotes

    lowestNote = chordNotes[0]
    highestNote = chordNotes[-1]
    # Middle notes are every note strictly between the lowest and highest.
    middleNotes = chordNotes[1:-1]
    numberOfNotesNeedRemove = len(chordNotes) - 6
    # A dedicated RNG instance keeps the global random module untouched.
    rng = random.Random(seed)

    remaining = []
    numberOfNoteRemoved = 0
    for note in middleNotes:
        # Parentheses are required: modulo binds tighter than subtraction.
        isOctave = ((note - lowestNote) % 12 == 0
                    or (highestNote - note) % 12 == 0)
        if numberOfNoteRemoved < numberOfNotesNeedRemove and isOctave:
            numberOfNoteRemoved += 1
        else:
            # Build a new list instead of removing while iterating.
            remaining.append(note)

    # If notes still need removing, pick them randomly from the remaining ones.
    while numberOfNoteRemoved < numberOfNotesNeedRemove and remaining:
        randomIndex = rng.randint(0, len(remaining) - 1)
        remaining.pop(randomIndex)
        numberOfNoteRemoved += 1

    return [lowestNote] + remaining + [highestNote]


if __name__ == '__main__':
    pass
