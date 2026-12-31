import tempfile
import unittest
from pathlib import Path

from mido import Message, MetaMessage, MidiFile, MidiTrack

from src.midi.midiToNote import (
    calculate_frame,
    compressNotes,
    get_tempo_changes,
    midiToGuitarNotes,
)
from src.utils.lower_octave import lower_octave, main

SUNBURST = "asset/midi/Sunburst.mid"


class TestCompressNotes(unittest.TestCase):
    def test_raises_low_notes_by_octave(self):
        self.assertEqual(compressNotes([30], 36, 88), [42])

    def test_lowers_high_notes_by_octave(self):
        self.assertEqual(compressNotes([90], 36, 88), [78])

    def test_removes_duplicates(self):
        self.assertEqual(compressNotes([48, 48], 36, 88), [48])

    def test_keeps_in_range_notes_sorted(self):
        self.assertEqual(compressNotes([52, 48], 36, 88), [48, 52])

    def test_repeated_octave_shifts_collapse(self):
        self.assertEqual(compressNotes([24, 24], 36, 88), [36])


class TestCalculateFrame(unittest.TestCase):
    def test_one_beat_at_120bpm_30fps(self):
        # tempo 500000 us/beat = 120 bpm; one beat takes 0.5 s = 15 frames.
        tempo_changes = [(0, 500000, 0)]
        frames = calculate_frame(tempo_changes, 480, 30, 480)
        self.assertEqual(frames, 15)
        self.assertIsInstance(frames, int)

    def test_two_beats_at_120bpm_30fps(self):
        tempo_changes = [(0, 500000, 0)]
        frames = calculate_frame(tempo_changes, 480, 30, 960)
        self.assertEqual(frames, 30)
        self.assertIsInstance(frames, int)

    def test_zero_tick_is_zero_frame(self):
        tempo_changes = [(0, 500000, 0)]
        frames = calculate_frame(tempo_changes, 480, 30, 0)
        self.assertEqual(frames, 0)
        self.assertIsInstance(frames, int)

    def test_empty_tempo_changes_raises(self):
        with self.assertRaisesRegex(ValueError, "MIDI没有速度信息"):
            calculate_frame([], 480, 30, 480)


class TestGetTempoChanges(unittest.TestCase):
    def test_no_tempo_event_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            midi_file = Path(tmp) / "no_tempo.mid"
            mid = MidiFile(ticks_per_beat=480)
            track = MidiTrack()
            mid.tracks.append(track)
            track.append(Message("note_on", note=60, velocity=80, time=0))
            track.append(Message("note_off", note=60, velocity=0, time=480))
            mid.save(midi_file)
            with self.assertRaisesRegex(ValueError, "MIDI没有速度信息"):
                get_tempo_changes(str(midi_file))

    def test_first_tempo_after_tick_zero_is_treated_as_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            midi_file = Path(tmp) / "late_tempo.mid"
            mid = MidiFile(ticks_per_beat=480)
            track = MidiTrack()
            mid.tracks.append(track)
            track.append(Message("note_on", note=60, velocity=80, time=0))
            track.append(MetaMessage("set_tempo", tempo=500000, time=480))
            mid.save(midi_file)
            tempo_changes, _ = get_tempo_changes(str(midi_file))
            self.assertEqual(tempo_changes, [(0, 500000, 0)])

    def test_multiple_tempos_sorted_by_tick_across_tracks(self):
        with tempfile.TemporaryDirectory() as tmp:
            midi_file = Path(tmp) / "multi_tempo.mid"
            mid = MidiFile(ticks_per_beat=480)
            track0 = MidiTrack()
            track1 = MidiTrack()
            mid.tracks.append(track0)
            mid.tracks.append(track1)
            track0.append(MetaMessage("set_tempo", tempo=600000, time=960))
            track1.append(MetaMessage("set_tempo", tempo=500000, time=480))
            mid.save(midi_file)
            tempo_changes, _ = get_tempo_changes(str(midi_file))
            self.assertEqual(tempo_changes, [
                (1, 500000, 0),
                (0, 600000, 960),
            ])


