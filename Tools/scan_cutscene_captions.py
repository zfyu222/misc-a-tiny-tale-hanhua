"""Sample the lower subtitle band of the original 60 fps cutscenes with CUDA PP-OCR."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

import cv2
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "Tools/image_text"))
from engine import Engine


def scan_movie(movie, directory, engine, interval):
    output = directory / movie.stem
    if (output / "summary.json").exists():
        print(f"{movie.name}: already scanned", flush=True)
        return
    output.mkdir(parents=True)
    frames = output / "frames"
    frames.mkdir()
    video = cv2.VideoCapture(str(movie))
    try:
        fps = video.get(cv2.CAP_PROP_FPS)
        count = int(video.get(cv2.CAP_PROP_FRAME_COUNT))
        width = int(video.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(video.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if not video.isOpened() or min(fps, count, width, height) <= 0:
            raise ValueError(f"Could not read {movie}")
        left, top = round(width * 0.035), round(height * 0.75)
        right, bottom = width - left, round(height * 0.986)
        step = max(1, round(interval * fps))
        errors = 0
        sampled = 0
        frame_number = 0
        with (output / "samples.jsonl").open("x", encoding="utf-8") as stream:
            while video.grab():
                current = frame_number
                frame_number += 1
                if current % step:
                    continue
                success, frame = video.retrieve()
                if not success:
                    raise ValueError(f"Decode failed in {movie.name} at frame {current}")
                crop = frame[top:bottom, left:right]
                regions, problems = engine.run(Image.fromarray(crop[:, :, ::-1]), "caption_band", (left, top))
                image = frames / f"{current:06d}.jpg"
                if not cv2.imwrite(str(image), crop, [cv2.IMWRITE_JPEG_QUALITY, 88]):
                    raise ValueError(f"Could not save evidence frame {image}")
                errors += len(problems)
                sampled += 1
                record = dict(frame=current, time=current / fps, evidence=image.relative_to(output).as_posix(),
                              regions=regions, errors=problems)
                stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                if sampled % 40 == 0:
                    stream.flush()
                    print(f"{movie.name}: {sampled} samples, {current / fps:.1f}s", flush=True)
        if abs(frame_number - count) > 1:
            raise ValueError(f"Decoded {frame_number} frames of {count} in {movie.name}")
        with movie.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        summary = dict(file=movie.name, source_sha256=digest, fps=fps, frames=frame_number,
                       width=width, height=height, crop=[left, top, right, bottom],
                       step=step, samples=sampled, recognition_errors=errors, ocr=engine.metadata)
        (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(f"{movie.name}: scanned {sampled} samples; {errors} OCR errors", flush=True)
    finally:
        video.release()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--movies", required=True, type=Path)
    cli.add_argument("--out", required=True, type=Path)
    cli.add_argument("--interval", default=0.5, type=float)
    args = cli.parse_args()
    if not 0 < args.interval <= 1:
        cli.error("--interval must be between 0 and 1 second")
    args.out.mkdir(parents=True, exist_ok=True)
    movies = sorted(args.movies.glob("*.mp4"))
    if not movies:
        cli.error("no MP4 files found")
    cv2.setNumThreads(2)
    engine = Engine(model_size="medium", device="cuda")
    for movie in movies:
        scan_movie(movie, args.out, engine, args.interval)
