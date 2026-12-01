"""Render numbered source and patch crops from a staged texture QA snapshot."""

import argparse
import json
from math import ceil, floor
from pathlib import Path

from PIL import Image, ImageDraw


def load_view(path, boxes, width, height):
    with Image.open(path) as source:
        source = source.convert('RGBA')
    box = (max(0, floor(min(v[0] for v in boxes)) - 24),
           max(0, floor(min(v[1] for v in boxes)) - 24),
           min(source.width, ceil(max(v[2] for v in boxes)) + 24),
           min(source.height, ceil(max(v[3] for v in boxes)) + 24))
    source = source.crop(box)
    source.thumbnail((width, height), Image.Resampling.LANCZOS)
    return source


def make(snapshot_path, out):
    snapshot = json.loads(snapshot_path.read_text(encoding='utf-8'))
    entries = sorted(snapshot['images'], key=lambda item: (
        item['entries'][0]['sources'][0]['path'].casefold(), item['image_id']))
    out.mkdir(parents=True, exist_ok=False)
    index = []
    cell_width, cell_height, page_size = 570, 288, 5
    for offset in range(0, len(entries), page_size):
        chosen = entries[offset:offset + page_size]
        panel = Image.new('RGB', (2 * cell_width, cell_height * len(chosen)), (83, 84, 91))
        draw = ImageDraw.Draw(panel)
        for line, item in enumerate(chosen):
            number = offset + line + 1
            name = item['entries'][0]['sources'][0]['path']
            y = line * cell_height
            draw.rectangle((0, y, 2 * cell_width, y + 23), fill=(25, 26, 31))
            draw.text((9, y + 4), f'{number:03d} {name[-120:]}', fill='white')
            boxes = [entry['box'] for entry in item['entries']]
            for side, key in enumerate(('source', 'target')):
                view = load_view(item[key], boxes, cell_width - 12, cell_height - 29)
                left = side * cell_width + (cell_width - view.width) // 2
                panel.paste(view, (left, y + 25), view.getchannel('A'))
            draw.line((cell_width, y + 24, cell_width, y + cell_height), fill=(44, 44, 48))
            index.append({'number': number, 'image_id': item['image_id'], 'name': name})
        panel.save(out / f'{offset // page_size + 1:02d}.jpg', quality=92, subsampling=0)
    (out / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    make(args.snapshot, args.out)
