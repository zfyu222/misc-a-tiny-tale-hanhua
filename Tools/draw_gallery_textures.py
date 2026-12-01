"""Typeset long paper captions with flush-left wrapped lines in the staged renderer."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw


def render_paragraph(text, font_path, width, height, maximum, weight, spacing):
    size_limit = min(33, max(25, maximum))
    for size in range(size_limit, 7, -1):
        font = image_style.load_font(font_path, size * 3, weight)
        wrap_width = (width - 4) * 3
        lines = []
        for paragraph in text.split('\n'):
            line = ''
            for char in paragraph:
                if line and font.getlength(line + char) > wrap_width:
                    if char not in image_style.NO_LINE_START:
                        lines.append(line)
                        line = ''
                    elif len(line) > 1:
                        lines.append(line[:-1])
                        line = line[-1]
                line += char
            lines.append(line)
        canvas = Image.new('L', (width * 3, height * 3))
        draw = ImageDraw.Draw(canvas)
        step = round(size * 3 * spacing * 1.17)
        boxes = [draw.textbbox((0, i * step), line, font=font) for i, line in enumerate(lines)]
        x1, y1 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x2, y2 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        if x2 - x1 > width * 3 - 3 or y2 - y1 > height * 3 - 3:
            continue
        for i, line in enumerate(lines):
            draw.text((1 - x1, 1 + i * step - y1), line, font=font, fill=255)
        trimmed = canvas.crop((0, 0, (x2 - x1 + 3) // 3 * 3, (y2 - y1 + 3) // 3 * 3))
        mask = np.asarray(trimmed.resize((trimmed.width // 3, trimmed.height // 3),
                                         resample=Image.Resampling.LANCZOS), dtype=np.float32) / 255
        return size, lines, (mask, mask)
    return None


def generate(clean, qa, font, out, styles_path, ids):
    data = json.loads((clean / 'IMAGE_PATCH_MANIFEST.json').read_text(encoding='utf-8'))
    paragraphs = {
        entry['text'] for entry in data['entries']
        if '/ProgressRewards/' in entry['sources'][0]['path'] and len(entry['text']) >= 32
    }
    regular = image_style.fit_text

    def fit(text, path, width, height, maximum, weight, tracking, spacing,
            italic, angle, stroke, min_size=6, arc=None):
        if text in paragraphs and not (angle or stroke or italic or arc):
            custom = render_paragraph(text, path, width, height, maximum, weight, spacing)
            if custom:
                return custom
        return regular(text, path, width, height, maximum, weight, tracking, spacing,
                       italic, angle, stroke, min_size, arc)

    image_style.fit_text = fit
    try:
        return staged_patch.draw(clean, qa, font, out, ids, styles_path)
    finally:
        image_style.fit_text = regular


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for option in ('clean', 'qa', 'font', 'out', 'styles'):
        cli.add_argument('--' + option, required=True, type=Path)
    cli.add_argument('--ids', required=True, nargs='+')
    args = cli.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[3] / 'Tools/image_text'))
    import staged_patch
    import image_style
    print(generate(args.clean, args.qa, args.font, args.out, args.styles, args.ids))
