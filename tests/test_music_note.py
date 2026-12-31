import unittest

from src.guitar.GuitarString import getKeynoteByValue
from src.guitar.MusicNote import MusicNote, getCurrentKeynotes


class TestGetKeynoteByValue(unittest.TestCase):
    def test_lowercase_sharp_without_digit_is_high_octave(self):
        self.assertEqual(getKeynoteByValue("c#"), 61)
        self.assertEqual(getKeynoteByValue("f#"), 66)
        self.assertEqual(getKeynoteByValue("C#"), 49)

    def test_lowercase_with_digit_adds_octaves_above_lowercase_base(self):
        self.assertEqual(getKeynoteByValue("c"), 60)
        self.assertEqual(getKeynoteByValue("c1"), 72)
        self.assertEqual(getKeynoteByValue("c#1"), 73)
        self.assertEqual(getKeynoteByValue("C1"), 36)
        self.assertEqual(getKeynoteByValue("C#1"), 37)

    def test_invalid_note_returns_false(self):
        self.assertFalse(getKeynoteByValue("not_a_note"))


class TestGetCurrentKeynotes(unittest.TestCase):
    def test_octave_one_uses_lowercase_with_correct_values(self):
        keynotes = getCurrentKeynotes(1)
        self.assertEqual(len(keynotes), 12)
        self.assertEqual(keynotes["c"], 60)
        self.assertEqual(keynotes["c#"], 61)
        self.assertEqual(keynotes["e"], 64)
        self.assertEqual(keynotes["g"], 67)

    def test_octave_loop_does_not_mutate_octave(self):
        keynotes = getCurrentKeynotes(2)
        self.assertEqual(keynotes["c1"], 72)
        self.assertEqual(keynotes["c#1"], 73)
        self.assertEqual(len(keynotes), 12)

    def test_music_note_key_round_trips_with_parser(self):
        for num in (36, 37, 48, 49, 60, 61, 64, 67, 72, 73):
            key = MusicNote(num).key
            self.assertEqual(getKeynoteByValue(key), num, f"{num} -> {key}")
        self.assertEqual(MusicNote(36).key, "C1")
        self.assertEqual(MusicNote(37).key, "C#1")
        self.assertEqual(MusicNote(61).key, "c#")
        self.assertEqual(MusicNote(72).key, "c1")
        self.assertEqual(MusicNote(73).key, "c#1")


if __name__ == "__main__":
    unittest.main()
