from unittest import TestCase

from personainsight.workers.spark import local_time


class SparkTimeTests(TestCase):
    def test_seconds_and_iso(self):
        for value in ("1798441707", "2026-12-28T07:08:27Z", "2026-12-28 15:08:27"):
            with self.subTest(value=value):
                self.assertEqual(local_time(value), "2026-12-28T15:08:27+08:00")

    def test_milliseconds(self):
        for value in (" 1798441707123 ", 1798441707123):
            with self.subTest(value=value):
                self.assertEqual(local_time(value), "2026-12-28T15:08:27.123000+08:00")

    def test_invalid_time(self):
        for value in (None, "", "invalid", "17984417071"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                local_time(value)
