import unittest

from FretDancer import parse_fps


class TestParseFps(unittest.TestCase):
    def test_integer_values_return_int(self):
        for value, expected in (("24", 24), ("24.0", 24), (30, 30), (24.0, 24)):
            result = parse_fps(value)
            self.assertIsInstance(result, int)
            self.assertEqual(result, expected)

    def test_decimal_value_returns_float(self):
        result = parse_fps("23.976")
        self.assertIsInstance(result, float)
        self.assertAlmostEqual(result, 23.976)

    def test_non_positive_values_raise(self):
        for value in (0, "0", 0.0, -1, "-24", "-0.5"):
            with self.assertRaisesRegex(ValueError, "FPS 必须大于 0"):
                parse_fps(value)

    def test_invalid_value_raises(self):
        for value in ("abc", None):
            with self.assertRaisesRegex(ValueError, "无效的 FPS"):
                parse_fps(value)

    def test_nan_and_inf_raise(self):
        for value in ("nan", "inf", float("inf"), float("-inf")):
            with self.assertRaisesRegex(ValueError, "FPS 必须大于 0"):
                parse_fps(value)


if __name__ == "__main__":
    unittest.main()
