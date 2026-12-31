import unittest

from src.guitar.GuitarString import getKeynoteByValue
from src.guitar.MusicNote import MusicNote, getCurrentKeynotes


class TestGetKeynoteByValue(unittest.TestCase):
    def test_lowercase_sharp_without_digit_is_high_octave(self):
        self.assertEqual(getKeynoteByValue("c#"), 61)
        self.assertEqual(getKeynoteByValue("f#"), 66)
        self.assertEqual(getKeynoteByValue("C#"), 49)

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
        self.assertEqual(len(keynotes), 12)
        self.assertIn(73, keynotes.values())
        self.assertEqual(keynotes["c1#"], 73)

    def test_music_note_key(self):
        self.assertEqual(MusicNote(48).key, "C")
        self.assertEqual(MusicNote(61).key, "c#")
        self.assertEqual(MusicNote(64).key, "e")
        self.assertEqual(MusicNote(67).key, "g")
        self.assertEqual(MusicNote(36).key, "C1")


if __name__ == "__main__":
    unittest.main()
