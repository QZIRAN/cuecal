# CueCal

Code Olympics Winter 2026 · Precision

If a subtitle is 500 ms late at the first clap and 600 ms late at the second, a fixed offset will gradually drift. CueCal aligns both claps and adjusts every caption between and beyond them. No player, upload or third-party package required.

## Try it with Python 3.10 or newer

From a fresh checkout, run the self-checking demo. It builds the zip app in a temporary directory, prints the original and corrected timestamps, then removes a separator in a disposable copy and verifies that the app refuses to write a misleading result.

    python demo.py

To keep your own output, run

    python cuecal.py sample.srt aligned.srt --first 00:00:01,000 00:00:00,500 --last 00:01:41,000 00:01:40,400

The first dialogue starts at 0.500 seconds and the second at 100.400 seconds. Each lasts 999 ms. Use a fresh output path for each run. Each anchor pair gives the subtitle clock first and the matching video clock second.

Run all tests from the repository root.

    python -m unittest -v

The [release](https://github.com/QZIRAN/cuecal/releases/latest) includes a Python zip application. Substitute cuecal.pyz for cuecal.py in the example. To rebuild it, run the following command.

    python build.py

## Why an integer clock?

For anchors (a,b) and (c,d), the projected timestamp is b + (t-a)(d-b)/(c-a). CueCal combines the terms into one numerator, checks the unrounded value against the clock bounds and rounds once. Adding half a denominator before integer division sends exact ties to the later millisecond. Applying the same increasing map to all endpoints preserves order. A cue that would shrink to zero triggers an error.

The tests compare this implementation with an independent weighted average using Python fractions on 5,000 seeded inputs. They also exercise malformed cues, overlaps, multilingual text, extrapolation and output protection through the actual command line.

### A precision trap you can reproduce

Map the entire 359,999,999 ms clock span into its last millisecond. The two middle integer inputs project just below and just above 359,999,998.5 ms. At that magnitude, converting both projections to binary64 gives the same value. The integer calculation returns two different instants. See `test_nearly_half_at_large_magnitude` for the exact example.

Other regressions cover the 8 MiB boundary including BOM bytes, giant indices, invalid UTF-8, missing separators, whitespace-only lines, simultaneous starts, touching endpoints, zero-length results and repeated normalization.

## Input contract

* Plain UTF-8 SRT up to 8 MiB, optional BOM, LF or CRLF. Empty lines separate cues. Whitespace-only lines are invalid.
* Dialogue starting with optional whitespace, ASCII digits and a colon, then containing --> on that line is reserved. This catches a missing separator before a normal timestamp. A literal timing example in dialogue will be rejected. Other broken headers inside dialogue may be indistinguishable from text.
* Consecutive indices starting at 1. Timing lines use exactly HH:MM:SS,mmm --> HH:MM:SS,mmm with ASCII digits and 00 to 99 hours. No position settings.
* Positive durations and nondecreasing starts. Simultaneous speech is allowed. Text and inline tags are kept, with LF output and normalized separators.
* One constant rate correction throughout. Cuts and nonlinear drift need separate edits.
* Validation happens before opening the destination. An existing file is never replaced. An I/O failure during writing can leave an incomplete new file.

## Authorship

OpenAI Codex selected the problem, implemented the program, wrote and ran the tests, and prepared the documentation and build. The tool runs locally with no AI services.
