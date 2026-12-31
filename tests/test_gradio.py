import importlib.util
import unittest
from unittest.mock import patch

HAS_GRADIO = importlib.util.find_spec("gradio") is not None


@unittest.skipUnless(HAS_GRADIO, "需要安装 Gradio（uv sync --extra ui）")
class TestGradioAlignment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import main as gradio_main

        cls.gradio_main = gradio_main

    def test_check_and_exec_forwards_cli_equivalent_options(self):
        captured = {}

        def fake_main(*args, **kwargs):
            captured["args"] = args
            captured["kwargs"] = kwargs
            return "ok"

        with patch.object(self.gradio_main, "main", side_effect=fake_main):
            result = self.gradio_main.check_and_exec(
                "asuka",
                "Sunburst",
                "1",
                "-1",
                23.976,
                "auto",
                False,
                "",
                -12,
                2,
                42,
                True,
                True,
            )

        self.assertEqual(result, "ok")
        args = captured["args"]
        kwargs = captured["kwargs"]
        self.assertEqual(args[0], "asuka")
        self.assertEqual(args[2], [1])
        self.assertEqual(args[3], -1)
        self.assertEqual(args[4], 23.976)
        self.assertEqual(
            args[5], self.gradio_main.GUITAR_TYPE_OPTIONS["guitar"]
        )
        self.assertEqual(args[6], -12)
        self.assertEqual(args[7], 2)
        self.assertEqual(args[8], 42)
        self.assertTrue(kwargs["disable_barre"])
        self.assertTrue(kwargs["use_harm_note"])
        self.assertEqual(kwargs["max_fret"], 22)

    def test_check_and_exec_auto_selects_bass_tuning(self):
        captured = {}

        def fake_main(*args, **kwargs):
            captured["args"] = args
            return "ok"

        with patch.object(self.gradio_main, "main", side_effect=fake_main):
            result = self.gradio_main.check_and_exec(
                "Coco_B",
                "Sunburst",
                "1",
                "-1",
                24,
                "auto",
                False,
                "",
                0,
                0,
                None,
                False,
                False,
            )

        self.assertEqual(result, "ok")
        self.assertEqual(
            captured["args"][5], self.gradio_main.GUITAR_TYPE_OPTIONS["bass"]
        )

    def test_refresh_asset_files_updates_choices_and_keeps_selection(self):
        with patch.object(
            self.gradio_main,
            "load_asset_files",
            return_value=(["new_avatar"], ["new_song"]),
        ):
            midi_update, avatar_update = self.gradio_main.refresh_asset_files(
                "keep_midi", "keep_avatar"
            )

        self.assertEqual(midi_update["choices"], ["new_song"])
        self.assertEqual(avatar_update["choices"], ["new_avatar"])
        self.assertEqual(midi_update["value"], "keep_midi")
        self.assertEqual(avatar_update["value"], "keep_avatar")


if __name__ == "__main__":
    unittest.main()
