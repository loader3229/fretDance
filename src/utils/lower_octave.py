import argparse
from pathlib import Path

from mido import MidiFile, MidiTrack


def lower_octave(midiFilePath: str, outputFilePath: str):
    """    
    :param midiFilePath: midi文件路径
    :param outputFilePath: 输出文件路径
    useage:将midi文件里所有的音符降八度再另存
    """
    mid = MidiFile(midiFilePath)
    new_mid = MidiFile(type=mid.type, ticks_per_beat=mid.ticks_per_beat)

    for track in mid.tracks:
        new_track = MidiTrack()
        new_mid.tracks.append(new_track)

        for msg in track:
            if msg.type == 'note_on' or msg.type == 'note_off':
                new_msg = msg.copy(note=max(0, msg.note - 12))
                new_track.append(new_msg)
            else:
                new_track.append(msg)

    new_mid.save(outputFilePath)


def main(argv=None):
    parser = argparse.ArgumentParser(description="将 MIDI 文件中的所有音符降八度后另存")
    parser.add_argument("input_file", help="输入 MIDI 文件路径")
    parser.add_argument(
        "-o",
        "--output",
        dest="output_file",
        help="输出 MIDI 文件路径（默认：<输入文件名>_lowered.mid）",
    )
    args = parser.parse_args(argv)

    input_path = Path(args.input_file)
    if args.output_file:
        output_path = Path(args.output_file)
    else:
        output_path = input_path.with_name(f"{input_path.stem}_lowered.mid")

    lower_octave(str(input_path), str(output_path))
    print(f"已生成：{output_path}")


if __name__ == "__main__":
    main()
