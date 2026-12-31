import unittest

from src.hand.RightHand import (
    RightHand,
    generatePossibleRightHands,
)

ALL_FINGERS = ["p", "i", "m", "a"]
ALL_STRINGS = [0, 1, 2, 3, 4, 5]


class TestGeneratePossibleRightHands(unittest.TestCase):
    def test_more_than_four_strings_uses_fixed_shape(self):
        combinations = generatePossibleRightHands(
            [0, 1, 2, 3, 4], ALL_FINGERS, ALL_STRINGS)
        self.assertEqual(len(combinations), 1)
        self.assertEqual(combinations[0]["usedFingers"], [])
        self.assertEqual(combinations[0]["rightFingerPositions"], [5, 4, 3, 2])

    def test_single_string_returns_candidates(self):
        combinations = generatePossibleRightHands(
            [0], ALL_FINGERS, ALL_STRINGS)
        self.assertGreater(len(combinations), 0)
        for combo in combinations:
            self.assertIn("usedFingers", combo)
            self.assertIn("rightFingerPositions", combo)
            # Four fingers always map to four string positions.
            self.assertEqual(len(combo["rightFingerPositions"]), 4)

    def test_two_strings_returns_candidates(self):
        combinations = generatePossibleRightHands(
            [0, 1], ALL_FINGERS, ALL_STRINGS)
        self.assertGreater(len(combinations), 0)

    def test_low_strings_have_four_positions_and_cover_all_touched(self):
        finger_index = {"p": 0, "i": 1, "m": 2, "a": 3}
        for touched in ([4, 3], [4, 3, 2], [3, 2, 1, 0]):
            combinations = generatePossibleRightHands(
                touched, ALL_FINGERS, ALL_STRINGS)
            self.assertGreater(len(combinations), 0)
            for combo in combinations:
                positions = combo["rightFingerPositions"]
                used = combo["usedFingers"]
                self.assertEqual(len(positions), 4)
                self.assertEqual(len(used), len(set(used)))
                covered = {positions[finger_index[f]] for f in used}
                self.assertEqual(covered, set(touched))


class TestRightHand(unittest.TestCase):
    def test_construction_stores_fields(self):
        hand = RightHand(["i"], [5, 4, 3, 2], ["p"])
        self.assertEqual(hand.usedFingers, ["i"])
        self.assertEqual(hand.rightFingerPositions, [5, 4, 3, 2])
        self.assertEqual(hand.preUsedFingers, ["p"])
        self.assertFalse(hand.isArpeggio)

    def test_diff_of_identical_rest_hands_is_zero(self):
        # A rest shape uses no fingers, so there is no repeated-finger penalty.
        hand1 = RightHand([], [5, 4, 3, 2], [])
        hand2 = RightHand([], [5, 4, 3, 2], [])
        self.assertEqual(hand1.calculateDiff(hand2), 0)

    def test_repeating_a_finger_incurs_penalty(self):
        # Repeating the same active finger between two steps is penalized.
        hand1 = RightHand(["i"], [5, 4, 3, 2], [])
        hand2 = RightHand(["i"], [5, 4, 3, 2], [])
        self.assertEqual(hand1.calculateDiff(hand2), 20)

    def test_diff_is_non_negative(self):
        hand1 = RightHand(["i"], [5, 4, 3, 2], [])
        hand2 = RightHand(["m"], [4, 3, 2, 1], [])
        self.assertGreaterEqual(hand1.calculateDiff(hand2), 0)

    def test_bass_allows_equal_adjacent_positions(self):
        bass = RightHand([], [3, 2, 1, 0], [], is_playing_bass=True)
        self.assertTrue(
            bass.validateRightHandByFingerPositions(["p", "i"], [3, 2, 2, 1], True))
        self.assertFalse(
            bass.validateRightHandByFingerPositions(["p", "i"], [3, 2, 3, 1], True))

    def test_guitar_requires_strictly_decreasing_positions(self):
        guitar = RightHand([], [5, 4, 3, 2], [], is_playing_bass=False)
        self.assertTrue(
            guitar.validateRightHandByFingerPositions(["p", "i"], [5, 4, 3, 2], True))
        self.assertFalse(
            guitar.validateRightHandByFingerPositions(["p", "i"], [5, 4, 4, 2], True))


if __name__ == "__main__":
    unittest.main()
