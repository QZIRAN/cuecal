"""Build a portable zip application containing just the CLI."""
from pathlib import Path
import tempfile
import zipapp

with tempfile.TemporaryDirectory() as folder:
    Path(folder, "__main__.py").write_bytes(Path("cuecal.py").read_bytes())
    zipapp.create_archive(folder, "cuecal.pyz")
