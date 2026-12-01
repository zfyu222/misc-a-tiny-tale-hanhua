"""Recover caption stencils and remaster a loose cutscene while copying its audio."""

import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


SPEAKERS = {
    'Cinematic_C1': {'green': (24, 25)},
    'Cinematic_C2': {'green': (8,), 'teal': (11,)},
    'Cinematic_C3': {'teal': (14,)},
    'Cinematic_C4': {'teal': (14,)},
    'Cinematic_C5': {'green': (5, 6), 'red': (9, 10, 11, *range(13, 31))},
    'Cinematic_C6A': {'blue': tuple(range(5, 20)), 'red': (22, 23, 24)},
    'Cinematic_C7': {'red': (2, 19), 'green': (3, 10, 17, 21, 22),
                     'orange': (5, 8, 9, 11), 'blue': (12, 13, 14, 16, 23, 24)},
}
COLORS = {
    'white': (248, 248, 248), 'green': (135, 238, 113), 'teal': (97, 228, 189),
    'red': (212, 83, 100), 'blue': (122, 129, 235), 'orange': (239, 171, 93),
}


def get_color(cue):
    name, number = cue['id'].rsplit('-', 1)
    for color, ordinals in SPEAKERS.get(name, {}).items():
        if int(number) in ordinals:
            return color
    return 'white'


def crop_for(cue, width, height):
    left, top, right, bottom = cue['box']
    return (max(0, int(left) - 13), max(0, int(top) - 9),
            min(width, int(right) + 14), min(height, int(bottom) + 20))


def section(frame, box):
    x1, y1, x2, y2 = box
    return frame[y1:y2, x1:x2]


def fill_score(pixels, color):
    b, g, r = pixels.astype(np.int16).transpose(2, 0, 1)
    if color == 'white':
        return np.minimum(np.minimum(r, g), b)
    if color == 'green':
        return g - np.maximum(r, b)
    if color == 'teal':
        return np.minimum(g, b) - r
    if color == 'red':
        return r - np.maximum(g, b)
    if color == 'blue':
        return b - np.maximum(r, g)
    return np.minimum(r - b, 2 * (g - b))


def ellipse(width, height=None):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (width, height or width))


def native_frame(capture, number):
    capture.set(cv2.CAP_PROP_POS_FRAMES, number)
    ok, frame = capture.read()
    if not ok:
        raise ValueError(f'Unable to read original video frame {number}')
    return frame


