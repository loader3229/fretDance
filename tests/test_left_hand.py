import unittest

from src.guitar.Guitar import Guitar
from src.guitar.GuitarString import createGuitarStrings
from src.hand.LeftFinger import LeftFinger, FINGERS, PRESSSTATE
from src.hand.LeftHand import LeftHand


def make_finger(index, string, fret, press="Pressed"):
    strings = createGuitarStrings(["e", "b", "G", "D", "A", "E1"])
    return LeftFinger(index, strings[string], fret, press)


class TestLeftFinger(unittest.TestCase):
    def setUp(self):
        self.finger = make_finger(1, 0, 3, "Pressed")

    def test_index_and_name(self):
        self.assertEqual(self.finger.getFingerIndex, 1)
        self.assertEqual(self.finger.getFingerName, "Index")

    def test_string_and_fret(self):
        self.assertEqual(self.finger.stringIndex, 0)
        self.assertEqual(self.finger.fret, 3)

    def test_press_state_encoded(self):
        self.assertEqual(self.finger.press, PRESSSTATE["Pressed"])

    def test_finger_name_mapping(self):
        self.assertEqual(FINGERS["Index"], 1)
        self.assertEqual(FINGERS["Pinky"], 4)


class TestLeftHand(unittest.TestCase):
    def setUp(self):
        self.strings = createGuitarStrings(["e", "b", "G", "D", "A", "E1"])
        self.fingers = [
            LeftFinger(1, self.strings[0], 5, "Pressed"),
            LeftFinger(2, self.strings[1], 6, "Pressed"),
            LeftFinger(3, self.strings[2], 7, "Pressed"),
            LeftFinger(4, self.strings[3], 8, "Pressed"),
        ]
        self.hand = LeftHand(self.fingers)

    def test_hand_keeps_fingers(self):
        self.assertEqual(len(self.hand.fingers), 4)

    def test_hand_position_from_index_finger(self):
        self.assertEqual(self.hand.handPosition, 5)

    def test_all_open_clears_press_state(self):
        self.hand.allOpen()
        for finger in self.hand.fingers:
            self.assertEqual(finger.press, PRESSSTATE["Open"])

    def test_default_max_finger_distance(self):
        self.assertEqual(self.hand.getMaxFingerDistance, 5.73)

    def test_rearrange_runs_without_error(self):
        # reArrangeFingers is invoked during construction; call it again.
        self.hand.reArrangeFingers()
        self.assertEqual(len(self.hand.fingers), 4)

    def test_guitar_dimensions(self):
        guitar = Guitar(self.strings)
        self.assertEqual(guitar.getStringDistance, 0.85)


if __name__ == "__main__":
    unittest.main()
