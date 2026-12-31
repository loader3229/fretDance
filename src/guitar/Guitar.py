from .GuitarString import GuitarString, DEFAULT_MAX_FRET
from typing import List, Any


class Guitar():
    """
    params:
    guitarStrings: List of guitar strings. 吉他弦列表
    stringDistance: String spacing. 弦间距
    fullString: Length of string. 整根弦的长度
    max_fret: Maximum playable fret. 最高可用品位
    """

    def __init__(self, guitarStrings: List[GuitarString], use_harm_note: bool = True, stringDistance: float = 0.85, fullString: float = 64.7954, max_fret: int = DEFAULT_MAX_FRET):
        self._stringDistance = stringDistance
        self._fullString = fullString
        self.guitarStrings = guitarStrings
        self.use_harm_notes = use_harm_note
        self.max_fret = max_fret
        self.harm_notes = self.getHarmonicNotes()

    @property
    def getStringDistance(self) -> float:
        return self._stringDistance

    @property
    def getFullString(self) -> float:
        return self._fullString

    def getHarmonicNotes(self) -> list[dict[str, Any]]:
        all_harm_notes = []
        for string in self.guitarStrings:
            base_note = string._baseNote
            string_index = string._stringIndex
            all_harm_notes.append({
                "index": string_index,
                "fret": 5,
                "note": base_note.num + 24
            })
            all_harm_notes.append({
                "index": string_index,
                "fret": 7,
                "note": base_note.num + 19
            })
            all_harm_notes.append({
                "index": string_index,
                "fret": 12,
                "note": base_note.num + 12
            })
            all_harm_notes.append({
                "index": string_index,
                "fret": 4,
                "note": base_note.num + 28
            })
            all_harm_notes.append({
                "index": string_index,
                "fret": 9,
                "note": base_note.num + 28
            })
        return all_harm_notes
