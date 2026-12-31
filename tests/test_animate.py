import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src.animate.animate import addPitchwheel, interpolate_left_hand_frames


class TestAddPitchwheel(unittest.TestCase):
    def test_pitchwheel_boundaries_are_not_duplicated_or_dropped(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorder_file = Path(tmp) / "left_hand_recorder.json"
            recorder_data = [
                {"real_tick": 100, "frame": 5, "leftHand": [], "pitchwheel": 0},
                {"real_tick": 480, "frame": 24, "leftHand": [], "pitchwheel": 0},
                {"real_tick": 960, "frame": 48, "leftHand": [], "pitchwheel": 0},
            ]
            recorder_file.write_text(json.dumps(recorder_data), encoding="utf-8")

            pitch_wheel_map = [
                {"real_tick": 0, "frame": 0, "pitchwheel": 10},
                {"real_tick": 480, "frame": 24, "pitchwheel": 20},
                {"real_tick": 600, "frame": 30, "pitchwheel": 30},
                {"real_tick": 960, "frame": 48, "pitchwheel": 40},
                {"real_tick": 1200, "frame": 60, "pitchwheel": 50},
            ]
            addPitchwheel(str(recorder_file), pitch_wheel_map)

            result = json.loads(recorder_file.read_text(encoding="utf-8"))
            self.assertEqual(
                [item["real_tick"] for item in result],
                [0, 100, 480, 600, 960, 1200],
            )
            self.assertEqual(
                [item["pitchwheel"] for item in result],
                [10, 0, 20, 30, 40, 50],
            )
            self.assertEqual(
                [item["frame"] for item in result],
                [0, 5, 24, 30, 48, 60],
            )

    def test_same_tick_events_keep_last_value(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorder_file = Path(tmp) / "left_hand_recorder.json"
            recorder_file.write_text(
                json.dumps([{"real_tick": 0, "frame": 0, "leftHand": [], "pitchwheel": 0}]),
                encoding="utf-8",
            )
            pitch_wheel_map = [
                {"real_tick": 100, "frame": 5, "pitchwheel": 10},
                {"real_tick": 100, "frame": 5, "pitchwheel": 20},
            ]
            addPitchwheel(str(recorder_file), pitch_wheel_map)

            result = json.loads(recorder_file.read_text(encoding="utf-8"))
            self.assertEqual(len(result), 2)
            self.assertEqual(result[1]["real_tick"], 100)
            self.assertEqual(result[1]["pitchwheel"], 20)


class TestLastActionRest(unittest.TestCase):
    def test_last_action_frame_uses_rest_state(self):
        beat_state = {
            "H_L": [0.0, 0.0, 0.0],
            "I_L": [1.0, 0.0, 0.0],
            "M_L": [1.0, 0.0, 0.0],
            "R_L": [1.0, 0.0, 0.0],
            "P_L": [1.0, 0.0, 0.0],
        }
        frames = interpolate_left_hand_frames(
            current_frame=10,
            next_frame=None,
            current_beat_state=beat_state,
            next_ready_state=None,
            finger_index_set_need_to_change={1},
            normal=np.array([0.0, 0.0, 1.0]),
            press_distance=0.5,
            press_duration=1,
            action_duration=2,
            rest_duration=3,
            is_first_action=False,
            init_state=None,
            pitchwheel=0,
            next_pitchwheel=0,
            rng=np.random.default_rng(0),
        )
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["frame"], 13)
        # 食指应被抬高 press_distance，而不是继续停在 beat 状态
        self.assertEqual(frames[0]["fingerInfos"]["I_L"], [1.0, 0.0, -0.5])
        self.assertNotEqual(
            frames[0]["fingerInfos"]["I_L"], beat_state["I_L"])


if __name__ == "__main__":
    unittest.main()
