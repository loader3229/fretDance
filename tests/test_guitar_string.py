import unittest

from src.guitar.GuitarString import (
    createGuitarStrings,
    getKeynoteByValue,
)
from src.guitar.MusicNote import MusicNote


class TestGetKeynoteByValue(unittest.TestCase):
    def test_base_octave_uppercase(self):
        self.assertEqual(getKeynoteByValue("C"), 48)
        self.assertEqual(getKeynoteByValue("E"), 52)
        self.assertEqual(getKeynoteByValue("A"), 45)

    def test_lowercase_single_letter_is_one_octave_up(self):
        self.assertEqual(getKeynoteByValue("e"), 64)
        self.assertEqual(getKeynoteByValue("b"), 59)

    def test_uppercase_with_number_is_lower_octave(self):
        self.assertEqual(getKeynoteByValue("E1"), 40)
        self.assertEqual(getKeynoteByValue("C1"), 36)

    def test_lowercase_with_number_is_higher_octave(self):
        self.assertEqual(getKeynoteByValue("c1"), 60)
        self.assertEqual(getKeynoteByValue("e1"), 64)

    def test_sharps_without_number(self):
        self.assertEqual(getKeynoteByValue("C#"), 49)
        self.assertEqual(getKeynoteByValue("G#"), 56)

    def test_sharps_with_number(self):
        self.assertEqual(getKeynoteByValue("c#1"), 61)
        self.assertEqual(getKeynoteByValue("C#1"), 37)

    def test_invalid_value_returns_false(self):
        self.assertFalse(getKeynoteByValue("X"))


class TestCreateGuitarStrings(unittest.TestCase):
    def setUp(self):
        self.strings = createGuitarStrings(["e", "b", "G", "D", "A", "E1"])

    def test_creates_six_strings(self):
        self.assertEqual(len(self.strings), 6)

    def test_string_indices(self):
        self.assertEqual([s.getStringIndex for s in self.strings], [0, 1, 2, 3, 4, 5])

    def test_base_notes(self):
        # High e string is index 0; low E string is index 5.
        self.assertEqual(self.strings[0].getBaseNote(), 64)
        self.assertEqual(self.strings[5].getBaseNote(), 40)

    def test_base_note_objects(self):
        for string in self.strings:
            self.assertIsInstance(string._baseNote, MusicNote)


class TestGuitarString(unittest.TestCase):
    def setUp(self):
        self.strings = createGuitarStrings(["e", "b", "G", "D", "A", "E1"])
        self.high_string = self.strings[0]  # base 64

    def test_fret_zero_for_base_note(self):
        self.assertEqual(self.high_string.getFretByNote(64), 0)

    def test_fret_for_higher_note(self):
        self.assertEqual(self.high_string.getFretByNote(65), 1)
        self.assertEqual(self.high_string.getFretByNote(69), 5)

    def test_negative_fret_returns_false(self):
        self.assertFalse(self.high_string.getFretByNote(63))

    def test_fret_beyond_fingerboard_returns_false(self):
        # Fret 24 is above the 23-fret limit.
        self.assertFalse(self.high_string.getFretByNote(88))


if __name__ == "__main__":
    unittest.main()
