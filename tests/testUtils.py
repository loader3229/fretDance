import unittest
import numpy as np
from src.guitar.Guitar import Guitar
from src.guitar.GuitarString import createGuitarStrings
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
