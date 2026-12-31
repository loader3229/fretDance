import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import FretDaner
import FretDancer
import FretDanceOpenSource
from src.utils.paths import (
    CONTROLLER_INFO_DIR,
    MIDI_DIR,
    OUTPUT_DIR,
    ROOT,
    controller_info_path,
    midi_path,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CLI_SCRIPT = REPO_ROOT / "FretDanceOpenSource.py"


class TestCliArguments(unittest.TestCase):
    def test_generate_parses_seed_and_shared_options(self):
        captured = {}

        def fake_cmd_generate(args):
            captured["args"] = args

        argv = [
            "FretDanceOpenSource.py",
            "generate",
            "-a",
            "asuka",
            "-m",
            "Sunburst",
            "--seed",
            "42",
            "--fps",
            "23.976",
            "--note-offset",
            "-12",
            "--disable-barre",
            "--use-harm-note",
            "--max-fret",
            "26",
        ]
        with patch.object(
            FretDanceOpenSource, "cmd_generate", side_effect=fake_cmd_generate
        ), patch.object(sys, "argv", argv):
            FretDanceOpenSource.main()

        args = captured["args"]
        self.assertEqual(args.seed, 42)
        self.assertEqual(args.tracks, "0")
        self.assertEqual(args.fps, 23.976)
        self.assertEqual(args.note_offset, -12)
        self.assertTrue(args.disable_barre)
        self.assertTrue(args.use_harm_note)
        self.assertEqual(args.max_fret, 26)

    def test_parse_helpers_validate_input(self):
        self.assertEqual(
            FretDancer.parse_string_notes("e，b, G, D, A, E1"),
            ["e", "b", "G", "D", "A", "E1"],
        )
        with self.assertRaisesRegex(ValueError, "至少需要两根弦"):
            FretDancer.parse_string_notes("e")
        with self.assertRaisesRegex(ValueError, "无效的弦音高"):
            FretDancer.parse_string_notes("e, not_a_note")

        self.assertEqual(FretDancer.parse_tracks("0, 1"), [0, 1])
        with self.assertRaisesRegex(ValueError, "无效的轨道编号"):
            FretDancer.parse_tracks("a")
        with self.assertRaisesRegex(ValueError, "轨道编号不能为空"):
            FretDancer.parse_tracks(" , ")

        self.assertEqual(FretDancer.parse_max_fret(22), 22)
        self.assertEqual(FretDancer.parse_max_fret("16"), 16)
        self.assertEqual(FretDancer.parse_max_fret(30.0), 30)
        for value in (15, 31, 22.5, "abc"):
            with self.assertRaises(ValueError):
                FretDancer.parse_max_fret(value)


class TestCliPaths(unittest.TestCase):
    def test_path_constants_are_absolute(self):
        for path in (
            ROOT,
            CONTROLLER_INFO_DIR,
            MIDI_DIR,
            OUTPUT_DIR,
            controller_info_path("asuka"),
            midi_path("Sunburst"),
        ):
            self.assertTrue(path.is_absolute(), str(path))
        self.assertTrue(controller_info_path("asuka").is_file())
        self.assertTrue(midi_path("Sunburst").is_file())

    def test_resolve_midi_path_accepts_name_or_full_path(self):
        by_name = FretDancer.resolve_midi_path("Sunburst")
        by_full_path = FretDancer.resolve_midi_path(str(midi_path("Sunburst")))
        self.assertTrue(by_name.is_absolute())
        self.assertEqual(by_name.resolve(), by_full_path.resolve())

    def test_cli_list_works_from_other_cwd(self):
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [sys.executable, str(CLI_SCRIPT), "list"],
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=60,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("可用角色", result.stdout)
        self.assertIn("asuka", result.stdout)

    def test_cli_empty_track_error_lists_all_tracks_from_other_cwd(self):
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(
                [
                    sys.executable,
                    str(CLI_SCRIPT),
                    "generate",
                    "-a",
                    "asuka",
                    "-m",
                    "Sunburst",
                ],
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=120,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("没有解析到任何音符", result.stdout)
        self.assertIn("轨道 0:", result.stdout)
        self.assertIn("轨道 1:", result.stdout)
        self.assertIn("个音符", result.stdout)


class TestFretDanerCompatibilityShim(unittest.TestCase):
    def test_shim_reexports_merged_module(self):
        self.assertIs(FretDaner.update_recorder_pool, FretDancer.update_recorder_pool)
        self.assertIs(FretDaner.main, FretDancer.main)
        self.assertIs(
            FretDaner.generateLeftHandRecoder,
            FretDancer.generateLeftHandRecorder,
        )
        self.assertIs(
            FretDaner.generateRightHandRecoder,
            FretDancer.generateRightHandRecorder,
        )


if __name__ == "__main__":
    unittest.main()
