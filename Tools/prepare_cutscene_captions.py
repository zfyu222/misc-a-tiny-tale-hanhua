"""Cluster repeated caption observations into timed candidates and contact sheets."""

import argparse
from collections import Counter
from difflib import SequenceMatcher
import json
from pathlib import Path
import re

from PIL import Image, ImageDraw


def caption(sample, width, height):
    matches = []
    for region in sample['regions']:
        left, top, right, bottom = region['box']
        center = (left + right) / 2
        text = region['text'].strip()
        if (region['recognition_score'] >= 0.58 and re.search(r'[A-Za-z]', text)
                and 0.825 * height <= top <= 0.865 * height
                and 0.87 * height <= bottom <= 0.914 * height
                and abs(center - width / 2) <= width * 0.077):
            matches.append(dict(sample, text=text, box=region['box'],
                                score=region['recognition_score']))
    return max(matches, key=lambda match: match['score'], default=None)


def key(text):
    return re.sub(r'[^A-Za-z0-9]', '', text).lower()


def same_caption(first, second):
    first, second = key(first), key(second)
    return first == second or (min(len(first), len(second)) >= 10 and
                               SequenceMatcher(None, first, second, autojunk=False).ratio() >= 0.88)


def segments(samples, info):
    step, fps = info['step'], info['fps']
    groups = []
    for sample in samples:
        current = caption(sample, info['width'], info['height'])
        if current is None:
            continue
        last = groups[-1] if groups else []
        if (last and current['frame'] - last[-1]['frame'] <= 2 * step and
                same_caption(last[0]['text'], current['text'])):
            last.append(current)
        else:
            groups.append([current])

    cues = []
    for i, group in enumerate(groups):
        variants = Counter(x['text'] for x in group)
        evidence = max(group, key=lambda x: (variants[x['text']], x['score']))
        first, last = group[0]['frame'], group[-1]['frame']
        start = max(0, first - step // 2)
        end = min(info['frames'], last + (step + 1) // 2)
        if cues:
            start = max(start, cues[-1]['end_frame'])
        cues.append(dict(id=f"{Path(info['file']).stem}-{i + 1:03d}", file=info['file'],
                         first_sample=first, last_sample=last, start_frame=start, end_frame=end,
                         fps=fps, text=evidence['text'], readings=dict(variants),
                         evidence=evidence['evidence'], evidence_frame=evidence['frame'],
                         box=[round(n, 2) for n in evidence['box']], occurrences=len(group)))
    return cues


def contact_sheets(source, destination, info, cues):
    for index in range(0, len(cues), 10):
        section = cues[index:index + 10]
        panel = Image.new('RGB', (1120, len(section) * 100), '#242424')
        draw = ImageDraw.Draw(panel)
        y_offset = info['crop'][1]
        for row, cue in enumerate(section):
            top = row * 100
            draw.text((10, top + 3),
                      f"{cue['id']}  {cue['start_frame']/cue['fps']:.2f}s  samples={cue['occurrences']}",
                      fill='white')
            with Image.open(source / cue['evidence']) as image:
                content = image.crop((0, max(0, int(cue['box'][1]) - y_offset - 15),
                                      image.width, int(cue['box'][3]) - y_offset + 15))
                content.thumbnail((1095, 81))
                panel.paste(content, ((1120 - content.width) // 2, top + 16))
        panel.save(destination / f"{source.name}-{index // 10 + 1:02d}.jpg", quality=90)


def prepare(source, output):
    output.mkdir(parents=True)
    manifest = {}
    for report in sorted(source.glob('*/summary.json')):
        info = json.loads(report.read_text(encoding='utf-8'))
        with (report.parent / 'samples.jsonl').open(encoding='utf-8') as stream:
            samples = [json.loads(line) for line in stream]
        if len(samples) != info['samples']:
            raise ValueError(f'Incomplete evidence for {info["file"]}')
        cues = segments(samples, info)
        contact_sheets(report.parent, output, info, cues)
        manifest[info['file']] = dict(info=info, cues=cues)
        print(f"{info['file']}: {len(cues)} candidates")
    if not manifest:
        raise ValueError('No completed caption scans')
    (output / 'candidates.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                                            encoding='utf-8')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--scan', required=True, type=Path)
    cli.add_argument('--out', required=True, type=Path)
    args = cli.parse_args()
    prepare(args.scan, args.out)
