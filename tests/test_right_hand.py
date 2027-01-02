import unittest

import numpy as np

from src.hand.RightHand import (
    RightHand,
    calculateRightHandFingers,
    generatePossibleRightHands,
)
from src.utils.avatar_adapter import load_avatar_data
from src.utils.musicdoll_convert import _convert_right_hand_frame

ALL_FINGERS = ["p", "i", "m", "a"]
ALL_STRINGS = [0, 1, 2, 3, 4, 5]


def _musicdoll_pose_entry(position):
    return {"position": list(position), "rotation": [1.0, 0.0, 0.0, 0.0]}


def _make_musicdoll_bass_avatar():
    """构造 4 弦 musicdoll 贝斯的右手数据：弦 i 位于 y = -i 的直线上（x 0~5，z=1）。"""
    anchors = {
        "P0": [0.0, 0.0, 1.0],
        "P1": [0.0, -3.0, 1.0],
        "P2": [5.0, 0.0, 1.0],
        "P3": [5.0, -3.0, 1.0],
    }
    states = {
        "low": {"H_R": [-2.0, -1.5, 3.0], "p": [1.0, -3.0, 1.5], "i": [1.5, -1.0, 1.5],
                "m": [2.0, -1.0, 1.5], "a": [2.5, 0.0, 1.5], "ch": [3.0, 1.0, 1.5]},
        "high": {"H_R": [-2.0, -0.5, 3.0], "p": [1.0, -1.0, 1.5], "i": [1.5, 0.0, 1.5],
                 "m": [2.0, 0.0, 1.5], "a": [2.5, 0.0, 1.5], "ch": [3.0, 0.0, 1.5]},
        "end": {"H_R": [-2.0, -3.5, 3.0], "p": [1.0, -4.0, 1.5], "i": [1.5, -4.0, 1.5],
                "m": [2.0, -4.0, 1.5], "a": [2.5, -4.0, 1.5], "ch": [3.0, -4.0, 1.5]},
    }
    right_hand = {}
    for state, poses in states.items():
        right_hand[f"Normal_P{state}_H_R"] = _musicdoll_pose_entry(poses["H_R"])
        for finger in ("p", "i", "m", "a", "ch"):
            right_hand[f"{finger}{state}"] = _musicdoll_pose_entry(poses[finger])
    return {
        "_right_hand_format": "musicdoll",
        "LEFT_FINGER_POSITIONS": anchors,
        "RIGHT_HAND_POSITIONS": right_hand,
    }


def _expected_musicdoll_hand(data, ratio):
    low = np.asarray(data["RIGHT_HAND_POSITIONS"]["Normal_Plow_H_R"]["position"], dtype=float)
    high = np.asarray(data["RIGHT_HAND_POSITIONS"]["Normal_Phigh_H_R"]["position"], dtype=float)
    return low + ratio * (high - low)


class TestGeneratePossibleRightHands(unittest.TestCase):
    def test_more_than_four_strings_uses_fixed_shape(self):
        combinations = generatePossibleRightHands(
            [0, 1, 2, 3, 4], ALL_FINGERS, ALL_STRINGS)
        self.assertEqual(len(combinations), 1)
        self.assertEqual(combinations[0]["usedFingers"], [])
        self.assertEqual(combinations[0]["rightFingerPositions"], [5, 4, 3, 2])

    def test_single_string_returns_candidates(self):
        combinations = generatePossibleRightHands(
            [0], ALL_FINGERS, ALL_STRINGS)
        self.assertGreater(len(combinations), 0)
        for combo in combinations:
            self.assertIn("usedFingers", combo)
            self.assertIn("rightFingerPositions", combo)
            # Four fingers always map to four string positions.
            self.assertEqual(len(combo["rightFingerPositions"]), 4)

    def test_two_strings_returns_candidates(self):
        combinations = generatePossibleRightHands(
            [0, 1], ALL_FINGERS, ALL_STRINGS)
        self.assertGreater(len(combinations), 0)

    def test_low_strings_have_four_positions_and_cover_all_touched(self):
        finger_index = {"p": 0, "i": 1, "m": 2, "a": 3}
        for touched in ([4, 3], [4, 3, 2], [3, 2, 1, 0]):
            combinations = generatePossibleRightHands(
                touched, ALL_FINGERS, ALL_STRINGS)
            self.assertGreater(len(combinations), 0)
            for combo in combinations:
                positions = combo["rightFingerPositions"]
                used = combo["usedFingers"]
                self.assertEqual(len(positions), 4)
                self.assertEqual(len(used), len(set(used)))
                covered = {positions[finger_index[f]] for f in used}
                self.assertEqual(covered, set(touched))


