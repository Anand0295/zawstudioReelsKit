import math
import unittest

from reelskit.delivery.timing import Span, choose_span


class SpanTests(unittest.TestCase):
    def test_range_is_counted_in_whole_frames(self) -> None:
        span = choose_span(4, 8, 20, 30)
        self.assertEqual((span.frames, span.start, span.duration), (range(120, 240), 4, 4))
        self.assertEqual(choose_span(1.01, 1.99, 20, 30), Span(30, 60, 30))

    def test_missing_moment_means_the_edge_of_the_film(self) -> None:
        self.assertEqual(choose_span(None, 2, 10, 24).frames, range(48))
        self.assertEqual(choose_span(8, None, 10, 24).frames, range(192, 240))

    def test_range_outside_the_film_is_refused(self) -> None:
        for start, end in ((-1, 2), (4, 4), (5, 3), (0, 10.1), (10, None), (math.nan, 2), (0, math.nan)):
            with (
                self.subTest(start=start, end=end),
                self.assertRaisesRegex(ValueError, "choose a range from 0 to 10 s"),
            ):
                choose_span(start, end, 10, 30)

    def test_range_shorter_than_a_frame_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, "shorter than one frame"):
            choose_span(1, 1.001, 10, 30)


if __name__ == "__main__":
    unittest.main()
