import unittest

from src.midi.midiToNote import (
    calculate_frame,
    processedNotes,
    simplifyNotes,
)
from src.hand.RightHand import (
    finger_string_map_generator,
    rest_finger_string_map_generator,
)

ALL_FINGERS = ["p", "i", "m", "a"]
ALL_STRINGS = [0, 1, 2, 3, 4, 5]


class TestSimplifyNotes(unittest.TestCase):
    def test_same_seed_is_reproducible(self):
        chord = [40, 41, 42, 43, 44, 45, 60]
        first = simplifyNotes(chord, seed=1)
        second = simplifyNotes(chord, seed=1)
        self.assertEqual(first, second)

    def test_different_seeds_can_differ(self):
        chord = [40, 41, 42, 43, 44, 45, 60]
        outcomes = {tuple(simplifyNotes(chord, seed=s)) for s in range(8)}
        # The seed genuinely drives the random middle-note removal.
        self.assertGreater(len(outcomes), 1)

    def test_keeps_lowest_and_highest(self):
        chord = [40, 41, 42, 43, 44, 45, 60]
        result = simplifyNotes(chord, seed=1)
        self.assertEqual(result[0], 40)
        self.assertEqual(result[-1], 60)

    def test_reduces_to_six_notes(self):
        chord = [40, 41, 42, 43, 44, 45, 46, 60]
        result = simplifyNotes(chord, seed=1)
        self.assertEqual(len(result), 6)

    def test_octave_note_removed_first(self):
        # 52 is one octave above the lowest note 40 and is removed deterministically.
        chord = [40, 43, 45, 47, 52, 55, 64]
        self.assertEqual(simplifyNotes(chord, seed=1),
                         [40, 43, 45, 47, 55, 64])

    def test_six_or_fewer_returned_unchanged(self):
        chord = [40, 41, 42, 43]
        self.assertIs(simplifyNotes(chord, seed=1), chord)

    def test_none_seed_still_returns_six_notes(self):
        chord = [40, 41, 42, 43, 44, 45, 60]
        result = simplifyNotes(chord, seed=None)
        self.assertEqual(len(result), 6)


class TestProcessedNotes(unittest.TestCase):
    def test_seed_is_forwarded_reproducibly(self):
        chord = [40, 41, 42, 43, 44, 45, 60]
        first = processedNotes(chord, 36, 88, seed=42)
        second = processedNotes(chord, 36, 88, seed=42)
        self.assertEqual(first, second)


class TestCalculateFrameInteger(unittest.TestCase):
    def test_returns_plain_int(self):
        tempo_changes = [(0, 500000, 0)]
        frames = calculate_frame(tempo_changes, 480, 30, 480)
        self.assertIsInstance(frames, int)
        self.assertEqual(frames, 15)

    def test_fractional_result_is_rounded_to_int(self):
        # A tick span that does not divide evenly still yields an integer frame.
        tempo_changes = [(0, 500000, 0)]
        frames = calculate_frame(tempo_changes, 480, 30, 100)
        self.assertIsInstance(frames, int)


class TestMutableDefaultsAreIndependent(unittest.TestCase):
    def test_rest_generator_repeated_calls_match(self):
        first = list(rest_finger_string_map_generator(["a"], [0, 1]))
        second = list(rest_finger_string_map_generator(["a"], [0, 1]))
        self.assertEqual(first, second)
        self.assertEqual(
            first,
            [[{"finger": "a", "string": 0}],
             [{"finger": "a", "string": 1}]],
        )

    def test_finger_generator_repeated_calls_match(self):
        first = list(finger_string_map_generator(
            ALL_FINGERS, [0], ALL_FINGERS[:], ALL_STRINGS))
        second = list(finger_string_map_generator(
            ALL_FINGERS, [0], ALL_FINGERS[:], ALL_STRINGS))
        self.assertEqual(first, second)
        self.assertTrue(all(len(item) == len(ALL_FINGERS) for item in first))


if __name__ == "__main__":
    unittest.main()
