import random
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from cuecal import LIMIT, CLOCK_LIMIT, calibrate, millis, stamp, retime

ONE = b"1\n00:00:01,000 --> 00:00:02,000\nA\n"
SAME = calibrate((0, 0), (1, 1))


class Clock(unittest.TestCase):
    def test_boundaries_and_carries(self):
        for ms in (0, 1, 999, 1000, 59999, 60000, 3599999, 3600000, CLOCK_LIMIT-1):
            self.assertEqual(millis(stamp(ms)), ms)
        for ms in (-1, CLOCK_LIMIT):
            self.assertRaises(ValueError, stamp, ms)

    def test_strict_ascii_clock(self):
        for token in ("00:60:00,000", "00:00:60,000", "100:00:00,000", "00:00:00.000",
                      "0:00:00,000", "00:00:00,01", "１２:00:00,000", "00:00:00,000 "):
            with self.subTest(token=token):
                self.assertRaises(ValueError, millis, token)

    def test_oracle(self):
        rng = random.Random(377)
        for _ in range(5000):
            a, c = sorted(rng.sample(range(CLOCK_LIMIT), 2))
            b, d = sorted(rng.sample(range(CLOCK_LIMIT), 2))
            t = rng.randrange(CLOCK_LIMIT)
            exact = Fraction((c-t)*b + (t-a)*d, c-a)
            transform = calibrate((a, b), (c, d))
            self.assertEqual((transform(a), transform(c)), (b, d))
            if 0 <= exact <= CLOCK_LIMIT-1:
                lo = int(exact)
                self.assertEqual(transform(t), lo + (exact-lo >= Fraction(1, 2)))
            else:
                self.assertRaises(ValueError, transform, t)

    def test_half_ties_and_extrapolation(self):
        f = calibrate((3, 3), (5, 4))
        self.assertEqual([f(t) for t in (0, 2, 4, 6)], [2, 3, 4, 5])
        self.assertRaises(ValueError, calibrate((1, 0), (4, 1)), 0)
        self.assertRaises(ValueError, calibrate((1, CLOCK_LIMIT-2), (4, CLOCK_LIMIT-1)), 5)

    def test_nearly_half_at_large_magnitude(self):
        # Both results look like an exact half in binary64.
        top = CLOCK_LIMIT - 1
        f = calibrate((0, top-1), (top, top))
        self.assertEqual(f(top//2), top-1)
        self.assertEqual(f(top//2 + 1), top)

    def test_invalid_anchors(self):
        for last in ((1, 2), (2, 1), (0, 2), (2, 0)):
            self.assertRaises(ValueError, calibrate, (1, 1), last)


class Subtitles(unittest.TestCase):
    def test_unicode_multiline_overlaps_bom(self):
        original = ONE + "\n2\n00:00:01,500 --> 00:00:03,000\n  你好  \n<i>🎧</i>\n".encode()
        raw = b"\xef\xbb\xbf" + original.replace(b"\n", b"\r\n")
        self.assertEqual(retime(raw, SAME), original)

    def test_missing_separator(self):
        second = ONE.replace(b"1\n", b"2\n", 1)
        for line in (second, second.replace(b" --> ", b"-->"), b"  1:23 --> 2:34"):
            with self.assertRaisesRegex(ValueError, "cue 1: timing-like"):
                retime(ONE + line, SAME)
        ordinary = ONE + b"Exit -->\n12:34 meeting\n123\n"
        self.assertEqual(retime(ordinary, SAME), ordinary)

    def test_exact_byte_budget(self):
        raw = ONE[:-1] + b"x" * (LIMIT - len(ONE)) + b"\n"
        self.assertEqual(retime(raw, SAME), raw)
        with self.assertRaisesRegex(ValueError, "8 MiB"):
            retime(b"\xef\xbb\xbf" + raw, SAME)

    def test_simultaneous_and_touching(self):
        raw = ONE + b"\n2\n00:00:01,000 --> 00:00:01,500\nB\n\n3\n00:00:01,500 --> 00:00:02,000\nC\n"
        expected = raw.replace(b"01,000", b"00,500").replace(b"01,500", b"00,750").replace(b"02,000", b"01,000")
        self.assertEqual(retime(raw, calibrate((0, 0), (2, 1))), expected)

    def test_normalization_is_idempotent(self):
        raw = b"\n\n" + ONE + b"\n\n\n" + ONE.replace(b"1\n", b"2\n", 1).rstrip()
        normalized = retime(raw, SAME)
        self.assertEqual(normalized, ONE + b"\n" + ONE.replace(b"1\n", b"2\n", 1))
        self.assertEqual(retime(normalized, SAME), normalized)

    def test_hostile_fields(self):
        for raw in (ONE.replace(b"1\n", b"9"*10000 + b"\n", 1),
                    ONE.replace(b"000\nA", b"000 X1:20\nA"),
                    ONE.replace(b" --> ", b" -->  --> "),
                    ONE + b"\t\nB", ONE + b"\xc0\x80", ONE[:-2]):
            self.assertRaises(ValueError, retime, raw, SAME)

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

class Package(unittest.TestCase):
    def test_packaged_demo(self):
        subprocess.run([sys.executable, "demo.py"], check=True, stdout=subprocess.PIPE, timeout=15)
