"""Author color and geometry masks for the project's identified texture defects."""

import argparse
import hashlib
import json
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image


TITLES = {
    93: (91, 153, 52), 100: (11, 174, 149), 108: (97, 153, 83),
    113: (166, 86, 59), 130: (10, 142, 185), 138: (223, 155, 35),
    152: (27, 188, 143), 161: (18, 149, 199), 174: (121, 50, 159),
    178: (230, 77, 129), 189: (204, 33, 36), 195: (191, 29, 27),
    204: (170, 23, 26), 208: (20, 111, 55), 214: (93, 145, 69),
    222: (67, 69, 73), 227: (68, 83, 133), 230: (92, 126, 28),
    235: (117, 161, 28), 242: (34, 151, 169),
}
HEADING_PAGES = {72, 73, 74, 75, 77, 79, 81, 83, 86, 87,
                 89, 91, 93, 94, 95, 97, 98, 99, 100, 103}


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def rectangular(entry, width, height):
    x1, y1, x2, y2 = entry['box']
    return max(0, math.floor(x1)), max(0, math.floor(y1)), min(width, math.ceil(x2)), min(height, math.ceil(y2))


def spread(pixels, radius):
    return cv2.dilate(pixels.astype(np.uint8), cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))) != 0


def pack_mask(path, geometry, masks):
    arr = np.zeros(geometry, np.uint8)
    for (x1, y1, x2, y2), mask in masks:
        arr[y1:y2, x1:x2] |= mask.astype(np.uint8) * 255
    Image.fromarray(arr).save(path, optimize=True)
    return {'erase_mask': str(path.resolve()), 'erase_mask_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def categorize(number, row, box):
    x1, y1, x2, y2 = box
    if row in TITLES and number in HEADING_PAGES and y1 < 110:
        return 'heading'
    if row in (96, 103, 241):
        return 'pill'
    if row in (172, 173, 183, 184, 206, 248) or (number == 104 and row in (100, 108, 130)):
        return 'annotation'
    return 'paper' if len(range(x1, x2)) >= 220 and y2 - y1 >= 45 else 'note'


def gallery_style(number, row, box, pixels, kind):
    rgb = pixels.astype(np.int16)
    red, green, blue = rgb.transpose(2, 0, 1)
    luminance = (red * 3 + green * 6 + blue) / 10
    brush = ((rgb.max(axis=2) - rgb.min(axis=2)) > 45)
    cleanup = {'clear_transparent_bg': False, 'erase_outline': False, 'erase_padding': 0,
               'inpaint': 'grain', 'inpaint_margin': 24}
    draw = {'text_rgba': [32, 31, 26, 255], 'font_weight': 470, 'align': 'left', 'angle': 0,
            'halo': {'alpha': 0}, 'texture_strength': .22, 'stroke_width': 0, 'line_spacing': 1.02}
    if kind == 'heading':
        pale_outline = (rgb.min(axis=2) >= 235) & ((rgb.max(axis=2) - rgb.min(axis=2)) < 22)
        dense_ink = (luminance < 162) | brush
        mask = spread(dense_ink | pale_outline, 3)
        draw.update(text_rgba=[*TITLES[row], 255], font_weight=860, stroke_width=3,
                    stroke_rgba=[255, 253, 245, 255], max_font_size=105, align='left')
    elif kind == 'pill':
        green_paint = (green - red > 8) & (green - blue > 12) & (red < 195)
        # The pills' shapes are art. Restrict the mask to their bright internal lettering.
        paper = (red > 207) & (green > 210) & (blue > 188)
        near_color = spread(green_paint, 5)
        mask = spread(paper & near_color, 1)
        if row == 241:
            neighbors = green_paint & (green > 120) & (green < 200)
        else:
            neighbors = green_paint & (green > 100) & (green < 194)
        if neighbors.any():
            cleanup.update(inpaint='flat', flat_rgba=[int(x) for x in np.median(rgb[neighbors], axis=0)])
        draw.update(text_rgba=[255, 254, 244, 255], align='center', font_weight=650,
                    angle=5 if row == 241 else 0, max_font_size=43 if row == 241 else 25)
    elif kind == 'annotation':
        mask = spread((luminance < 170) | brush, 2)
        swatches = rgb[brush & (luminance < 226)]
        if len(swatches):
            color = [int(x) for x in np.median(swatches, axis=0)]
            draw.update(text_rgba=[*color, 255])
        draw.update(font_weight=550, align='center')
    else:
        mask = spread(luminance < (174 if kind == 'paper' else 161), 2)
        if kind == 'note':
            draw.update(font_weight=480, align='center')
        else:
            draw.update(max_font_size=27)
    return mask, cleanup, draw


def retouch_style(number, row, box, pixels):
    rgb = pixels.astype(np.int16)
    red, green, blue = rgb.transpose(2, 0, 1)
    light = (red * 3 + green * 6 + blue) / 10
    range_ = rgb.max(axis=2) - rgb.min(axis=2)
    cleanup = dict(clear_transparent_bg=False, erase_outline=False, erase_padding=0,
                   inpaint='grain', inpaint_margin=30)
    draw = dict(align='center', angle=0, halo={'alpha': 0}, stroke_width=0, font_weight=650)
    if number in (1, 106, 108):
        white = (rgb.min(axis=2) > 190) & (range_ < 45)
        mask = spread(white, 16 if number in (1, 106) else 7)
        draw.update(text_rgba=[255, 253, 247, 255], font_weight=850,
                    angle=13 if number == 108 else 0, blend='normal')
        if number == 1:
            draw.update(max_font_size=380 if row == 2 else 100)
        if number == 106:
            draw.update(line_spacing=.92, max_font_size=105)
    elif number in (25, 26) and row in (60, 62):
        dark = light < 130
        blue_text = (blue - red > 20) & (blue - green > 8)
        red_text = (red - green > 38) & (red - blue > 27)
        mask = spread(dark | blue_text | red_text, 3)
        draw.update(align='left', text_rgba=[32, 28, 22, 255], font_weight=550, max_font_size=55)
    elif number in (25, 26):
        mask = spread((rgb.min(axis=2) > 163) & (range_ < 52), 3)
        draw.update(text_rgba=[255, 255, 251, 255], max_font_size=54)
    elif number in (27, 28, 29):
        accent = (range_ > 55) & (light > 65)
        white = (rgb.min(axis=2) > 239) & (range_ < 14)
        mask = spread(accent | white, 4)
        draw.update(text_rgba={27: [175, 41, 37, 255], 28: [40, 130, 188, 255],
                               29: [252, 252, 244, 255]}[number], stroke_width=4,
                    stroke_rgba=[30, 151, 62, 255] if number == 29 else [255, 254, 247, 255])
    elif number == 48:
        cleanup.update(clear_transparent_bg=True)
        draw.update(align='left')
        mask = None
    elif number == 22:
        mask = spread(light < 123, 2)
        if row == 58:
            # The preserved percentage belongs to a different row above the caption.
            yy, xx = np.indices(mask.shape)
            mask &= yy >= np.maximum(0, (xx - 16) * .24)
        draw.update(text_rgba=[53, 48, 37, 245], angle=-14, font_weight=570)
    elif number == 23:
        mask = spread((blue - green > 86) | (red - green > 24) | (green - red > 24), 2)
        draw.update(text_rgba=[128, 128, 254, 255], angle=-14, stroke_width=1,
                    stroke_rgba=[113, 140, 254, 255], shadow={'offset': [1, 1], 'rgba': [149, 112, 255, 185]})
    elif number == 24:
        mask = spread(green < np.percentile(green, 53) - 12, 1)
        draw.update(text_rgba=[250, 56, 7, 255], angle=-14)
    else:
        return None
    return mask, cleanup, draw


def build(snapshot_path, index_path, manifest_path, out):
    out.mkdir(parents=True, exist_ok=False)
    snapshot, index, manifest = map(load_json, (snapshot_path, index_path, manifest_path))
    by_id = {row['image_id']: row for row in snapshot['images']}
    input_entries = {}
    for entry in manifest['entries']:
        input_entries.setdefault(entry['image_id'], []).append(entry)
    clean_styles, draw_styles = {}, {}
    included = {1, 22, 23, 24, 25, 26, 27, 28, 29, 48, 106, 108, 101, 102, 104}
    included.update(range(72, 106))
    included.difference_update({82, 90, 96, 105})
    for item in index:
        key, number = item['image_id'], item['number']
        if number not in included:
            continue
        with Image.open(by_id[key]['source']) as source:
            orig = np.asarray(source.convert('RGB'))
        height, width = orig.shape[:2]
        rows = {}
        for entry in input_entries[key]:
            row = entry['csv_row']
            if number == 48 and row == 86:
                entry['original_box'] = entry['box']
                entry['box'] = [*entry['box'][:3], entry['box'][3] + 10]
            box = rectangular(entry, width, height)
            x1, y1, x2, y2 = box
            pixels = orig[y1:y2, x1:x2]
            if 72 <= number <= 105:
                kind = categorize(number, row, box)
                mask, cleanup, draw = gallery_style(number, row, box, pixels, kind)
            else:
                mask, cleanup, draw = retouch_style(number, row, box, pixels)
            state = rows.setdefault(row, {'mask': [], 'cleanup': cleanup, 'draw': draw})
            if mask is not None:
                state['mask'].append((box, mask))
        for row, data in rows.items():
            if data['mask']:
                data['cleanup'].update(pack_mask(out / f'{number:03}-{row}.png', (height, width), data['mask']))
        clean_styles[key] = {'rows': {str(n): v['cleanup'] for n, v in rows.items()}}
        draw_styles[key] = {'rows': {str(n): v['draw'] for n, v in rows.items()}}
    manifest['entries'] = [entry for key in clean_styles for entry in input_entries[key]]
    for name, data in [('IMAGE_PATCH_MANIFEST', manifest), ('cleanup-styles', clean_styles), ('draw-styles', draw_styles)]:
        (out / f'{name}.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{len(clean_styles)} images with authored masks')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('snapshot', 'index', 'manifest', 'out'):
        parser.add_argument('--' + option, required=True, type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(2)
    build(args.snapshot, args.index, args.manifest, args.out)
