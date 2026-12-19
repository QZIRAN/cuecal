import random
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from cuecal import LIMIT, DAY100, calibrate, millis, stamp, retime

ONE = b"1\n00:00:01,000 --> 00:00:02,000\nA\n"
SAME = calibrate((0, 0), (1, 1))


class Clock(unittest.TestCase):
    def test_boundaries_and_carries(self):
        for ms in (0, 1, 999, 1000, 59999, 60000, 3599999, 3600000, DAY100-1):
            self.assertEqual(millis(stamp(ms)), ms)
        for ms in (-1, DAY100):
            self.assertRaises(ValueError, stamp, ms)

    def test_strict_ascii_clock(self):
        for token in ("00:60:00,000", "00:00:60,000", "100:00:00,000", "00:00:00.000",
                      "0:00:00,000", "00:00:00,01", "１２:00:00,000", "00:00:00,000 "):
            with self.subTest(token=token):
                self.assertRaises(ValueError, millis, token)

    def test_oracle(self):
        rng = random.Random(377)
        for _ in range(5000):
            a, c = sorted(rng.sample(range(DAY100), 2))
            b, d = sorted(rng.sample(range(DAY100), 2))
            t = rng.randrange(DAY100)
            exact = Fraction((c-t)*b + (t-a)*d, c-a)
            transform = calibrate((a, b), (c, d))
            self.assertEqual((transform(a), transform(c)), (b, d))
            if 0 <= exact <= DAY100-1:
                lo = int(exact)
                self.assertEqual(transform(t), lo + (exact-lo >= Fraction(1, 2)))
            else:
                self.assertRaises(ValueError, transform, t)

    def test_half_ties_and_extrapolation(self):
        f = calibrate((3, 3), (5, 4))
        self.assertEqual([f(t) for t in (0, 2, 4, 6)], [2, 3, 4, 5])
        self.assertRaises(ValueError, calibrate((1, 0), (4, 1)), 0)
        self.assertRaises(ValueError, calibrate((1, DAY100-2), (4, DAY100-1)), 5)

    def test_invalid_anchors(self):
        for last in ((1, 2), (2, 1), (0, 2), (2, 0)):
            self.assertRaises(ValueError, calibrate, (1, 1), last)


class Subtitles(unittest.TestCase):
    def test_unicode_multiline_overlaps_bom(self):
        original = ONE + "\n2\n00:00:01,500 --> 00:00:03,000\n  你好  \n<i>🎧</i>\n".encode()
        raw = b"\xef\xbb\xbf" + original.replace(b"\n", b"\r\n")
        self.assertEqual(retime(raw, SAME), original)

    def test_bad_inputs(self):
        for raw in (b"", b"\xff", ONE+b"\0", ONE+b"\r", ONE+b"   ", ONE.replace(b"A", b" "),
                    ONE.replace(b" --> ", b"-->"), ONE.replace(b"02,", b"01,"),
                    ONE+b"\n"+ONE, ONE+b"\n2\n00:00:00,000 --> 00:00:01,000\nB",
                    b"x"*(LIMIT+1)):
            with self.subTest(prefix=raw[:60]):
                self.assertRaises(ValueError, retime, raw, SAME)

    def test_collapse(self):
        with self.assertRaisesRegex(ValueError, "cue 1: duration collapses"):
            retime(ONE, calibrate((0, 0), (10000, 1)))

    def test_cli_no_clobber_or_partial_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp)/"in.srt", Path(tmp)/"out.srt"
            cmd = [sys.executable, "cuecal.py", source, out, "--first", stamp(0), stamp(500),
                   "--last", stamp(2000), stamp(4500)]
            def invoke():
                return subprocess.run(cmd, capture_output=True, timeout=5)
            source.write_bytes(ONE+b"\n2\nbad\nB")
            result = invoke()
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"cue 2", result.stderr)
            self.assertFalse(out.exists())
            source.write_bytes(ONE)
            self.assertEqual(invoke().returncode, 0)
            self.assertEqual(out.read_bytes(), b"1\n00:00:02,500 --> 00:00:04,500\nA\n")
            out.write_bytes(b"protected")
            self.assertEqual(invoke().returncode, 2)
            self.assertEqual(out.read_bytes(), b"protected")
