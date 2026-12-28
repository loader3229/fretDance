import unittest

from src.guitar.Guitar import Guitar
from src.guitar.GuitarString import createGuitarStrings


class TestGuitar(unittest.TestCase):
    def setUp(self):
        self.strings = createGuitarStrings(["e", "b", "G", "D", "A", "E1"])
        self.guitar = Guitar(self.strings)

    def test_default_dimensions(self):
        self.assertEqual(self.guitar.getStringDistance, 0.85)
        self.assertEqual(self.guitar.getFullString, 64.7954)

    def test_strings_are_kept(self):
        self.assertEqual(len(self.guitar.guitarStrings), 6)

    def test_harmonic_notes_count(self):
        # Five harmonic entries are generated for each of the six strings.
        self.assertEqual(len(self.guitar.harm_notes), 6 * 5)

    def test_harmonic_note_structure(self):
        for entry in self.guitar.harm_notes:
            self.assertIn("index", entry)
            self.assertIn("fret", entry)
            self.assertIn("note", entry)
            self.assertIsInstance(entry["index"], int)

    def test_harmonic_note_offsets(self):
        # For a given string, the 12th-fret harmonic is one octave (+12).
        first_string = self.strings[0]
        base = first_string.getBaseNote()
        octave_harm = [
            n for n in self.guitar.harm_notes
            if n["index"] == 0 and n["fret"] == 12
        ]
        self.assertEqual(len(octave_harm), 1)
        self.assertEqual(octave_harm[0]["note"], base + 12)

    def test_disabling_harmonic_notes(self):
        guitar = Guitar(self.strings, use_harm_note=False)
        # The flag is read at note-conversion time (convertNotesToChord), while
        # the harmonic table itself is still computed and stored.
        self.assertFalse(guitar.use_harm_notes)
        self.assertTrue(len(guitar.harm_notes) > 0)


if __name__ == "__main__":
    unittest.main()
