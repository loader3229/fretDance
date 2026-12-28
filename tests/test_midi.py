import unittest

from src.midi.midiToNote import (
    calculate_frame,
    compressNotes,
    midiToGuitarNotes,
)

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


if __name__ == "__main__":
    unittest.main()
