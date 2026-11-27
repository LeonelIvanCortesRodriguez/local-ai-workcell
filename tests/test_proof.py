from __future__ import annotations

import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parent.parent
REPLAY = ROOT / "docs" / "brand" / "replay.mp4"


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "Requires FFmpeg and FFprobe")
class ProofStripTests(unittest.TestCase):
    def setUp(self) -> None:
        workspace = ROOT / "_tmp"
        workspace.mkdir(exist_ok=True)
        temporary = TemporaryDirectory(dir=workspace)
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def command(self, source: Path, output: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", "-m", "workcell.cli", "proof-strip",
             "--input", str(source), "--output", str(output)],
            cwd=ROOT, capture_output=True, text=True,
        )

    def test_cli_writes_verified_proof_once(self) -> None:
        output = self.folder / "review" / "proof.png"
        first = self.command(REPLAY, output)
        self.assertEqual(first.returncode, 0, first.stderr)
        data = output.read_bytes()
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertIn(f"sha256={hashlib.sha256(data).hexdigest()}", first.stdout)

        duplicate = self.command(REPLAY, output)
        self.assertEqual(duplicate.returncode, 1)
        self.assertIn("already exists", duplicate.stderr)
        self.assertEqual(output.read_bytes(), data)

    def test_cli_does_not_fill_missing_tiles_from_short_inputs(self) -> None:
        short = self.folder / "short.mp4"
        subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(REPLAY), "-an", "-frames:v", "42",
             "-c:v", "mpeg4", str(short)],
            check=True, capture_output=True,
        )
        for source, message in ((self.folder / "missing.mp4", "missing"), (short, "at least 43")):
            with self.subTest(source=source.name):
                output = self.folder / "unpublished" / "proof.png"
                result = self.command(source, output)
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stderr)
                self.assertFalse(output.parent.exists())
