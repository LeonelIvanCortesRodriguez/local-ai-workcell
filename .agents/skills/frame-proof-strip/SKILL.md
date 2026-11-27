---
name: frame-proof-strip
description: Create a verified two-frame proof strip from Local AI Workcell replay footage. Use when asked for the preset showing zero-based frames 6 and 42.
---

# Frame proof strip

Run the Workcell CLI from the repo root using FFmpeg and FFprobe on PATH.

```bash
python -m workcell.cli proof-strip --input docs/brand/replay.mp4 --output out/replay-proof.png
```

Use the requested local clip and a new PNG path. The preset requires at least 43 decoded frames in the first video stream. It fits frames 6 and 42 into 360 × 224 tiles in that order, preserves aspect ratio, and adds a 16 px `#111827` gutter.

Check for `WORKCELL_PROOF_STRIP_OK` and report the path and SHA-256. The command publishes the 736 × 224 RGB PNG after verifying the tiles and gutter. If the command fails, report the failing check.
