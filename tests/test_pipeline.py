import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mido import Message, MetaMessage, MidiFile, MidiTrack

import FretDancer
from src.animate.animate import ElectronicRightHand2Animation, leftHand2Animation
from src.HandPoseRecorder import HandPoseRecordPool, RightHandRecorder
from src.hand.LeftFinger import get_string_indices
from src.hand.RightHand import RightHand

GUITAR_STRINGS = ["e", "b", "G", "D", "A", "E1"]


def create_test_midi(path: Path) -> None:
    midi = MidiFile(ticks_per_beat=480)
    meta_track = MidiTrack()
    meta_track.append(MetaMessage("set_tempo", tempo=500000, time=0))
    midi.tracks.append(meta_track)

    note_track = MidiTrack()
    note_track.append(MetaMessage("track_name", name="TestSong", time=0))
    note_track.append(Message("note_on", note=60, velocity=100, time=0))
    note_track.append(Message("note_off", note=60, velocity=0, time=480))
    note_track.append(Message("note_on", note=64, velocity=100, time=0))
    note_track.append(Message("note_off", note=64, velocity=0, time=480))
    midi.tracks.append(note_track)
    midi.save(str(path))


def make_right_hand_pool() -> HandPoseRecordPool:
    pool = HandPoseRecordPool(100)
    init_recorder = RightHandRecorder()
    init_hand = RightHand([], [5, 4, 3, 2], [])
    init_recorder.addHandPose(init_hand, 0, 0)
    pool.insert_new_hand_pose_recorder(init_recorder, 0)
    return pool


class TestRightHandFallback(unittest.TestCase):
    def test_empty_pool_falls_back_to_previous_hand(self):
        pool = make_right_hand_pool()
        init_hand = pool.curHandPoseRecordPool[0].currentHandPose()

        item = {
            "real_tick": 480,
            "leftHand": [
                {
                    "fingerIndex": 1,
                    "fingerInfo": {
                        "press": 1,
                        "stringIndex": 2,
                        "stringIndices": [2],
                    },
                }
            ],
        }
        with patch.object(FretDancer, "generatePossibleRightHands", return_value=[]):
            FretDancer.generateRightHandRecorder(item, pool, 0, 0, 5)

        self.assertEqual(len(pool.curHandPoseRecordPool), 1)
        recorder = pool.curHandPoseRecordPool[0]
        self.assertEqual(len(recorder.handPoseList), 2)
        self.assertIs(recorder.currentHandPose(), init_hand)
        self.assertEqual(recorder.real_ticks, [0, 480])


class TestBarreStringIndices(unittest.TestCase):
    def test_get_string_indices_prefers_all_strings_and_falls_back(self):
        self.assertEqual(
            get_string_indices({"stringIndex": 4, "stringIndices": [0, 1]}),
            [0, 1],
        )
        self.assertEqual(get_string_indices({"stringIndex": 4}), [4])

    def test_right_hand_uses_all_strings_of_barre_finger(self):
        pool = make_right_hand_pool()
        item = {
            "real_tick": 480,
            "leftHand": [
                {
                    "fingerIndex": 1,
                    "fingerInfo": {
                        "press": 1,
                        "stringIndex": 4,
                        "stringIndices": [0, 1],
                    },
                }
            ],
        }
        captured = {}

        def fake_generate(touched_strings, all_fingers, all_strings):
            captured["touched"] = list(touched_strings)
            return []

        with patch.object(
            FretDancer,
            "generatePossibleRightHands",
            side_effect=fake_generate,
        ):
            FretDancer.generateRightHandRecorder(item, pool, 0, 0, 5)

        # 横按食指代表弦是 4，但实际按到的 0、1 弦都应该交给右手拨弦
        self.assertEqual(captured["touched"], [1, 0])


