import unittest
import numpy as np
from src.guitar.Guitar import Guitar
from src.guitar.GuitarString import createGuitarStrings
from src.hand.LeftFinger import LeftFinger
from src.hand.LeftHand import LeftHand
from src.utils.utils import convertNotesToChord, slerp, verifyValidCombination


class TestUtils(unittest.TestCase):
    def test_verifyValidCombination(self):
        # 重复手指在不同品位
        result = [
            {'index': 4, 'fret': 3, 'finger': 1},
            {'index': 3, 'fret': 2, 'finger': 1},
            {'index': 2, 'fret': 0}
        ]
        self.assertEqual(verifyValidCombination(result), False)
        # 手指值小的手指，而Fret值反而大
        result = [
            {'index': 0, 'fret': 3, 'finger': 1},
            {'index': 1, 'fret': 2, 'finger': 2},
            {'index': 2, 'fret': 0}
        ]
        self.assertEqual(verifyValidCombination(result), False)
        # 空弦音自身上有手指
        result = [
            {'index': 2, 'fret': 0, 'finger': 1},
        ]
        self.assertEqual(verifyValidCombination(result), False)

    def test_low_strings_do_not_use_frets_above_16(self):
        guitar = Guitar(createGuitarStrings(["e", "b", "G", "D", "A", "E1"]))
        combos = convertNotesToChord([57], guitar)
        self.assertGreater(len(combos), 0)
        for combo in combos:
            for position in combo:
                if position["index"] > 2:
                    self.assertLessEqual(position["fret"], 16)

    def test_max_fret_controls_fret_range(self):
        strings = createGuitarStrings(["e", "b", "G", "D", "A", "E1"])
        # 高音 e 弦 25 品 = 89
        self.assertEqual(convertNotesToChord([89], Guitar(strings)), [])
        combos = convertNotesToChord([89], Guitar(strings, max_fret=30))
        self.assertTrue(any(
            position["index"] == 0 and position["fret"] == 25
            for combo in combos for position in combo))

    def test_verify_valid_uses_max_fret_with_16_floor(self):
        strings = createGuitarStrings(["e", "b", "G", "D", "A", "E1"])
        # 低音弦（索引 5）食指可按到 16 品（下限），而非 22 - 3 - 5 = 14 品
        fingers = [
            LeftFinger(1, strings[5], 16),
            LeftFinger(2, strings[2], 17),
            LeftFinger(3, strings[2], 18),
            LeftFinger(4, strings[2], 19),
        ]
        hand = LeftHand(fingers)
        self.assertTrue(hand.verifyValid(fingers))
        fingers[0].fret = 17
        self.assertFalse(hand.verifyValid(fingers))

        # max_fret 可调：max_fret=30 时 0 弦四指可按到 30 品
        fingers = [
            LeftFinger(1, strings[0], 27),
            LeftFinger(2, strings[0], 28),
            LeftFinger(3, strings[0], 29),
            LeftFinger(4, strings[0], 30),
        ]
        hand = LeftHand(fingers)
        self.assertTrue(hand.verifyValid(fingers, 30))
        self.assertFalse(hand.verifyValid(fingers, 22))
        fingers[3].fret = 31
        self.assertFalse(hand.verifyValid(fingers, 30))


class TestSlerp(unittest.TestCase):
    def test_slerp_quaternion_rotation(self):
        q1 = np.array([0.0, 0.0, 0.0, 1.0])
        # 绕 z 轴旋转 60°
        q2 = np.array([0.0, 0.0, np.sin(np.pi / 6), np.cos(np.pi / 6)])

        # 中点应为旋转 30°
        expected_mid = np.array(
            [0.0, 0.0, np.sin(np.pi / 12), np.cos(np.pi / 12)])
        mid = slerp(q1, q2, 0.5)
        np.testing.assert_allclose(mid, expected_mid, atol=1e-12)
        np.testing.assert_allclose(np.linalg.norm(mid), 1.0, atol=1e-12)

        # 端点应返回原四元数
        np.testing.assert_allclose(slerp(q1, q2, 0.0), q1, atol=1e-12)
        np.testing.assert_allclose(slerp(q1, q2, 1.0), q2, atol=1e-12)

        # 点积为负时选择较短路径，结果与正向 q2 一致
        np.testing.assert_allclose(slerp(q1, -q2, 0.5), mid, atol=1e-12)


if __name__ == "__main__":
    unittest.main()
