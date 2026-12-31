import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.HandPoseRecorder import HandPoseRecorder


class TestHandPoseRecorderSave(unittest.TestCase):
    def test_duplicate_frames_are_merged_into_one_chord(self):
        recorder = HandPoseRecorder()
        finger1 = SimpleNamespace(
            _fingerIndex=1,
            stringIndex=2,
            stringIndices=[2],
            fret=3,
            press=1,
        )
        finger2 = SimpleNamespace(
            _fingerIndex=2,
            stringIndex=1,
            stringIndices=[1],
            fret=4,
            press=1,
        )
        hand1 = SimpleNamespace(
            fingers=[finger1],
            useBarre=False,
            handPosition=3,
        )
        hand2 = SimpleNamespace(
            fingers=[finger2],
            useBarre=False,
            handPosition=4,
        )
        recorder.handPoseList = [None, hand1, hand2, hand2]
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

        # 前两条音符落在同一帧，应合并为一个包含两个手指的和弦手型
        self.assertEqual(len(data), 2)
        self.assertEqual([item["frame"] for item in data], [0, 1])
        self.assertEqual([item["real_tick"] for item in data], [120, 960])
        self.assertEqual(
            [finger["fingerIndex"] for finger in data[0]["leftHand"]],
            [1, 2],
        )

    def test_merge_prefers_pressed_finger_and_keeps_open_strings(self):
        recorder = HandPoseRecorder()
        pressed = SimpleNamespace(
            _fingerIndex=1,
            stringIndex=2,
            stringIndices=[2],
            fret=3,
            press=1,
        )
        released = SimpleNamespace(
            _fingerIndex=1,
            stringIndex=2,
            stringIndices=[2],
            fret=3,
            press=0,
        )
        open1 = SimpleNamespace(
            _fingerIndex=-1,
            stringIndex=0,
            stringIndices=[0],
            fret=0,
            press=0,
        )
        open2 = SimpleNamespace(
            _fingerIndex=-1,
            stringIndex=5,
            stringIndices=[5],
            fret=0,
            press=0,
        )
        hand1 = SimpleNamespace(
            fingers=[pressed, open1], useBarre=False, handPosition=3
        )
        hand2 = SimpleNamespace(
            fingers=[released, open2], useBarre=False, handPosition=3
        )
        recorder.handPoseList = [None, hand1, hand2]
        recorder.real_ticks = [0, 100, 120]

        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "left_hand.json"
            recorder.save(
                str(output),
                tempo_changes=[(0, 500000, 0)],
                ticks_per_beat=480,
                FPS=1,
            )
            data = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(len(data), 1)
        fingers = data[0]["leftHand"]
        finger1 = [f for f in fingers if f["fingerIndex"] == 1]
        self.assertEqual(len(finger1), 1)
        self.assertEqual(finger1[0]["fingerInfo"]["press"], 1)
        open_strings = sorted(
            f["fingerInfo"]["stringIndex"]
            for f in fingers
            if f["fingerIndex"] == -1
        )
        self.assertEqual(open_strings, [0, 5])


if __name__ == "__main__":
    unittest.main()
