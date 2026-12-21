#!/usr/bin/env python3
from __future__ import annotations

import argparse
import math
import shutil
import subprocess
from pathlib import Path


def duration(path: Path) -> float:
    result = subprocess.run(
        ["/usr/bin/ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract one frame per second, never a partial selection.")
    parser.add_argument("video", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--max-frames", type=int, default=300)
    args = parser.parse_args()
    video = args.video.resolve(strict=True)
    output = args.output.absolute()
    if output.resolve() != output:
        parser.error("output must not traverse links")
    stem = video.stem.replace(" ", "_")
    total = duration(video)
    if not math.isfinite(total) or total <= 0:
        parser.error("invalid video duration")
    times = range(math.ceil(total))
    if len(times) > args.max_frames:
        parser.error(f"{len(times)} frames exceed budget; explicitly approve with --max-frames {len(times)}")
    parent = output
    while not parent.exists():
        parent = parent.parent
    if shutil.disk_usage(parent).free < (4096 + 4 * len(times)) << 20:
        parser.error("insufficient space for full frame set plus 4 GiB reserve")
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    manifest = output / f"{stem}.tsv"
    if manifest.exists() or manifest.is_symlink():
        parser.error("existing frame manifest; use a fresh output")
    pending = manifest.with_suffix(".tsv.partial")
    with pending.open("x", encoding="utf-8") as handle:
        handle.write("index\ttime\tpath\n")
        for index, timestamp in enumerate(times):
            frame = output / f"{stem}-{index:04d}.png"
            if frame.exists() or frame.is_symlink():
                parser.error(f"refusing prior frame: {frame}")
            subprocess.run([
                "/usr/bin/ffmpeg", "-hide_banner", "-loglevel", "error", "-n",
                "-ss", f"{timestamp:.3f}", "-i", str(video), "-frames:v", "1",
                "-vf", "scale=1020:767", "-update", "1", str(frame),
            ], check=True)
            if frame.is_symlink() or not frame.is_file() or not frame.stat().st_size:
                parser.error(f"missing requested frame {timestamp}; incomplete manifest retained")
            handle.write(f"{index}\t{timestamp:.3f}\t{frame}\n")
    subprocess.run(["/usr/bin/mv", "--no-copy", "--update=none-fail", "-T", str(pending), str(manifest)], check=True)
    print(f"video={video}")
    print(f"duration={total:.3f}")
    print(f"frames={len(times)}")
    print(f"manifest={manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
