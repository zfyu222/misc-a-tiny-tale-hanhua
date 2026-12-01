"""Export reviewed English captions with source-video and occurrence metadata."""

import argparse
import csv
import hashlib
import json
from pathlib import Path


def write_json(path, content):
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def export(candidates_path, review_path, destination):
    candidates = json.loads(candidates_path.read_text(encoding='utf-8'))
    review = json.loads(review_path.read_text(encoding='utf-8'))
    if set(review) != set(candidates):
        raise ValueError('Each video must have a visual disposition')
    rows, context, videos = {}, {}, {}
    for video, manifest in candidates.items():
        policy = review[video]
        amendments = policy.get('edits', {})
        merged = policy.get('merge', {})
        given_ids = {cue['id'] for cue in manifest['cues']}
        if not set(amendments).union(merged, merged.values()).issubset(given_ids):
            raise ValueError(f'Unknown caption IDs for {video}')
        first_exclude = policy.get('exclude_from', len(given_ids) + 1)
        reviewed = {}
        for cue in manifest['cues']:
            cue_id = cue['id']
            number = int(cue_id.rsplit('-', 1)[1])
            if number >= first_exclude or cue_id in merged:
                continue
            reading = amendments.get(cue_id, cue['text'])
            if not reading.strip():
                raise ValueError(f'Empty source reading for {cue_id}')
            reviewed[cue_id] = {**cue, 'text': reading, 'sample_ids': [cue_id]}
        for fragment, target in merged.items():
            detail = next(cue for cue in manifest['cues'] if cue['id'] == fragment)
            parent = reviewed[target]
            for field in ('start_frame', 'first_sample'):
                parent[field] = min(parent[field], detail[field])
            for field in ('end_frame', 'last_sample'):
                parent[field] = max(parent[field], detail[field])
            parent['sample_ids'].append(fragment)
        sequence = list(reviewed.values())
        for i, cue in enumerate(sequence):
            original = cue['text']
            row = rows.setdefault(original, len(rows) + 1)
            cue['csv_row'] = row
            if str(row) not in context:
                neighbors = sequence[max(0, i - 2):i + 3]
                context[str(row)] = {
                    'resource': f'{video} / {cue["id"]}',
                    'text_type': 'dialogue',
                    'note': ' | '.join(item['text'] for item in neighbors),
                }
        videos[video] = {'info': manifest['info'], 'cues': sequence, 'visual_review': policy}

    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open('w', encoding='utf-8', newline='') as stream:
        csv.writer(stream, lineterminator='\n').writerows((reading,) for reading in rows)
    write_json(destination.with_suffix('.context.json'), context)
    write_json(destination.with_suffix('.mapping.json'), {
        'schema': 1,
        'source_csv_sha256': hashlib.sha256(destination.read_bytes()).hexdigest(),
        'records': len(rows),
        'occurrences': sum(len(video['cues']) for video in videos.values()),
        'videos': videos,
    })
    print(f'{len(rows)} unique readings across '
          f'{sum(len(video["cues"]) for video in videos.values())} visual occurrences')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidates', required=True, type=Path)
    parser.add_argument('--review', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    export(args.candidates, args.review, args.out)