class TestRightHand(unittest.TestCase):
    def test_construction_stores_fields(self):
        hand = RightHand(["i"], [5, 4, 3, 2], ["p"])
        self.assertEqual(hand.usedFingers, ["i"])
        self.assertEqual(hand.rightFingerPositions, [5, 4, 3, 2])
        self.assertEqual(hand.preUsedFingers, ["p"])
        self.assertFalse(hand.isArpeggio)

    def test_diff_of_identical_rest_hands_is_zero(self):
        # A rest shape uses no fingers, so there is no repeated-finger penalty.
        hand1 = RightHand([], [5, 4, 3, 2], [])
        hand2 = RightHand([], [5, 4, 3, 2], [])
        self.assertEqual(hand1.calculateDiff(hand2), 0)

    def test_repeating_a_finger_incurs_penalty(self):
        # Repeating the same active finger between two steps is penalized.
        hand1 = RightHand(["i"], [5, 4, 3, 2], [])
        hand2 = RightHand(["i"], [5, 4, 3, 2], [])
        self.assertEqual(hand1.calculateDiff(hand2), 20)

    def test_diff_is_non_negative(self):
        hand1 = RightHand(["i"], [5, 4, 3, 2], [])
        hand2 = RightHand(["m"], [4, 3, 2, 1], [])
        self.assertGreaterEqual(hand1.calculateDiff(hand2), 0)

    def test_bass_allows_equal_adjacent_positions(self):
        bass = RightHand([], [3, 2, 1, 0], [], is_playing_bass=True)
        self.assertTrue(
            bass.validateRightHandByFingerPositions(["p", "i"], [3, 2, 2, 1], True))
        self.assertFalse(
            bass.validateRightHandByFingerPositions(["p", "i"], [3, 2, 3, 1], True))

    def test_guitar_requires_strictly_decreasing_positions(self):
        guitar = RightHand([], [5, 4, 3, 2], [], is_playing_bass=False)
        self.assertTrue(
            guitar.validateRightHandByFingerPositions(["p", "i"], [5, 4, 3, 2], True))
        self.assertFalse(
            guitar.validateRightHandByFingerPositions(["p", "i"], [5, 4, 4, 2], True))


class TestMusicdollFingerPositionMethod(unittest.TestCase):
    def setUp(self):
        # Mavuika_E 是仓库内置的 musicdoll 右手格式样本，包含 low/end/high 三态与五根手指位姿
        self.avatar_data = load_avatar_data("Mavuika_E")

    def test_returns_all_right_hand_controllers(self):
        for used_fingers, positions in (
            ([], [5, 4, 3, 2]),
            (["p"], [5, 4, 3, 2]),
            (["i"], [5, 4, 3, 2]),
            (["p", "m"], [5, 2, 1, 0]),
            (["p", "i", "m", "a"], [5, 4, 3, 2]),
        ):
            for is_after_played in (False, True):
                result = calculateRightHandFingers(
                    self.avatar_data, positions, used_fingers, 5,
                    isAfterPlayed=is_after_played,
                )
                self.assertEqual(
                    set(result.keys()),
                    {"H_R", "H_rotation_R", "T_R", "I_R", "M_R", "R_R", "P_R"},
                )
                for key, value in result.items():
                    array = np.asarray(value, dtype=float)
                    self.assertEqual(
                        array.shape, (4,) if key == "H_rotation_R" else (3,))
                    self.assertTrue(np.all(np.isfinite(array)))

    def test_arpeggio_uses_low_and_end_states(self):
        ready = calculateRightHandFingers(
            self.avatar_data, [5, 4, 3, 2], [], 5, isAfterPlayed=False)
        played = calculateRightHandFingers(
            self.avatar_data, [5, 4, 3, 2], [], 5, isAfterPlayed=True)
        rhp = self.avatar_data["RIGHT_HAND_POSITIONS"]
        np.testing.assert_allclose(
            ready["H_R"], rhp["Normal_Plow_H_R"]["position"], atol=1e-6)
        np.testing.assert_allclose(
            played["H_R"], rhp["Normal_Pend_H_R"]["position"], atol=1e-6)
        np.testing.assert_allclose(ready["I_R"], rhp["ilow"]["position"], atol=1e-6)
        np.testing.assert_allclose(played["I_R"], rhp["iend"]["position"], atol=1e-6)

    def test_plucked_finger_touches_target_string(self):
        result_ready = calculateRightHandFingers(
            self.avatar_data, [5, 4, 3, 2], ["i"], 5, isAfterPlayed=False)
        result_played = calculateRightHandFingers(
            self.avatar_data, [5, 4, 3, 2], ["i"], 5, isAfterPlayed=True)
        touch_position = (
            np.asarray(result_ready["I_R"]) + np.asarray(result_played["I_R"])) / 2
        anchors = self.avatar_data["LEFT_FINGER_POSITIONS"]
        P0, P1 = np.asarray(anchors["P0"]), np.asarray(anchors["P1"])
        P2, P3 = np.asarray(anchors["P2"]), np.asarray(anchors["P3"])
        weight = 4 / 5  # i 指在 [5, 4, 3, 2] 组合里拨 4 弦
        S = P0 + (P1 - P0) * weight
        E = P2 + (P3 - P2) * weight
        direction = (E - S) / np.linalg.norm(E - S)
        offset = touch_position - S
        distance_to_line = np.linalg.norm(offset - np.dot(offset, direction) * direction)
        self.assertLess(distance_to_line, 1e-4)

    def test_converted_fingers_reconstruct_world_positions(self):
        result = calculateRightHandFingers(
            self.avatar_data, [5, 4, 3, 2], ["p", "i", "m", "a"], 5,
            isAfterPlayed=True,
        )
        converted = _convert_right_hand_frame(result)
        hand_position = np.asarray(converted["H_R"]["position"])
        quaternion = np.asarray(converted["H_R"]["rotation"])
        for controller in ("T_R", "I_R", "M_R", "R_R", "P_R"):
            self.assertIn(controller, converted)
            local_position = np.asarray(converted[controller]["position"])
            self.assertEqual(
                converted[controller]["rotation"], [1.0, 0.0, 0.0, 0.0])
            # 用四元数把局部位置转回世界坐标，应与原始输出一致
            w, x, y, z = quaternion / np.linalg.norm(quaternion)
            u = np.array([x, y, z])
            world = local_position + 2 * w * np.cross(u, local_position) + 2 * np.cross(
                u, np.cross(u, local_position))
            np.testing.assert_allclose(
                world + hand_position, result[controller], atol=1e-6)


