import unittest

from src.hand.RightHand import calculateRightPick
from src.utils.avatar_adapter import (
    get_right_hand_format,
    is_legacy_avatar,
    load_avatar_data,
)


class TestAvatarAdapter(unittest.TestCase):
    def test_load_avatar_data_is_cached_and_preserves_original_format(self):
        first = load_avatar_data("asuka")
        second = load_avatar_data("asuka")
        self.assertIs(first, second)
        self.assertEqual(get_right_hand_format(first), "old_ball")
        self.assertTrue(is_legacy_avatar("asuka"))

    def test_right_hand_format_detection_for_all_layouts(self):
        self.assertEqual(
            get_right_hand_format(
                {"RIGHT_HAND_POSITIONS": {"Normal_P0_H_R": [0, 0, 0]}}
            ),
            "new",
        )
        self.assertEqual(
            get_right_hand_format(
                {
                    "RIGHT_HAND_POSITIONS": {"h0": [0, 0, 0]},
                    "RIGHT_HAND_LINES": {
                        "right_hand_normal_p0": {"vector": [0, 0, 1]}
                    },
                }
            ),
            "legacy_2025",
        )
        self.assertEqual(
            get_right_hand_format(
                {"RIGHT_HAND_POSITIONS": {"T_ball": [0, 0, 0]}}
            ),
            "old_ball",
        )
        self.assertEqual(
            get_right_hand_format({"RIGHT_HAND_POSITIONS": {}}),
            "legacy_2024",
        )

    def test_old_electric_pick_still_uses_legacy_path_after_normalization(self):
        result = calculateRightPick("Furina_E", 2, False, True)
        self.assertEqual(set(result.keys()), {"T_R"})


if __name__ == "__main__":
    unittest.main()
