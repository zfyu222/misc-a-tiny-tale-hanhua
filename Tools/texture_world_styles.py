"""Prepare UV-aware cleanup and paint styles for local signs, props and badges."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from texture_retouch_styles import load_json, pack_mask, rectangular, spread


def polygon(shape, points):
    height, width = shape
    scale = np.array([width - 1, height - 1]) / 100
    xy = np.rint(np.array(points) * scale).astype(np.int32)
    mask = np.zeros(shape, np.uint8)
    cv2.fillPoly(mask, [xy], 1)
    return mask != 0


def rect(shape, x1, y1, x2, y2):
    return polygon(shape, [(x1, y1), (x2, y1), (x2, y2), (x1, y2)])


def ink_components(mask, test):
    count, labels, stats, center = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    height, width = mask.shape
    keep = [label for label in range(1, count)
            if stats[label, cv2.CC_STAT_AREA] > 2
            and test(stats[label] / [width, height, width, height, 1],
                     center[label] / [width, height])]
    return np.isin(labels, keep)


def logo_masks(number, row, box, light, red, green, blue):
    shape = light.shape
    white, dark = light > (100 if number == 16 else 140), light < 98
    right = [(49, 62), (64, 51), (95, 49), (98, 76), (91, 88), (53, 90)]
    if number in (14, 16, 109):
        if number == 109:
            left = [(9, 51), (49, 8), (51, 43), (46, 55), (13, 80), (10, 72)]
        else:
            left = [(9, 56), (49, 26), (55, 56), (46, 66), (14, 85), (8, 78)]
        main = polygon(shape, left) & white
        isolated = ink_components(dark, lambda s, c: s[0] >= .47 and s[1] >= .37 and
                                  c[1] > .53 and c[0] > .52)
        return spread(main | isolated, 4 if number in (14, 109) else 3)
    if number == 15:
        left = [(6, 13), (17, 16), (60, 31), (54, 49), (5, 32)]
        right = [(32, 47), (58, 48), (84, 79), (73, 94), (43, 77), (25, 60)]
        return spread((polygon(shape, left) & white) | (polygon(shape, right) & dark), 2)
    if number == 19:
        left = [(9, 79), (37, 35), (50, 45), (24, 90)]
        right = [(44, 50), (77, 21), (92, 36), (88, 70), (49, 85)]
        return spread((polygon(shape, left) & white) | (polygon(shape, right) & dark), 3)
    if number == 20:
        left = [(10, 43), (19, 17), (54, 37), (43, 71), (22, 88)]
        right = [(33, 72), (55, 44), (68, 31), (81, 45), (79, 62), (68, 79), (42, 91)]
        pale = light > cv2.GaussianBlur(light.astype(np.float32), (0, 0), 7) + 1.4
        return spread((polygon(shape, left) | polygon(shape, right)) & pale, 2)
    if number == 21:
        if box[0] > 700:
            left, right = ([(15, 43), (56, 42), (58, 84), (36, 94), (14, 81)],
                           [(46, 28), (58, 8), (94, 11), (97, 35), (81, 60), (51, 55)])
            ink = np.abs(light - cv2.GaussianBlur(light.astype(np.float32), (0, 0), 7)) > 1.2
        else:
            left, right = ([(48, 56), (66, 15), (78, 8), (92, 12), (85, 35), (64, 70)],
                           [(8, 62), (24, 43), (40, 35), (47, 43), (51, 65), (17, 83)])
            ink = light > cv2.GaussianBlur(light.astype(np.float32), (0, 0), 7) + 2.5
        return spread((polygon(shape, left) | polygon(shape, right)) & ink, 2)
    if row == 50:
        tracked = polygon(shape, [(6, 46), (92, 10), (91, 57), (9, 83)])
    elif row == 51:
        tracked = polygon(shape, [(16, 40), (38, 22), (82, 34), (92, 53), (86, 83), (34, 66)])
    elif box[0] < 600:
        tracked = (polygon(shape, [(8, 43), (80, 11), (79, 42), (9, 68)])
                   | polygon(shape, [(45, 70), (91, 65), (94, 89), (47, 92)]))
    else:
        tracked = polygon(shape, [(14, 50), (73, 18), (84, 25), (76, 59), (52, 89), (39, 89)])
    if number == 12:
        soft = cv2.GaussianBlur(light.astype(np.float32), (0, 0), 7)
        ink = (light > soft + 3) & (light > 52)
    elif row == 49 and box[0] < 600:
        ink = (red > 130) & (blue < 86)
    else:
        ink = (green > 66) & (blue < 55)
    return spread(tracked & ink, 2) & spread(tracked, 1)


def style(number, row, box, pixels):
    red, green, blue = pixels.astype(np.int16).transpose(2, 0, 1)
    light = (red * 3.0 + green * 5.9 + blue * 1.1) / 10
    smooth = cv2.GaussianBlur(light.astype(np.float32), (0, 0), 3)
    shape = light.shape
    cleanup = dict(clear_transparent_bg=False, erase_outline=False, erase_padding=0,
                   inpaint='grain', inpaint_margin=28)
    draw = dict(angle=0, align='center', halo={'alpha': 0}, stroke_width=0, font_weight=650,
                text_rgba=[236, 232, 216, 255], texture_strength=.45)
    if number in (12, 13, 14, 15, 16, 19, 20, 21, 109):
        mask = logo_masks(number, row, box, light, red, green, blue)
        angle = {14: -23, 15: 24, 16: -23, 19: -56, 20: 55, 109: -25}.get(number)
        if number == 21:
            angle = -92 if box[0] > 700 else 123
        if number in (12, 13):
            angle = 180 if row == 51 else -19 if box[0] < 1100 else 60
        draw.update(angle=angle, max_font_size={109: 89, 14: 54, 15: 12, 16: 32, 19: 34,
                                               20: 54, 21: 66}.get(number, 86), font_weight=850)
        if number in (14, 15, 16, 19, 109):
            draw.update(text_rgba=[249, 247, 238, 255], stroke_width=1, stroke_rgba=[19, 18, 18, 255])
        if number in (14, 16, 19, 21, 109):
            cleanup.update(inpaint='lama', inpaint_margin=42)
        if number == 13:
            draw.update(text_rgba=[21, 111, 23, 255] if box[0] > 600 else [245, 98, 24, 255])
        if number == 20:
            draw.update(text_rgba=[174, 134, 108, 186])
        if number == 21:
            draw.update(text_rgba=[147, 122, 88, 205] if box[0] > 700 else [181, 165, 140, 150])
    elif number == 1:
        core = (np.minimum(np.minimum(red, green), blue) > 184) & (np.abs(red - green) < 34)
        if row == 2:
            # The original period is a nut pictogram, which remains part of the badge.
            eligible = rect(shape, 0, 0, 89, 100)
            draw.update(font_weight=900, max_font_size=392, align='center')
        else:
            eligible = (rect(shape, 0, 1, 11, 96) | rect(shape, 18, 19, 43, 88)
                        | rect(shape, 44, 17, 54, 90) | rect(shape, 58, 1, 99, 97))
            draw.update(font_weight=850, max_font_size=121)
        mask = spread(core & eligible, 33 if row == 2 else 16) & spread(eligible, 2)
        cleanup.update(inpaint='lama', inpaint_margin=85)
        draw.update(text_rgba=[255, 255, 248, 255], blend='normal')
    elif number == 3:
        zone = polygon(shape, [(5, 0), (25, 0), (87, 87), (84, 100), (45, 67)])
        mask = spread(zone & ((np.abs(red - green) > 12) | (red < 117) | (green > 144)), 2) & zone
        cleanup.update(inpaint='flat', flat_rgba=[128, 128, 255])
        draw.update(angle=67, text_rgba=[131, 124, 255, 250], stroke_width=1,
                    stroke_rgba=[112, 145, 255, 255], shadow={'offset': [1, 1], 'rgba': [145, 112, 255, 190]})
    elif number == 4:
        zone = rect(shape, 2, 22, 97, 76)
        mask = spread((light > smooth + .8) & zone, 2) & zone
        draw.update(angle=180, text_rgba=[160, 155, 122, 154], font_weight=520)
    elif number == 5:
        zone = rect(shape, 0, 4, 100, 92)
        broad = cv2.GaussianBlur(light.astype(np.float32), (0, 0), 9)
        mask = spread((light < broad - 1.8) & (red - green < 27) & zone, 4) & zone
        cleanup.update(inpaint='lama', inpaint_margin=37)
        draw.update(text_rgba=[88, 83, 72, 171], font_weight=680, angle=-7 if row == 29 else -9)
    elif number == 6:
        if row in (33, 34):
            zone = rect(shape, 7, 7, 92, 90)
            mask = spread((light < smooth - 2.5) & zone, 2) & zone
            draw.update(text_rgba=[95, 97, 74, 220], max_font_size=28, angle=-90)
        else:
            zone = (polygon(shape, [(25, 0), (61, 0), (100, 100), (58, 100)])
                    if row == 35 else rect(shape, 2, 0, 98, 100))
            if row == 35:
                ink = (green > red - 44) & (green > 95) & (blue > 47)
            else:
                ink = (light > smooth + 2.5) & (light > 129)
            mask = spread(ink & zone, 3) & spread(zone, 2)
            cleanup.update(inpaint='lama', inpaint_margin=23)
            draw.update(angle=-90, text_rgba=[231, 233, 200, 233],
                        max_font_size={32: 44, 35: 64, 36: 24}[row])
            if row == 35:
                draw.update(stroke_width=1, stroke_rgba=[101, 134, 89, 220])
    elif number in (7, 8):
        if number == 7:
            ink = (red - blue > 13) & (red > 66) & (light < 124)
            draw.update(text_rgba=[144, 70, 52, 195])
        else:
            ink = (green < cv2.GaussianBlur(green.astype(np.float32), (0, 0), 10) - 8)
            draw.update(text_rgba=[249, 113, 11, 255])
        mask = spread(ink & rect(shape, 7, 3, 96, 97), 2)
        draw.update(angle=-90)
    elif number == 9:
        zone = rect(shape, 4, 3, 97, 96)
        low_pass = cv2.GaussianBlur(light.astype(np.float32), (0, 0), 7)
        mask = spread((light > low_pass + .7) & zone, 3) & zone
        cleanup.update(inpaint='lama', inpaint_margin=32)
        draw.update(angle=90 if row == 257 else 0, text_rgba=[175, 152, 111, 178])
    elif number == 10:
        zone = rect(shape, 1, 8, 99, 88)
        ink = (light < smooth - 1.4) & zone
        mask = spread(ink, 1) & zone
        draw.update(text_rgba=[51, 47, 39, 220], font_weight=600, align='left')
    elif number in (22, 23, 24):
        zone = (polygon(shape, [(13, 5), (94, 36), (93, 100), (8, 60)])
                if row == 56 else polygon(shape, [(9, 0), (86, 36), (86, 67), (7, 34)]))
        if number == 22:
            ink = light < 149
            draw.update(text_rgba=[58, 52, 36, 250])
        elif number == 23:
            ink = (np.abs(red - green) > 6) | (np.abs(green - 127) > 9)
            draw.update(text_rgba=[128, 128, 255, 255], stroke_width=1,
                        stroke_rgba=[113, 141, 255, 255],
                        shadow={'offset': [1, 1], 'rgba': [143, 112, 255, 200]})
        else:
            ink = green < cv2.GaussianBlur(green.astype(np.float32), (0, 0), 9) - 6
            draw.update(text_rgba=[253, 58, 4, 255])
        mask = spread(ink & zone, 2) & spread(zone, 1)
        draw.update(angle=14, font_weight=530)
    elif number == 29:
        if row == 65:
            zone = rect(shape, 0, 0, 100, 79) | rect(shape, 74, 71, 86, 96)
        else:
            zone = rect(shape, 1, 10, 99, 95)
        bright = (red > 231) & (green > 232) & (blue > 225)
        green_area = (green > red * 1.27) & (green > blue * 1.24) & zone
        mask = spread(green_area | (bright & spread(green_area, 24)), 23) & zone
        cleanup.update(inpaint='lama', inpaint_margin=90)
        draw.update(text_rgba=[255, 254, 246, 255], stroke_width=4, stroke_rgba=[34, 156, 64, 255])
    elif number == 78:
        if row in (136, 137):
            mask = spread((red - blue > 16) & (light < 162) & rect(shape, 1, 3, 98, 94), 1)
            draw.update(text_rgba=[118, 87, 58, 250], font_weight=500)
        else:
            mask = spread(light < 177, 2)
            draw.update(text_rgba=[32, 30, 25, 255], font_weight=480, max_font_size=28, align='left')
    elif number == 85:
        if row == 172:
            color = (red > 188) & (red - green > 36) & (blue > 95)
            mask = spread(color & rect(shape, 0, 5, 99, 93), 1)
            draw.update(text_rgba=[238, 60, 158, 255], font_weight=640, angle=-9)
        elif row == 173:
            color = (green - red > 52) & (green - blue > 69)
            mask = spread(color, 1)
            draw.update(text_rgba=[31, 176, 22, 255], font_weight=640, angle=10)
        else:
            mask = spread(light < 175, 2)
            draw.update(text_rgba=[32, 30, 25, 255], font_weight=470, max_font_size=31, align='left')
    elif number == 102:
        zone = polygon(shape, [(1, 48), (81, 14), (98, 7), (98, 47), (5, 91), (1, 87)])
        white = np.minimum(red, blue) > 186
        inside_letters = ink_components(white, lambda s, c: s[2] < .30 and s[3] < .7
                                        and s[0] > .01 and s[1] > .025
                                        and s[1] + s[3] < .98 and .02 < c[0] < .98)
        mask = spread(inside_letters, 2)
        paint = (green - red > 9) & (green - blue > 34) & zone
        value = [int(np.median(channel[paint])) for channel in (red, green, blue)]
        cleanup.update(inpaint='flat', flat_rgba=value)
        draw.update(text_rgba=[255, 254, 247, 255], angle=-5, max_font_size=41)
    elif number == 106:
        zone = rect(shape, 6, 6, 94, 53) | rect(shape, 0, 64, 98, 98)
        white = np.minimum(np.minimum(red, green), blue) > 186
        mask = spread(white & zone, 12) & spread(zone, 2)
        cleanup.update(inpaint='lama', inpaint_margin=70)
        draw.update(text_rgba=[255, 253, 246, 255], font_weight=850, max_font_size=108, line_spacing=.92)
    elif number == 108:
        zone = polygon(shape, [(0, 44), (94, 2), (100, 60), (12, 95)])
        white = np.minimum(np.minimum(red, green), blue) > 187
        dark_shadow = (red > 74) & (light < smooth - 2.4)
        mask = spread((white | (dark_shadow & spread(white, 7))) & zone, 5) & zone
        cleanup.update(inpaint='lama', inpaint_margin=28)
        draw.update(text_rgba=[255, 250, 240, 255], angle=-13, font_weight=900, max_font_size=65)
    else:
        raise ValueError(f'Unexpected texture review number {number}')
    return mask, cleanup, draw


def draw_region(number, box, row):
    x1, y1, x2, y2 = box
    width, height = x2 - x1, y2 - y1
    # Frame the localized label inside the source's lettering zone so the fish,
    # screw, and fictional glyphs still have their own space.
    zones = {14: (.09, .30, .54, .83), 15: (.12, .15, .63, .54),
             16: (.09, .29, .55, .84), 19: (.09, .31, .54, .90),
             20: (.18, .18, .76, .87), 109: (.07, .12, .52, .84)}
    a, b, c, d = zones[number]
    return {'rows': [row], 'box': [x1 + a * width, y1 + b * height, x1 + c * width, y1 + d * height]}


def build(snapshot_path, index_path, manifest_path, out, only):
    snapshot, index, manifest = map(load_json, (snapshot_path, index_path, manifest_path))
    sources = {r['image_id']: r['source'] for r in snapshot['images']}
    entries = {}
    for row in manifest['entries']:
        entries.setdefault(row['image_id'], []).append(row)
    selected = {1, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15, 16, 19, 20, 21,
                22, 23, 24, 29, 78, 85, 102, 106, 108, 109}
    if only:
        if set(only) - selected:
            raise ValueError('Unknown world texture selection')
        selected = set(only)
    out.mkdir(parents=True, exist_ok=False)
    clean_styles, draw_styles = {}, {}
    for item in index:
        number, key = item['number'], item['image_id']
        if number not in selected:
            continue
        with Image.open(sources[key]) as image:
            original = np.asarray(image.convert('RGB'))
        height, width = original.shape[:2]
        rows, paint, overrides = {}, {}, []
        for entry in entries[key]:
            row = entry['csv_row']
            if number == 1:
                box = entry['box']
                entry['original_box'] = box
                entry['box'] = [box[0] - 5, max(0, box[1] - 6), box[2], min(height, box[3] + 17)]
            elif number == 102:
                box = entry['box']
                entry['original_box'] = box
                entry['box'] = [box[0], box[1] - 11, box[2], box[3] + 13]
            box = rectangular(entry, width, height)
            x1, y1, x2, y2 = box
            mask, cleanup, draw = style(number, row, box, original[y1:y2, x1:x2])
            if row not in rows:
                rows[row] = ([], cleanup)
                paint[str(row)] = draw
            rows[row][0].append((box, mask))
            if number in (12, 13, 21):
                overrides.append({'csv_row': row, 'box': entry['box'], 'style': draw})
        for row, (masks, cleanup) in rows.items():
            cleanup.update(pack_mask(out / f'{number:03}-{row}.png', (height, width), masks))
        clean_styles[key] = {'rows': {str(row): cleanup for row, (_, cleanup) in rows.items()}}
        styles = {'rows': paint}
        if overrides:
            styles['regions'] = overrides
        if number in (14, 15, 16, 19, 20, 109):
            styles['blocks'] = [draw_region(number, entries[key][0]['box'], entries[key][0]['csv_row'])]
        draw_styles[key] = styles
    manifest['entries'] = [item for key in clean_styles for item in entries[key]]
    for name, data in [('IMAGE_PATCH_MANIFEST', manifest), ('cleanup-styles', clean_styles), ('draw-styles', draw_styles)]:
        (out / f'{name}.json').write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(f'{len(clean_styles)} authored texture groups')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    for option in ('snapshot', 'index', 'manifest', 'out'):
        cli.add_argument('--' + option, required=True, type=Path)
    cli.add_argument('--only', type=int, nargs='+')
    args = cli.parse_args()
    cv2.setNumThreads(2)
    build(args.snapshot, args.index, args.manifest, args.out, args.only)
