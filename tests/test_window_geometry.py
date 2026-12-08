import unittest

from ui.window_geometry import clamp_window_position, initial_window_size


class WindowGeometryTests(unittest.TestCase):
    def test_initial_size_fits_each_supported_work_area(self):
        for width, height in (
            (1366, 768),
            (1024, 600),
            (800, 600),
            (640, 480),
            (600, 400),
        ):
            with self.subTest(workarea=(width, height)):
                actual_width, actual_height = initial_window_size(width, height)
                self.assertGreater(actual_width, 0)
                self.assertGreater(actual_height, 0)
                self.assertLessEqual(actual_width, width)
                self.assertLessEqual(actual_height, height)

    def test_small_work_area_does_not_get_overridden_by_minimum_preference(self):
        self.assertEqual(initial_window_size(320, 240), (294, 206))

    def test_position_is_clamped_inside_work_area(self):
        self.assertEqual(
            clamp_window_position(
                -100, 900, 700, 500, 100, 50, 800, 600
            ),
            (100, 150),
        )

    def test_position_is_clamped_when_window_is_larger_than_work_area(self):
        self.assertEqual(
            clamp_window_position(
                500, 500, 900, 700, 20, 30, 640, 480
            ),
            (20, 30),
        )


if __name__ == "__main__":
    unittest.main()