class TestMidiToGuitarNotes(unittest.TestCase):
    def test_extracts_notes_from_track_1(self):
        notes_map, pitch_wheel, messages = midiToGuitarNotes(
            SUNBURST, useTracks=[1], useChannel=-1)
        self.assertGreater(len(notes_map), 0)
        first = notes_map[0]
        self.assertIn("notes", first)
        self.assertIn("real_tick", first)
        self.assertEqual(first["notes"], sorted(first["notes"]))

    def test_notes_are_sorted_by_tick(self):
        notes_map, _, _ = midiToGuitarNotes(
            SUNBURST, useTracks=[1], useChannel=-1)
        ticks = [group["real_tick"] for group in notes_map]
        self.assertEqual(ticks, sorted(ticks))

    def test_unknown_channel_returns_empty(self):
        notes_map, _, _ = midiToGuitarNotes(
            SUNBURST, useTracks=[1], useChannel=99)
        self.assertEqual(notes_map, [])

    def test_invalid_track_raises(self):
        with self.assertRaises(ValueError):
            midiToGuitarNotes(SUNBURST, useTracks=[99], useChannel=-1)

    def test_empty_track_list_raises(self):
        with self.assertRaises(ValueError):
            midiToGuitarNotes(SUNBURST, useTracks=[], useChannel=-1)

    def test_messages_collected(self):
        _, _, messages = midiToGuitarNotes(
            SUNBURST, useTracks=[1], useChannel=-1)
        self.assertGreater(len(messages), 0)

    def test_note_offset_shifts_all_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            midi_file = Path(tmp) / "note_offset.mid"
            mid = MidiFile(ticks_per_beat=480)
            track = MidiTrack()
            mid.tracks.append(track)
            track.append(MetaMessage("set_tempo", tempo=500000, time=0))
            track.append(Message("note_on", note=60, velocity=80, time=0))
            track.append(Message("note_off", note=60, velocity=0, time=480))
            mid.save(midi_file)

            lowered, _, _ = midiToGuitarNotes(
                str(midi_file), useTracks=[0], useChannel=-1, note_offset=-12)
            raised, _, _ = midiToGuitarNotes(
                str(midi_file), useTracks=[0], useChannel=-1, note_offset=5)

        self.assertEqual(lowered[0]["notes"], [48])
        self.assertEqual(raised[0]["notes"], [65])

    def test_note_on_velocity_zero_is_not_a_note(self):
        with tempfile.TemporaryDirectory() as tmp:
            midi_file = Path(tmp) / "zero_velocity.mid"
            mid = MidiFile(ticks_per_beat=480)
            track = MidiTrack()
            mid.tracks.append(track)
            track.append(MetaMessage("set_tempo", tempo=500000, time=0))
            track.append(Message("note_on", note=60, velocity=80, time=0))
            # velocity=0 的 note_on 等价于 note_off，不能作为新音符
            track.append(Message("note_on", note=64, velocity=0, time=480))
            track.append(Message("note_on", note=67, velocity=80, time=480))
            track.append(Message("note_on", note=67, velocity=0, time=480))
            mid.save(midi_file)

            notes_map, _, _ = midiToGuitarNotes(
                str(midi_file), useTracks=[0], useChannel=-1)

        self.assertEqual(len(notes_map), 2)
        self.assertEqual(notes_map[0]["notes"], [60])
        self.assertEqual(notes_map[1]["notes"], [67])

    def test_same_tick_notes_across_tracks_are_merged(self):
        with tempfile.TemporaryDirectory() as tmp:
            midi_file = Path(tmp) / "multi_track_same_tick.mid"
            mid = MidiFile(ticks_per_beat=480)
            meta_track = MidiTrack()
            meta_track.append(MetaMessage("set_tempo", tempo=500000, time=0))
            mid.tracks.append(meta_track)

            track1 = MidiTrack()
            track1.append(Message("note_on", note=60, velocity=80, time=0))
            track1.append(Message("note_on", note=64, velocity=80, time=0))
            track1.append(Message("note_off", note=60, velocity=0, time=480))
            track1.append(Message("note_off", note=64, velocity=0, time=0))
            mid.tracks.append(track1)

            track2 = MidiTrack()
            track2.append(Message("note_on", note=67, velocity=80, time=0))
            # 与 track1 同 tick 的重复音符应去重
            track2.append(Message("note_on", note=64, velocity=80, time=0))
            track2.append(Message("note_off", note=67, velocity=0, time=480))
            mid.tracks.append(track2)
            mid.save(midi_file)

            notes_map, _, _ = midiToGuitarNotes(
                str(midi_file), useTracks=[1, 2], useChannel=-1)

        self.assertEqual(len(notes_map), 1)
        self.assertEqual(notes_map[0]["real_tick"], 0)
        self.assertEqual(notes_map[0]["notes"], [60, 64, 67])

    def test_same_tick_pitchwheel_across_tracks_is_merged(self):
        with tempfile.TemporaryDirectory() as tmp:
            midi_file = Path(tmp) / "multi_track_pitchwheel.mid"
            mid = MidiFile(ticks_per_beat=480)
            meta_track = MidiTrack()
            meta_track.append(MetaMessage("set_tempo", tempo=500000, time=0))
            mid.tracks.append(meta_track)

            track1 = MidiTrack()
            track1.append(Message("pitchwheel", pitch=1000, channel=0, time=0))
            track1.append(Message("pitchwheel", pitch=2000, channel=0, time=480))
            mid.tracks.append(track1)

            track2 = MidiTrack()
            track2.append(Message("pitchwheel", pitch=3000, channel=0, time=0))
            mid.tracks.append(track2)
            mid.save(midi_file)

            _, pitch_wheel_map, _ = midiToGuitarNotes(
                str(midi_file), useTracks=[1, 2], useChannel=-1)

        self.assertEqual(len(pitch_wheel_map), 2)
        self.assertEqual(pitch_wheel_map[0], {"pitchwheel": 3000, "real_tick": 0})
        self.assertEqual(pitch_wheel_map[1], {"pitchwheel": 2000, "real_tick": 480})


class TestLowerOctave(unittest.TestCase):
    def test_preserves_ticks_per_beat_and_lowers_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_file = Path(tmp) / "input.mid"
            output_file = Path(tmp) / "output.mid"
            mid = MidiFile(ticks_per_beat=960)
            track = MidiTrack()
            mid.tracks.append(track)
            track.append(MetaMessage("set_tempo", tempo=500000, time=0))
            track.append(Message("note_on", note=60, velocity=80, time=0))
            track.append(Message("note_off", note=60, velocity=0, time=480))
            mid.save(input_file)

            lower_octave(str(input_file), str(output_file))

            lowered = MidiFile(output_file)
            self.assertEqual(lowered.ticks_per_beat, 960)
            self.assertEqual(lowered.type, mid.type)
            notes = [
                msg.note for msg in lowered.tracks[0] if msg.type == "note_on"
            ]
            self.assertEqual(notes, [48])

    def test_cli_uses_default_output_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            input_file = Path(tmp) / "song.mid"
            mid = MidiFile(ticks_per_beat=480)
            track = MidiTrack()
            mid.tracks.append(track)
            track.append(Message("note_on", note=60, velocity=80, time=0))
            mid.save(input_file)

            main([str(input_file)])

            self.assertTrue((Path(tmp) / "song_lowered.mid").exists())


if __name__ == "__main__":
    unittest.main()
