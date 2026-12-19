"""Run the packaged CLI twice in isolation and verify both outcomes."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
EXPECTED = """1
00:00:00,500 --> 00:00:01,499
First clap

2
00:01:40,400 --> 00:01:41,399
Second clap
"""


def demo():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name in ("build.py", "cuecal.py", "sample.srt"):
            shutil.copyfile(ROOT / name, folder / name)
        subprocess.run([sys.executable, "build.py"], cwd=folder, check=True)
        source = folder / "sample.srt"
        output = folder / "aligned.srt"
        cmd = [sys.executable, "cuecal.pyz", source, output,
               "--first", "00:00:01,000", "00:00:00,500",
               "--last", "00:01:41,000", "00:01:40,400"]
        print("Original", source.read_text(encoding="utf-8"), sep="\n")
        subprocess.run(cmd, cwd=folder, check=True)
        if output.read_bytes() != EXPECTED.encode():
            raise RuntimeError("unexpected calibration")
        print("Aligned", output.read_text(encoding="utf-8"), sep="\n")
        output.unlink()
        source.write_bytes(source.read_bytes().replace(b"\r\n", b"\n").replace(b"\n\n", b"\n"))
        bad = subprocess.run(cmd, cwd=folder, capture_output=True)
        if bad.returncode != 2 or b"timing-like" not in bad.stderr or output.exists():
            raise RuntimeError("expected rejection without output")
        print("Missing separator rejected, no file created")
        print(bad.stderr.decode().splitlines()[-1])


if __name__ == "__main__":
    demo()
