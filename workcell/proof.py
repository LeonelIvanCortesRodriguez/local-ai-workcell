"""Build and verify the local replay proof-strip preset."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from .core import WorkcellError, sha256

FRAME_FILTER = "select='eq(n,6)+eq(n,42)'"
TILE_WIDTH = 360
HEIGHT = 224
GUTTER = 16
WIDTH = TILE_WIDTH * 2 + GUTTER
BACKGROUND = "0x111827"
FIT = (
    f"scale={TILE_WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
    f"format=rgb24,pad={TILE_WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2:color={BACKGROUND}"
)
TILE = f"tile=2x1:padding={GUTTER}:margin=0:color={BACKGROUND}"


def _run(program: str, *args: str) -> bytes:
    try:
        return subprocess.run([program, "-v", "error", *args], check=True, capture_output=True).stdout
    except FileNotFoundError as exc:
        raise WorkcellError(f"proof-strip requires {program} on PATH") from exc
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode("utf-8", errors="replace").strip()
        raise WorkcellError(f"{program} failed: {detail or exc.returncode}") from exc


def _probe(path: Path, fields: str, *, count: bool = False) -> list[dict]:
    options = ("-count_frames",) if count else ()
    data = _run(
        "ffprobe", "-protocol_whitelist", "file,pipe", "-select_streams", "v:0", *options,
        "-show_entries", f"stream={fields}", "-of", "json", str(path),
    )
    return json.loads(data).get("streams", [])


def _video(path: Path) -> tuple[str, ...]:
    return ("-nostdin", "-protocol_whitelist", "file,pipe", "-i", str(path), "-map", "0:v:0")


def _verify(source: Path, proof: Path) -> None:
    expected_format = {"codec_name": "png", "width": WIDTH, "height": HEIGHT, "pix_fmt": "rgb24"}
    if _probe(proof, "codec_name,width,height,pix_fmt") != [expected_format]:
        raise WorkcellError("Proof strip must be a 736 x 224 RGB PNG")

    reference = _run(
        "ffmpeg", *_video(source), "-vf", f"{FRAME_FILTER},{FIT}", "-frames:v", "2",
        "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1",
    )
    actual = _run(
        "ffmpeg", *_video(proof), "-frames:v", "1", "-pix_fmt", "rgb24",
        "-f", "rawvideo", "pipe:1",
    )
    row_bytes = TILE_WIDTH * 3
    tile_bytes = row_bytes * HEIGHT
    if len(reference) != 2 * tile_bytes:
        raise WorkcellError("Could not verify both selected video frames")
    gutter = bytes.fromhex(BACKGROUND[2:]) * GUTTER
    expected = b"".join(
        reference[i:i + row_bytes] + gutter + reference[tile_bytes + i:tile_bytes + i + row_bytes]
        for i in range(0, tile_bytes, row_bytes)
    )
    if actual != expected:
        raise WorkcellError("Proof strip pixels differ from frames 6 and 42 or the expected gutter")


def proof_strip(source: Path, output: Path) -> str:
    """Publish a verified PNG at a new output path and return its SHA-256."""
    source = source.absolute()
    output = output.absolute()
    if not source.is_file():
        raise WorkcellError(f"Input video is missing: {source.name}")
    if output.suffix.lower() != ".png":
        raise WorkcellError("Proof strip output must have a .png extension")
    if output.exists() or output.is_symlink():
        raise WorkcellError("Proof strip output already exists")
    streams = _probe(source, "nb_read_frames", count=True)
    decoded = str(streams[0].get("nb_read_frames", "")) if streams else ""
    if not decoded.isdecimal() or int(decoded) < 43:
        raise WorkcellError("Proof strip needs at least 43 decoded frames in the first video stream")

    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        staged = Path(folder) / "proof.png"
        _run(
            "ffmpeg", *_video(source), "-vf", f"{FRAME_FILTER},{FIT},{TILE}",
            "-frames:v", "1", "-update", "1", str(staged),
        )
        _verify(source, staged)
        digest = sha256(staged.read_bytes())
        try:
            # Windows rename refuses an existing destination. POSIX uses a no-clobber link.
            if os.name == "nt":
                staged.rename(output)
            else:
                os.link(staged, output)
        except FileExistsError as exc:
            raise WorkcellError("Proof strip output already exists") from exc
    return digest
