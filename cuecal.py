"""CueCal: align plain UTF-8 SubRip subtitles to two known video frames."""
import argparse
import re
import sys
from pathlib import Path

LIMIT = 8 * 1024 * 1024
CLOCK_LIMIT = 360_000_000  # 100 hours


def millis(token):
    match = re.fullmatch(r"([0-9]{2}):([0-5][0-9]):([0-5][0-9]),([0-9]{3})", token)
    if not match:
        raise ValueError("expected HH:MM:SS,mmm with minutes and seconds below 60")
    hours, minutes, seconds, fraction = map(int, match.groups())
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + fraction


def stamp(ms):
    if not 0 <= ms < CLOCK_LIMIT:
        raise ValueError("time outside 00:00:00,000 through 99:59:59,999")
    seconds, fraction = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{fraction:03}"


def calibrate(first, last):
    a, b = first
    c, d = last
    if c <= a or d <= b:
        raise ValueError("both source and target anchors must increase")

    denominator = c - a

    def convert(t):
        # Round the complete affine map once. Half ties go to the later instant.
        numerator = b * denominator + (t - a) * (d - b)
        if numerator < 0 or numerator > (CLOCK_LIMIT - 1) * denominator:
            raise ValueError("projected endpoint outside representable range")
        return (2 * numerator + denominator) // (2 * denominator)

    return convert


def retime(raw, convert):
    if len(raw) > LIMIT:
        raise ValueError("input exceeds 8 MiB")
    text = raw.decode("utf-8-sig").replace("\r\n", "\n")
    if "\r" in text or "\x00" in text:
        raise ValueError("bare CR or NUL in input")
    text = text.strip("\n")
    if not text:
        raise ValueError("no cues")
    output = []
    previous = -1
    for number, block in enumerate(re.split(r"\n{2,}", text), 1):
        try:
            fields = block.split("\n", 2)
            if len(fields) != 3 or fields[0] != str(number):
                raise ValueError("expected sequential index, timing, then dialogue")
            dialogue = fields[2]
            # A missing block separator can hide an unconverted timing line.
            # Scan in place, even if a single cue contains millions of lines.
            if re.search(r"^[^\S\n]*$", dialogue, re.MULTILINE):
                raise ValueError("blank dialogue line")
            if re.search(r"^[^\S\n]*[0-9]+:[^\n]*-->", dialogue, re.MULTILINE):
                raise ValueError("timing-like dialogue; check cue separators")
            pair = fields[1].split(" --> ", 2)
            if len(pair) != 2:
                raise ValueError("expected one spaced --> separator")
            start, end = map(millis, pair)
            if start < previous or end <= start:
                raise ValueError("starts must be ordered and durations positive")
            previous = start
            left, right = convert(start), convert(end)
            if left == right:
                raise ValueError("duration collapses below one millisecond")
            output.append(f"{number}\n{stamp(left)} --> {stamp(right)}\n{dialogue}\n")
        except ValueError as exc:
            raise ValueError(f"cue {number}: {exc}") from exc
    return "\n".join(output).encode("utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path, help="new file, never overwritten")
    parser.add_argument("--first", nargs=2, required=True, metavar=("OLD", "NEW"))
    parser.add_argument("--last", nargs=2, required=True, metavar=("OLD", "NEW"))
    args = parser.parse_args()
    try:
        transform = calibrate(tuple(map(millis, args.first)), tuple(map(millis, args.last)))
        with args.source.open("rb") as stream:
            result = retime(stream.read(LIMIT + 1), transform)
        with args.output.open("xb") as dest:
            dest.write(result)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
