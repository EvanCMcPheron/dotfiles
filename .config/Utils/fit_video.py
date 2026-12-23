#!/usr/bin/env python3
"""Shrink a video to just under a size limit (default 20M, for Discord).

1. Encode short samples at a fixed "still looks good" quality, from the source
   resolution downwards, and pick the first one estimated to fit.
2. Two-pass encode at the bitrate that fills the limit.
3. Nudge the bitrate and redo pass 2 until the file lands just under the limit.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HEIGHTS = [2160, 1440, 1080, 720, 480]
PROBE_CRF = 28       # worst quality accepted before stepping down in resolution
SAMPLES, SAMPLE_SECS = 6, 3
AIM = 0.99           # fraction of the limit to aim for
GOOD_ENOUGH = 0.97   # stop retrying once above this fraction
MAX_TRIES = 5
MIN_VIDEO_BPS = 40_000


def parse_size(text):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([KMG]?)(I?)B?", text.strip().upper())
    if not m or (m[3] and not m[2]):
        raise argparse.ArgumentTypeError(f"bad size {text!r} (try 20M, 9.5M, 20MiB)")
    size = int(float(m[1]) * (1024 if m[3] else 1000) ** " KMG".index(m[2] or " "))
    if size <= 0:
        raise argparse.ArgumentTypeError("size must be positive")
    return size


def mb(size):
    return f"{size / 1e6:.2f} MB"


def ffmpeg(*args, stats=True):
    cmd = ["ffmpeg", "-hide_banner", "-nostdin", "-y", "-loglevel", "error"]
    if stats:
        cmd.append("-stats")
    subprocess.run(cmd + [str(a) for a in args], check=True)


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        check=True, stdout=subprocess.PIPE).stdout
    info = json.loads(out)
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    duration = float(info["format"].get("duration", 0))
    if video is None or duration <= 0:
        sys.exit("error: input has no video stream or no known duration")
    num, den = map(int, video["avg_frame_rate"].split("/"))
    return {
        "duration": duration,
        "short_side": min(video["width"], video["height"]),
        "fps": num / den if den else 0,
        "audio": any(s["codec_type"] == "audio" for s in info["streams"]),
    }


def candidates(info, forced_height):
    """(height, fps) options, best first. fps None means keep the source's."""
    source = info["short_side"] // 2 * 2
    if forced_height:
        heights = [min(forced_height // 2 * 2, source)]
    else:
        heights = [source] + [h for h in HEIGHTS if h < source]
    fps = 60 if info["fps"] > 61 else None
    result = []
    for h in heights:
        result.append((h, fps))
        # At low resolutions, dropping to 30 fps beats losing more detail.
        if h <= 720 and info["fps"] > 31:
            result.append((h, 30))
    return result


def video_args(height, fps, preset):
    # Scale the short side so portrait videos work too.
    vf = f"scale='if(gt(iw,ih),-2,{height})':'if(gt(iw,ih),{height},-2)':flags=lanczos"
    if fps:
        vf = f"fps={fps}," + vf
    return ["-vf", vf, "-c:v", "libx264", "-preset", preset, "-pix_fmt", "yuv420p"]


def estimate_video_size(src, vargs, duration, tmp):
    """Estimate the whole video's size at PROBE_CRF from evenly spread samples."""
    if duration <= SAMPLES * SAMPLE_SECS * 1.5:
        spans = [(0, duration)]
    else:
        step = (duration - SAMPLE_SECS) / (SAMPLES - 1)
        spans = [(i * step, SAMPLE_SECS) for i in range(SAMPLES)]
        # Pull the last sample in so it isn't cut short by the end of the file.
        spans[-1] = (max(0, duration - SAMPLE_SECS - 0.5), SAMPLE_SECS)
    out = tmp / "sample.mp4"
    total = 0
    for start, length in spans:
        ffmpeg("-ss", start, "-t", length, "-i", src, *vargs,
               "-crf", PROBE_CRF, "-an", "-sn", "-dn", out, stats=False)
        total += out.stat().st_size
    return total / sum(length for _, length in spans) * duration


def main():
    p = argparse.ArgumentParser(description="Shrink a video to just under a size limit.")
    p.add_argument("input", type=Path)
    p.add_argument("-s", "--size", type=parse_size, default="20M",
                   help="size limit, e.g. 10M, 500M, 20MiB (default: %(default)s)")
    p.add_argument("-o", "--output", type=Path, help="default: <input>_<size>.mp4")
    p.add_argument("--height", type=int, help="force a resolution, e.g. 720")
    p.add_argument("--preset", default="slow",
                   help="x264 preset; faster = quicker but worse (default: %(default)s)")
    p.add_argument("-f", "--force", action="store_true", help="overwrite the output")
    args = p.parse_args()

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            sys.exit(f"error: {tool} not found")
    src, limit = args.input, args.size
    if not src.is_file():
        sys.exit(f"error: no such file: {src}")
    if args.height is not None and args.height < 2:
        sys.exit("error: --height must be at least 2")
    if src.stat().st_size < limit:
        print(f"{src} is already {mb(src.stat().st_size)}, nothing to do.")
        return
    output = args.output or src.with_name(f"{src.stem}_{limit / 1e6:g}M.mp4")
    if output.resolve() == src.resolve():
        sys.exit("error: output would overwrite the input")
    if output.exists() and not args.force:
        sys.exit(f"error: {output} exists (use -f to overwrite)")

    # ffmpeg would treat a name such as "a:b.mp4" or "-x.mp4" specially.
    src = src.resolve()
    info = probe(src)
    duration = info["duration"]
    target = limit * AIM
    total_bps = target * 8 / duration

    # Audio gets up to 15% of the budget, between 32k and 128k.
    audio_bps = int(min(128_000, max(32_000, total_bps * 0.15))) if info["audio"] else 0
    aargs = ["-c:a", "aac", "-b:a", audio_bps, "-ac", 1 if audio_bps < 64_000 else 2]
    video_bps = total_bps - audio_bps
    if video_bps < MIN_VIDEO_BPS:
        sys.exit(f"error: {duration:.0f}s of video can't reasonably fit in {mb(limit)}; trim it first")

    with tempfile.TemporaryDirectory(prefix="fit_video_") as tmp:
        tmp = Path(tmp)
        options = candidates(info, args.height)
        print(f"Video budget: {video_bps / 1000:.0f} kb/s over {duration:.0f}s")
        for height, fps in options:
            label = f"{height}p" + (f" {fps}fps" if fps else "")
            vargs = video_args(height, fps, args.preset)
            if len(options) == 1:
                break
            estimate = estimate_video_size(src, vargs, duration, tmp)
            fits = estimate <= video_bps * duration / 8
            print(f"  {label}: needs about {mb(estimate)} -> {'fits' if fits else 'too big'}")
            if fits:
                break
        else:
            print("  Nothing fits at good quality; using the smallest option, expect artifacts.")

        passlog = ["-passlogfile", tmp / "pass"]
        print(f"Encoding at {label}, pass 1")
        ffmpeg("-i", src, *vargs, "-b:v", int(video_bps), "-pass", 1, *passlog,
               "-an", "-sn", "-dn", "-f", "null", "-")

        best, best_size = tmp / "best.mp4", 0
        for attempt in range(1, MAX_TRIES + 1):
            print(f"Pass 2, try {attempt} at {video_bps / 1000:.0f} kb/s")
            out = tmp / "try.mp4"
            ffmpeg("-i", src, *vargs, "-b:v", int(video_bps), "-pass", 2, *passlog,
                   *aargs, "-sn", "-dn", "-movflags", "+faststart", out)
            size = out.stat().st_size
            print(f"  {mb(size)} ({size / limit:.1%} of limit)")
            if size < limit:
                improved = size > best_size * 1.005
                if size > best_size:
                    out.replace(best)
                    best_size = size
                if size >= limit * GOOD_ENOUGH or not improved:
                    break
            video_bps = max(video_bps + (target - size) * 8 / duration, video_bps * 0.5)

        if not best_size:
            sys.exit(f"error: couldn't get under {mb(limit)}; trim the video or raise the limit")
        shutil.move(best, output)
    print(f"Done: {output} ({mb(best_size)}, {label})")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit(f"error: {e.cmd[0]} failed (exit code {e.returncode})")
    except KeyboardInterrupt:
        sys.exit("\ncancelled")
