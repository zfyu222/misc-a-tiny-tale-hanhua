"""Export caption masks and Chinese glyphs without including any game frames or audio."""

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import cv2
import numpy as np

from localize_cutscene import make_title, stencil


def build(options):
    mapping = json.loads(options.mapping.read_text(encoding='utf-8-sig'))
    verified = json.loads(options.verified.read_text(encoding='utf-8-sig'))
    validation = json.loads(options.validation.read_text(encoding='utf-8-sig'))
    if (validation['status'] != 'passed' or validation['semantic_review'] != 'full'
            or validation['source_sha256'] != mapping['source_csv_sha256']
            or validation['translation_sha256'] != hashlib.sha256(options.translation.read_bytes()).hexdigest()):
        raise ValueError('Translation no longer matches the approved source and review.')
    with options.translation.open(encoding='utf-8-sig', newline='') as text:
        lines = [row[0] for row in csv.reader(text) if row]
    if len(lines) != mapping['records']:
        raise ValueError('Missing approved translation rows.')

    data = {'schema': 1, 'files': []}
    with ZipFile(options.out, 'x', compression=ZIP_DEFLATED) as archive:
        for verified_video in verified['files']:
            name = verified_video['file']
            video = mapping['videos'][name]
            info = video['info']
            original = options.movies / name
            with original.open('rb') as source:
                original_digest = hashlib.file_digest(source, 'sha256').hexdigest()
            if original_digest != info['source_sha256'] or original_digest != verified_video['source_sha256']:
                raise ValueError(f'Original video differs from the verified edition: {name}')
            capture = cv2.VideoCapture(str(original), cv2.CAP_FFMPEG)
            cue_lookup = {cue['id']: cue for cue in video['cues']}
            entries = []
            try:
                for verified_cue in verified_video['cues']:
                    cue = cue_lookup.pop(verified_cue['id'])
                    sample = stencil(capture, cue, info['width'], info['height'])
                    if (sample['color'] != verified_cue['color']
                            or int(np.count_nonzero(sample['mask'])) != verified_cue['mask_pixels']):
                        raise ValueError(f'Mask differs from the verified render: {cue["id"]}')
                    title = make_title(lines[cue['csv_row'] - 1], options.font,
                                       sample['color'], info['width'])
                    key = cue['id'] + '.npz'
                    with io.BytesIO() as binary:
                        np.savez(binary, mask=sample['mask'], title=title)
                        archive.writestr(key, binary.getvalue())
                    entries.append({'file': key, 'box': sample['box'],
                                    'render_start': verified_cue['render_start'],
                                    'render_end': verified_cue['render_end']})
            finally:
                capture.release()
            if cue_lookup:
                raise ValueError(f'Unmatched subtitle cues for {name}.')
            data['files'].append({'file': name, 'info': info, 'cues': entries,
                                  'audio_digest': verified_video['audio_digest']})
            print(f'{name}: {len(entries)} cues', flush=True)
        if sum(len(file['cues']) for file in data['files']) != verified['caption_occurrences']:
            raise ValueError('Caption count differs from the verified render.')
        archive.writestr('manifest.json', json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ('mapping', 'translation', 'validation', 'verified', 'movies', 'font', 'out'):
        parser.add_argument('--' + field, type=Path, required=True)
    cv2.setNumThreads(2)
    build(parser.parse_args())