def stencil(capture, cue, width, height):
    box = crop_for(cue, width, height)
    color = get_color(cue)
    first, last = cue['first_sample'], cue['last_sample']
    samples = np.linspace(first + (last - first) * .18, last - (last - first) * .18, 5)
    sample_frames = list(dict.fromkeys(round(i) for i in samples))
    score_stack, votes, raw_crops = [], [], []
    for position in sample_frames:
        pixels = section(native_frame(capture, position), box)
        raw_crops.append(pixels)
        score = fill_score(pixels, color)
        local_min = cv2.erode(score, ellipse(11))
        contrast = score - local_min
        if color == 'white':
            chosen = (score > 188) & (contrast > 80)
        else:
            chosen = (score > 27) & (contrast > 26)
        votes.append(chosen)
        score_stack.append(contrast)
    support = np.sum(votes, axis=0)
    strong = (support >= max(1, (len(sample_frames) + 1) // 2)).astype(np.uint8)
    # The OCR quadrilateral encloses the whole glyph row. Discard isolated
    # background grains while keeping dots and apostrophes inside that row.
    x, y, xr, yr = cue['box']
    strong[:max(0, round(y - box[1] + 4))] = 0
    strong[min(strong.shape[0], round(yr - box[1] - 4)):] = 0
    strong[:, :max(0, round(x - box[0] - 2))] = 0
    strong[:, min(strong.shape[1], round(xr - box[0] + 2)):] = 0
    _, labels, stats, _ = cv2.connectedComponentsWithStats(strong)
    ids = np.where((stats[1:, cv2.CC_STAT_AREA] >= 3) &
                   (stats[1:, cv2.CC_STAT_AREA] <= strong.size * .16))[0] + 1
    core = np.isin(labels, ids).astype(np.uint8)
    if core.sum() < 35:
        raise ValueError(f'Caption stencil too sparse for {cue["id"]}')
    # The source has a 4–5 px outline and a slightly lowered soft shadow.
    mask = cv2.dilate(core, ellipse(15, 17)) * 255
    shifted = np.zeros_like(mask)
    shifted[5:] = cv2.dilate(core, ellipse(15, 13))[:-5] * 255
    mask = np.maximum(mask, shifted)
    ring = (cv2.dilate(core, ellipse(13)) != 0) & (cv2.dilate(core, ellipse(5)) == 0)
    core_bool = core != 0
    strengths = [float(np.percentile(contrast[core_bool], 50)) for contrast in score_stack]
    scale = max(float(np.median(strengths)), 1)
    best = int(np.argmax(strengths))
    return {
        'box': box, 'color': color, 'sample': sample_frames[best], 'core': core_bool,
        'ring': ring, 'mask': mask, 'scale': scale, 'preview': raw_crops[best],
    }


def present(pixels, sample):
    score = fill_score(pixels, sample['color'])
    contrast = score - cv2.erode(score, ellipse(11))
    foreground = np.percentile(contrast[sample['core']], 52)
    surroundings = np.percentile(contrast[sample['ring']], 52) if sample['ring'].any() else 0
    return float((foreground - surroundings * .85) / sample['scale'])


def refine(capture, cue, sample, start_bound, end_bound):
    first, last = cue['first_sample'], cue['last_sample']
    values = {}
    for lower, upper in ((start_bound, first + 1), (last, end_bound)):
        if lower >= upper:
            continue
        capture.set(cv2.CAP_PROP_POS_FRAMES, lower)
        for frame_index in range(lower, upper):
            ok, frame = capture.read()
            if not ok:
                raise ValueError(f'Cannot verify timing at frame {frame_index}')
            values[frame_index] = present(section(frame, sample['box']), sample)
    before = [n for n in range(start_bound, first - 1)
              if min(values.get(n + k, -1) for k in range(3)) >= .17]
    after = [n for n in range(last + 2, end_bound)
             if min(values.get(n - k, -1) for k in range(3)) >= .17]
    start = min(before) if before else first
    end = max(after) + 1 if after else last + 1
    return start, end


def clean(pixels, mask):
    restored = cv2.inpaint(pixels, mask, 5, cv2.INPAINT_NS)
    # Restore grain from immediately above and below the text, never sampling the source glyph.
    height = mask.shape[0]
    rows, cols = np.where(mask)
    neighbor_rows = np.where(rows < height // 2, 1 + rows % 9, height - 2 - rows % 9)
    local = pixels.astype(np.float32)
    high = local - cv2.GaussianBlur(local, (0, 0), 1.5)
    weights = np.minimum(cv2.distanceTransform(mask, cv2.DIST_L2, 3)[rows, cols] / 6, 1)
    grain = high[neighbor_rows, cols]
    grain[mask[neighbor_rows, cols] != 0] = 0
    restored[rows, cols] = np.clip(restored[rows, cols] + grain * weights[:, None] * .72, 0, 255)
    return restored


def make_title(text, font_path, color, width):
    for size in range(49, 24, -1):
        font = ImageFont.truetype(str(font_path), size)
        font.set_variation_by_axes([560])
        bounds = font.getbbox(text, stroke_width=4)
        if bounds[2] - bounds[0] <= width * .88:
            break
    w, h = bounds[2] - bounds[0] + 6, bounds[3] - bounds[1] + 6
    layer = Image.new('RGBA', (w, h))
    ImageDraw.Draw(layer).text((3 - bounds[0], 3 - bounds[1]), text, font=font,
                               stroke_width=4, stroke_fill=(9, 9, 12, 250), fill=COLORS[color])
    array = np.array(layer)
    return cv2.cvtColor(array, cv2.COLOR_RGBA2BGRA)


def composite(frame, cue, sample, title, index):
    raw = section(frame, sample['box'])
    raw[:] = clean(raw, sample['mask'])
    h, w = title.shape[:2]
    left = (frame.shape[1] - w) // 2
    top = 931 - h // 2
    target = frame[top:top + h, left:left + w]
    fade = min(1, (index - cue['render_start'] + 1) / 6, (cue['render_end'] - index) / 6)
    alpha = title[:, :, 3:4].astype(np.float32) * (fade / 255)
    target[:] = (title[:, :, :3] * alpha + target * (1 - alpha) + .5).astype(np.uint8)


def patched_frame(frame, active, number):
    composite(frame, *active, number)
    return frame


def prepare(capture, cues, width, height, frame_count, refine_timing):
    for i, cue in enumerate(cues):
        sample = stencil(capture, cue, width, height)
        if refine_timing:
            low = max(0, cue['first_sample'] - 33, cues[i - 1]['last_sample'] + 1 if i else 0)
            high = min(frame_count, cue['last_sample'] + 34,
                       cues[i + 1]['first_sample'] if i + 1 < len(cues) else frame_count)
            start, end = refine(capture, cue, sample, low, high)
            if i and start < cues[i - 1]['render_end']:
                prior = cues[i - 1]
                boundary = (max(prior['last_sample'] + 1, start) + min(cue['first_sample'], prior['render_end'])) // 2
                prior['render_end'] = boundary
                start = boundary
        else:
            start, end = cue['start_frame'], cue['end_frame']
        cue.update(render_start=start, render_end=end)
        yield cue, sample


def qachecks(video, source, original, rewritten, stage, ffprobe, ffmpeg):
    def probe(path):
        if ffprobe is None:
            return probe_with_ffmpeg(path, ffmpeg)
        completed = subprocess.run([str(ffprobe), '-v', 'error', '-show_streams',
                                    '-show_format', '-of', 'json', str(path)],
                                   capture_output=True, text=True, check=True)
        return json.loads(completed.stdout)

    def audio_hash(path):
        result = subprocess.run([str(ffmpeg), '-v', 'error', '-i', str(path), '-map', '0:a',
                                 '-c', 'copy', '-f', 'streamhash', '-hash', 'sha256', '-'],
                                capture_output=True, text=True, check=True)
        return result.stdout.strip()

    before, after = probe(original), probe(rewritten)
    if [s['codec_type'] for s in before['streams']] != [s['codec_type'] for s in after['streams']]:
        raise ValueError(f'Stream layout changed in {video}')
    keys = ('codec_name', 'width', 'height', 'pix_fmt', 'r_frame_rate', 'nb_frames', 'color_space')
    if any(before['streams'][0].get(key) != after['streams'][0].get(key) for key in keys):
        raise ValueError(f'Video stream properties changed in {video}')
    duration = abs(float(before['format']['duration']) - float(after['format']['duration']))
    sound = audio_hash(original)
    if duration > .025 or sound != audio_hash(rewritten):
        raise ValueError(f'Video duration or original audio changed in {video}')
    with rewritten.open('rb') as file:
        output_hash = hashlib.file_digest(file, 'sha256').hexdigest()
    return {
        'file': video, 'source_sha256': source['source_sha256'],
        'output_sha256': output_hash,
        'duration_s': float(after['format']['duration']), 'audio_digest': sound,
        'video': {key: after['streams'][0].get(key) for key in keys}, 'cues': stage,
    }


def probe_with_ffmpeg(path, ffmpeg):
    result = subprocess.run([str(ffmpeg), '-hide_banner', '-i', str(path),
                             '-map', '0:v:0', '-c', 'copy', '-t', '0', '-f', 'null', '-'],
                            capture_output=True, text=True, encoding='utf-8', errors='replace', check=True)
    header = result.stderr.split('Output #0,', 1)[0]
    duration = re.search(r'Duration: (\d+):(\d+):(\d+(?:\.\d+)?)', header)
    video = re.search(r'Stream #0:\d+[^\n]*?: Video: (\w+)[^\n]*?\b(yuv420p)\b[^\n]*?\b(bt709)\b', header)
    types = re.findall(r'Stream #0:\d+[^\n]*?: (Video|Audio|Subtitle|Data):', header)
    if not duration or not video or types != ['Video', 'Audio']:
        raise ValueError(f'Unexpected media streams: {path}')
    capture = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    try:
        if not capture.isOpened():
            raise ValueError(f'Cannot verify decoded media: {path}')
        width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
        frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = capture.get(cv2.CAP_PROP_FPS)
    finally:
        capture.release()
    hours, minutes, seconds = map(float, duration.groups())
    codec, pixels, color = video.groups()
    return {'format': {'duration': hours * 3600 + minutes * 60 + seconds},
            'streams': [{'codec_type': 'video', 'codec_name': codec, 'width': width,
                         'height': height, 'pix_fmt': pixels, 'color_space': color,
                         'r_frame_rate': f'{fps:g}/1', 'nb_frames': str(frames)},
                        {'codec_type': 'audio'}]}


def encode(capture, source, destination, ffmpeg, width, height, fps, cues, frames,
           encoder_options=None, workers=1):
    if encoder_options is None:
        encoder_options = ['-c:v', 'h264_nvenc', '-preset', 'p5', '-rc', 'vbr',
                           '-cq', '17', '-b:v', '0']
    cmd = [
        str(ffmpeg), '-hide_banner', '-v', 'error', '-n',
        '-f', 'rawvideo', '-pixel_format', 'bgr24', '-video_size', f'{width}x{height}',
        '-framerate', str(fps), '-i', '-', '-i', str(source), '-map', '0:v:0', '-map', '1:a:0',
        '-vf', 'scale=out_color_matrix=bt709,format=yuv420p', *encoder_options,
        '-profile:v', 'high',
        '-colorspace', 'bt709', '-color_trc', 'bt709', '-color_primaries', 'bt709', '-color_range', 'tv',
        '-c:a', 'copy', '-movflags', '+faststart', str(destination),
    ]
    encoder = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cue_iter = iter(cues)
    active = next(cue_iter, None)
    pool = ThreadPoolExecutor(max_workers=workers) if workers > 1 else None
    pending = deque()

    def flush_one():
        frame, job = pending.popleft()
        encoder.stdin.write(memoryview(job.result() if job is not None else frame))

    try:
        capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
        for number in range(frames):
            ok, frame = capture.read()
            if not ok:
                raise ValueError(f'Unexpected end of video at {number}/{frames}')
            while active and number >= active[0]['render_end']:
                active = next(cue_iter, None)
            if active and active[0]['render_start'] <= number:
                if pool is not None:
                    pending.append((None, pool.submit(patched_frame, frame, active, number)))
                else:
                    composite(frame, *active, number)
                    pending.append((frame, None))
            else:
                pending.append((frame, None))
            if len(pending) >= workers + 1:
                flush_one()
        while pending:
            flush_one()
        encoder.stdin.close()
        if encoder.wait():
            raise ValueError('FFmpeg encoding failed')
    except BaseException:
        encoder.kill()
        encoder.wait()
        raise
    finally:
        if pool is not None:
            pool.shutdown(cancel_futures=True)


def build(args):
    mapping = json.loads(args.mapping.read_text(encoding='utf-8-sig'))
    if args.translation:
        validation = json.loads(args.validation.read_text(encoding='utf-8-sig'))
        actual = hashlib.sha256(args.translation.read_bytes()).hexdigest()
        if (validation['status'] != 'passed' or validation['semantic_review'] != 'full'
                or validation['translation_sha256'] != actual
                or validation['source_sha256'] != mapping['source_csv_sha256']):
            raise ValueError('Expected a formal translation bound to these subtitles')
        with args.translation.open(encoding='utf-8-sig', newline='') as stream:
            lines = [record[0] for record in csv.reader(stream) if record]
        if len(lines) != mapping['records']:
            raise ValueError('Caption count does not match')
    else:
        lines = None
    args.out.mkdir(parents=True, exist_ok=False)
    for name, video in mapping['videos'].items():
        if not video['cues'] or (args.only and name not in args.only):
            continue
        info, cues = video['info'], video['cues']
        original = args.movies / name
        with original.open('rb') as source_file:
            if hashlib.file_digest(source_file, 'sha256').hexdigest() != info['source_sha256']:
                raise ValueError(f'Source video changed: {original}')
        capture = cv2.VideoCapture(str(original), cv2.CAP_FFMPEG)
        if not capture.isOpened():
            raise ValueError(f'Cannot decode {original}')
        assembled = []
        previews = args.out / original.stem
        previews.mkdir()
        try:
            for cue, sample in prepare(capture, cues, info['width'], info['height'],
                                       info['frames'], not args.coarse):
                title = make_title(lines[cue['csv_row'] - 1], args.font, sample['color'], info['width']) if lines else None
                raw = sample.pop('preview')
                restored = clean(raw, sample['mask'])
                if title is not None:
                    preview = native_frame(capture, sample['sample'])
                    composite(preview, cue, sample, title, sample['sample'])
                    restored = section(preview, sample['box'])
                pair = np.vstack((raw, restored, cv2.cvtColor(sample['mask'], cv2.COLOR_GRAY2BGR)))
                cv2.imwrite(str(previews / (cue['id'] + '.jpg')), pair, [cv2.IMWRITE_JPEG_QUALITY, 95])
                assembled.append((cue, sample, title))
            stage = [{
                **{key: cue[key] for key in ('id', 'csv_row', 'render_start', 'render_end')},
                'color': sample['color'], 'preview_frame': sample['sample'],
                'mask_pixels': int(np.count_nonzero(sample['mask'])),
            } for cue, sample, _ in assembled]
            report = previews / 'stencils.json'
            report.write_text(json.dumps(stage, indent=2), encoding='utf-8')
            if args.encode:
                target = args.out / name
                encode(capture, original, target, args.ffmpeg, info['width'], info['height'],
                       info['fps'], assembled, info['frames'])
                receipt = qachecks(name, info, original, target, stage, args.ffprobe, args.ffmpeg)
                (previews / 'verified.json').write_text(json.dumps(receipt, indent=2), encoding='utf-8')
            print(f'{name}: {len(stage)} captions', flush=True)
        finally:
            capture.release()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('mapping', 'movies', 'out'):
        parser.add_argument('--' + option, required=True, type=Path)
    for option in ('translation', 'validation', 'font', 'ffmpeg', 'ffprobe'):
        parser.add_argument('--' + option, type=Path)
    parser.add_argument('--only', nargs='+')
    parser.add_argument('--encode', action='store_true')
    parser.add_argument('--coarse', action='store_true', help='Probe using the sampled time grid')
    options = parser.parse_args()
    if options.translation and (not options.validation or not options.font):
        parser.error('--translation also requires --validation and --font')
    if options.encode and not all((options.translation, options.ffmpeg, options.ffprobe)):
        parser.error('--encode requires verified translations and both FFmpeg tools')
    cv2.setNumThreads(2)
    build(options)
