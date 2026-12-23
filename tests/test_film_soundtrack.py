import math
import unittest
from pathlib import Path
from unittest import mock

from reelskit.film.soundtrack import cut, prepare
from reelskit.film.spec import Audio
from reelskit.sound.loudness import Loudness


class CutTests(unittest.TestCase):
    def test_fades_follow_the_end_of_the_film(self) -> None:
        filters = cut(Audio("a.wav", start_s=5, fade_in_s=0.5, fade_out_s=2), 60, 10)
        self.assertEqual(filters[0], "atrim=start=5:duration=10")
        self.assertIn("afade=t=in:d=0.5", filters)
        self.assertIn("afade=t=out:st=8:d=2", filters)

    def test_short_track_fades_out_before_its_own_end(self) -> None:
        self.assertIn("afade=t=out:st=2:d=1", cut(Audio("a.wav", start_s=1, fade_out_s=1), 4, 10))

    def test_no_fades_by_default(self) -> None:
        self.assertNotIn("afade", ",".join(cut(Audio("a.wav"), 4, 10)))

    def test_start_after_the_end_of_the_track_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, r"starts at 9 s, but song\.mp3 lasts 4\.0 s"):
            cut(Audio("music/song.mp3", start_s=9), 4, 10)


class PrepareTests(unittest.TestCase):
    def prepare(self, integrated: float, volume: float = 1) -> str:
        measured = Loudness(integrated, -8, 14, -38, 0.1)
        with (
            mock.patch("reelskit.film.soundtrack.analyse", return_value=measured),
            mock.patch("reelskit.film.soundtrack._length", return_value=30),
        ):
            return prepare(Audio("song.wav", volume=volume), Path(), 10, -14).filters

    def test_measured_track_is_levelled_with_one_gain(self) -> None:
        filters = self.prepare(-28)
        self.assertIn("loudnorm=I=-14:TP=-1.5:LRA=14:linear=true:measured_I=-28:measured_TP=-8", filters)
        self.assertTrue(filters.endswith("apad=whole_dur=10"))

    def test_volume_is_applied_after_the_loudness(self) -> None:
        filters = self.prepare(-28, 0.5)
        self.assertGreater(filters.index("volume=0.5"), filters.index("loudnorm"))

    def test_silence_is_refused(self) -> None:
        with self.assertRaisesRegex(ValueError, r"the chosen part of song\.wav is silent"):
            self.prepare(-math.inf)


if __name__ == "__main__":
    unittest.main()