class TestMusicdollBassHandPosition(unittest.TestCase):
    """musicdoll 贝斯（4 弦）右手手位单独标定，吉他保持原公式。"""

    def setUp(self):
        self.bass_data = _make_musicdoll_bass_avatar()

    def test_bass_hand_position_scaled_to_guitar_range(self):
        # p 拨最低弦（索引 3）：平均弦索引 9/4 → 折算 6 弦刻度 15/4 → hand_position 1.35 → ratio 0.45
        result = calculateRightHandFingers(
            self.bass_data, [3, 2, 1, 0], ["p"], 3, isAfterPlayed=False)
        np.testing.assert_allclose(
            result["H_R"], _expected_musicdoll_hand(self.bass_data, 0.45), atol=1e-6)

        # i 拨最低弦：平均弦索引 3 → 折算 5 → hand_position 0.6 → ratio 0.2（未标定时为 0.6）
        result = calculateRightHandFingers(
            self.bass_data, [3, 3, 2, 1], ["i"], 3, isAfterPlayed=False)
        np.testing.assert_allclose(
            result["H_R"], _expected_musicdoll_hand(self.bass_data, 0.2), atol=1e-6)

        # 四指低音手型：平均弦索引 12/7 → 折算 20/7 → ratio 22/35 ≈ 0.629（未标定时为 0.857）
        result = calculateRightHandFingers(
            self.bass_data, [3, 2, 1, 0], ["p", "i", "m", "a"], 3, isAfterPlayed=False)
        expected_ratio = ((-0.6 * (12 / 7) * 5 / 3) + 3.6) / 3
        self.assertAlmostEqual(expected_ratio, 22 / 35)
        np.testing.assert_allclose(
            result["H_R"], _expected_musicdoll_hand(self.bass_data, expected_ratio), atol=1e-6)

    def test_musicdoll_guitar_hand_position_unchanged(self):
        guitar_data = load_avatar_data("Mavuika_E")
        for used_fingers, positions, ratio in (
            (["p"], [5, 4, 3, 2], 0.45),
            (["i"], [5, 5, 4, 3], 0.2),
            (["p", "i", "m", "a"], [5, 4, 3, 2], 0.5142857142857142),
        ):
            result = calculateRightHandFingers(
                guitar_data, positions, used_fingers, 5, isAfterPlayed=False)
            np.testing.assert_allclose(
                result["H_R"], _expected_musicdoll_hand(guitar_data, ratio), atol=1e-6)


if __name__ == "__main__":
    unittest.main()
