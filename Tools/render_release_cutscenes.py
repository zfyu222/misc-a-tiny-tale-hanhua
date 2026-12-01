"""Apply our caption-only payload to verified Steam videos in a separate staging directory."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
from zipfile import ZipFile

import cv2
import numpy as np

from localize_cutscene import encode, qachecks


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def encoder_options(ffmpeg):
    candidates = [
        ['-c:v', 'h264_nvenc', '-preset', 'p5', '-rc', 'vbr', '-cq', '18', '-b:v', '0'],
        ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18'],
        ['-c:v', 'libopenh264', '-b:v', '8M'],
        ['-c:v', 'h264_mf', '-hw_encoding', '0', '-rate_control', 'quality', '-quality', '90'],
    ]
    for encoder in candidates:
        test = subprocess.run(
            [str(ffmpeg), '-hide_banner', '-v', 'error', '-f', 'lavfi',
             '-i', 'color=s=1920x1080:r=60', '-frames:v', '2',
             *encoder, '-profile:v', 'high', '-f', 'null', '-'],
            capture_output=True, check=False)
        if test.returncode == 0:
            return encoder
    raise RuntimeError('No compatible H.264 encoder found.')


def stage(args):
    with ZipFile(args.data) as archive:
        data = json.loads(archive.read('manifest.json'))
        if data.get('schema') != 1 or len(data['files']) != 10:
            raise ValueError('Invalid caption data.')
        names = set()
        selected = []
        for video in data['files']:
            name = video['file']
            if not re.fullmatch(r'Cinematic_(?:C[1-58]|C6[AB]|C7|Credits)\.mp4', name) or name in names:
                raise ValueError('Unexpected video in caption data.')
            names.add(name)
            if args.only and name not in args.only:
                continue
            path = args.movies / name
            if sha256(path) != video['info']['source_sha256']:
                raise ValueError(f'Unsupported Steam video: {name}')
            selected.append((video, path))
        if not selected or (args.only and set(args.only) != {v['file'] for v, _ in selected}):
            raise ValueError('Unknown cutscene filter.')
        encoder = encoder_options(args.ffmpeg)
        args.out.mkdir(parents=True, exist_ok=False)
        receipts = []
        for video, path in selected:
            info = video['info']
            cues = []
            previous_end = 0
            for cue in video['cues']:
                left, top, right, bottom = cue['box']
                start, end = cue['render_start'], cue['render_end']
                with np.load(io.BytesIO(archive.read(cue['file'])), allow_pickle=False) as arrays:
                    mask, title = arrays['mask'], arrays['title']
                if (not 0 <= left < right <= info['width'] or not 0 <= top < bottom <= info['height']
                        or not previous_end <= start < end <= info['frames']
                        or mask.shape != (bottom - top, right - left) or mask.dtype != np.uint8
                        or title.ndim != 3 or title.shape[2] != 4 or title.dtype != np.uint8):
                    raise ValueError(f'Invalid cue: {cue["file"]}')
                cues.append((cue, {'box': cue['box'], 'mask': mask}, title))
                previous_end = end
            output = args.out / path.name
            print(f'Rendering {path.name} ({len(cues)} cues) ...', flush=True)
            capture = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
            try:
                if not capture.isOpened():
                    raise ValueError(f'Cannot decode {path.name}')
                workers = max(1, min(6, (os.cpu_count() or 2) // 2))
                encode(capture, path, output, args.ffmpeg, info['width'], info['height'],
                       info['fps'], cues, info['frames'], encoder, workers)
            finally:
                capture.release()
            receipt = qachecks(path.name, info, path, output, video['cues'], args.ffprobe, args.ffmpeg)
            if receipt['audio_digest'] != video['audio_digest']:
                raise ValueError(f'Audio verification failed for {path.name}')
            receipts.append(receipt)
        result = {'schema': 1, 'status': 'verified', 'steam_build': 19456627, 'files': receipts}
        (args.out / 'manifest.json').write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('data', 'movies', 'out', 'ffmpeg'):
        parser.add_argument('--' + field, type=Path, required=True)
    parser.add_argument('--ffprobe', type=Path)
    parser.add_argument('--only', nargs='+')
    cv2.setNumThreads(2)
    stage(parser.parse_args())