class TestNoBarreAvatar(unittest.TestCase):
    def test_left_hand_animation_auto_disables_barre_with_warning(self):
        recorder = [
            {
                "real_tick": 0,
                "frame": 0,
                "pitchwheel": 0,
                "use_barre": True,
                "hand_position": 3,
                "leftHand": [
                    {
                        "fingerIndex": 1,
                        "fingerInfo": {
                            "press": 1,
                            "stringIndex": 4,
                            "stringIndices": [0, 1],
                            "fret": 3,
                        },
                    },
                    {
                        "fingerIndex": 2,
                        "fingerInfo": {
                            "press": 0,
                            "stringIndex": 2,
                            "stringIndices": [2],
                            "fret": 3,
                        },
                    },
                    {
                        "fingerIndex": 3,
                        "fingerInfo": {
                            "press": 0,
                            "stringIndex": 2,
                            "stringIndices": [2],
                            "fret": 3,
                        },
                    },
                    {
                        "fingerIndex": 4,
                        "fingerInfo": {
                            "press": 0,
                            "stringIndex": 2,
                            "stringIndices": [2],
                            "fret": 3,
                        },
                    },
                ],
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            recorder_file = tmp_path / "left_hand_recorder.json"
            recorder_file.write_text(json.dumps(recorder), encoding="utf-8")
            animation_file = tmp_path / "left_hand_animation.json"
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                leftHand2Animation(
                    "asuka",
                    str(recorder_file),
                    str(animation_file),
                    FPS=24,
                    max_string_index=5,
                    disable_barre=False,
                )
            self.assertIn("角色没有横按数据", stdout.getvalue())
            self.assertTrue(animation_file.is_file())


class TestGenerationPipeline(unittest.TestCase):
    def _patch_output_dirs(self, tmp_path: Path):
        dirs = {}
        for name in (
            "midi_info",
            "hand_recorder",
            "hand_animation",
            "string_recorder",
            "animation_config",
        ):
            path = tmp_path / name
            path.mkdir(parents=True, exist_ok=True)
            dirs[name] = path
        return patch.multiple(
            FretDancer,
            OUTPUT_MIDI_INFO_DIR=dirs["midi_info"],
            OUTPUT_HAND_RECORDER_DIR=dirs["hand_recorder"],
            OUTPUT_HAND_ANIMATION_DIR=dirs["hand_animation"],
            OUTPUT_STRING_RECORDER_DIR=dirs["string_recorder"],
            OUTPUT_ANIMATION_CONFIG_DIR=dirs["animation_config"],
            ensure_output_dirs=lambda: None,
        )

    def test_pipeline_creates_absolute_animation_config_and_is_reproducible(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            midi_file = tmp_path / "tiny.mid"
            create_test_midi(midi_file)

            with self._patch_output_dirs(tmp_path):
                result = FretDancer.run_generation_pipeline(
                    avatar="asuka",
                    midiFilePath=midi_file,
                    track_number=[1],
                    channel_number=-1,
                    FPS=24,
                    guitar_string_notes=GUITAR_STRINGS,
                    note_offset=0,
                    capo_number=0,
                    seed=42,
                    disable_barre=True,
                    use_harm_note=False,
                )
                config_file = Path(result["animation_config_file"])
                config = json.loads(config_file.read_text(encoding="utf-8"))
                for key in (
                    "guitar_string_recorder_file",
                    "left_hand_animation_file",
                    "right_hand_animation_file",
                ):
                    self.assertTrue(Path(config[key]).is_absolute())
                    self.assertTrue(Path(config[key]).is_file())

                first_left_animation = Path(
                    result["left_hand_animation_file"]
                ).read_bytes()

                FretDancer.run_generation_pipeline(
                    avatar="asuka",
                    midiFilePath=midi_file,
                    track_number=[1],
                    channel_number=-1,
                    FPS=24,
                    guitar_string_notes=GUITAR_STRINGS,
                    note_offset=0,
                    capo_number=0,
                    seed=42,
                    disable_barre=True,
                    use_harm_note=False,
                )
                second_left_animation = Path(
                    result["left_hand_animation_file"]
                ).read_bytes()

            self.assertEqual(first_left_animation, second_left_animation)

    def test_pipeline_empty_track_error_lists_all_tracks(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            midi_file = tmp_path / "tiny.mid"
            create_test_midi(midi_file)
            with self._patch_output_dirs(tmp_path):
                with self.assertRaises(ValueError) as ctx:
                    FretDancer.run_generation_pipeline(
                        avatar="asuka",
                        midiFilePath=midi_file,
                        track_number=[0],
                        channel_number=-1,
                        FPS=24,
                        guitar_string_notes=GUITAR_STRINGS,
                        note_offset=0,
                        capo_number=0,
                    )

        message = str(ctx.exception)
        self.assertIn("没有解析到任何音符", message)
        self.assertIn("轨道 0:", message)
        self.assertIn("轨道 1: TestSong —— 2 个音符", message)


class TestElectronicRightHandRecorder(unittest.TestCase):
    def test_empty_string_records_are_not_written(self):
        recorder = [
            {
                "frame": 0,
                "leftHand": [
                    {
                        "fingerIndex": 1,
                        "fingerInfo": {
                            "press": 0,
                            "stringIndex": 2,
                            "stringIndices": [2],
                        },
                    }
                ],
            },
            {
                "frame": 24,
                "leftHand": [
                    {
                        "fingerIndex": -1,
                        "fingerInfo": {
                            "press": 0,
                            "stringIndex": 2,
                            "stringIndices": [2],
                        },
                    }
                ],
            },
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            recorder_file = tmp_path / "left_hand_recorder.json"
            recorder_file.write_text(json.dumps(recorder), encoding="utf-8")
            right_recorder_file = tmp_path / "right_hand_recorder.json"

            FretDancer.leftHand2ElectronicRightHand(
                str(recorder_file), str(right_recorder_file)
            )
            result = json.loads(right_recorder_file.read_text(encoding="utf-8"))

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["frame"], 24)
        self.assertEqual(result[0]["strings"], [2])


class TestElectronicRightHandAnimation(unittest.TestCase):
    def test_empty_strings_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            avatar_file = tmp_path / "avatar.json"
            avatar_file.write_text(json.dumps({"dummy": 1}), encoding="utf-8")
            recorder_file = tmp_path / "right_hand_recorder.json"
            recorder_file.write_text(
                json.dumps([{"frame": 0, "strings": []}]), encoding="utf-8"
            )
            animation_file = tmp_path / "right_hand_animation.json"

            ElectronicRightHand2Animation(
                str(avatar_file), str(recorder_file), str(animation_file), 24
            )
            result = json.loads(animation_file.read_text(encoding="utf-8"))

        self.assertEqual(result, [])


if __name__ == "__main__":
    unittest.main()
