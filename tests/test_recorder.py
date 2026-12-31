import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.HandPoseRecorder import HandPoseRecorder


class TestHandPoseRecorderSave(unittest.TestCase):
    def test_duplicate_frames_are_shifted_not_dropped(self):
        recorder = HandPoseRecorder()
        fake_finger = SimpleNamespace(
            _fingerIndex=1,
            stringIndex=2,
            stringIndices=[2],
            fret=3,
            press=1,
        )
        fake_hand = SimpleNamespace(
            fingers=[fake_finger],
            useBarre=False,
            handPosition=3,
        )
        recorder.handPoseList = [None, fake_hand, fake_hand, fake_hand]
        recorder.real_ticks = [0, 100, 120, 960]

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "left_hand.json"
            recorder.save(
                str(output),
                tempo_changes=[(0, 500000, 0)],
                ticks_per_beat=480,
                FPS=1,
            )
            data = json.loads(output.read_text(encoding="utf-8"))

        # 原始帧号分别为 0、0、0、1，后三条不能互相覆盖或被丢弃
        self.assertEqual(len(data), 3)
        self.assertEqual([item["frame"] for item in data], [0, 1, 2])
        self.assertEqual([item["real_tick"] for item in data], [100, 120, 960])


if __name__ == "__main__":
    unittest.main()
