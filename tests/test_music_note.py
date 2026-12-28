import unittest

from src.guitar.MusicNote import MusicNote, KEYNOTES


class TestMusicNote(unittest.TestCase):
    def test_base_octave_keynotes(self):
        # C is defined as 48 in the project's numbering.
        self.assertEqual(MusicNote(48).key, "C")
        self.assertEqual(MusicNote(45).key, "A")
        self.assertEqual(MusicNote(52).key, "E")
        self.assertEqual(MusicNote(49).key, "C#")

    def test_higher_octave_keynotes(self):
        # One octave above the base octave uses lower-case key names.
        self.assertEqual(MusicNote(60).key, "c")
        self.assertEqual(MusicNote(64).key, "e")

    def test_lower_octave_keynotes(self):
        # One octave below the base octave uses a "1" suffix.
        self.assertEqual(MusicNote(33).key, "A1")
        self.assertEqual(MusicNote(40).key, "E1")

    def test_num_is_stored(self):
        self.assertEqual(MusicNote(55).num, 55)

    def test_add_interval(self):
        # A major third (C -> E) is an interval of 4 semitones.
        new_note = MusicNote(48).add(4)
        self.assertEqual(new_note.num, 52)
        self.assertEqual(new_note.key, "E")

    def test_add_keeps_numbering_consistent(self):
        note = MusicNote(48).add(12)
        self.assertEqual(note.num, 60)
        self.assertEqual(note.key, "c")

    def test_keynotes_cover_twelve_pitches(self):
        base_values = sorted(KEYNOTES.values())
        self.assertEqual(len(base_values), 12)
        self.assertEqual(len(set(base_values)), 12)


if __name__ == "__main__":
    unittest.main()
