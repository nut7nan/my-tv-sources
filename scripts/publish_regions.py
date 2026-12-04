"""Publish province and city playlists from the daily collector's configured sources."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit


def publish_regions(resources, parse, normalize_key):
    regions = json.loads(Path('config/regions.json').read_text(encoding='utf-8'))
    output = Path('regional')
    output.mkdir(exist_ok=True)
    targets = {}
    records = {code: [] for code in regions}
    for code, region in regions.items():
        if not re.fullmatch(r'[0-9]{6}', code):
            raise ValueError(f'Invalid region code: {code}')
        if region['level'] == 'city' and regions[region['parent']]['level'] != 'province':
            raise ValueError(f'Invalid province for {code}')
        for name in region['channels']:
            for alias in (name, name + '频道', name + '台'):
                key = normalize_key(alias)
                if key in targets and targets[key] != (code, name):
                    raise ValueError(f'Ambiguous regional channel: {alias}')
                targets[key] = (code, name)
    seen = set()
    for _, content, _ in resources:
        for name, url, metadata, _ in parse(content):
            target = targets.get(normalize_key(name))
            if not target:
                continue
            try:
                address = urlsplit(url)
                if address.scheme not in {'http', 'https'} or not address.hostname or address.username is not None or address.password is not None:
                    continue
            except ValueError:
                continue
            code, canonical = target
            identity = (code, canonical, url)
            if identity in seen:
                continue
            seen.add(identity)
            metadata = re.sub(r'\s+group-title="[^"]*"', '', metadata)
            records[code].append((canonical, metadata, url))

    index = {'schema_version': 1, 'regions': {}}
    staged = {}
    for code, region in regions.items():
        lines = ['#EXTM3U']
        for name, metadata, url in records[code]:
            lines.extend([f'{metadata} group-title="{region["name"]}",{name}', url])
        filename = f'{code}.m3u'
        staged[filename] = '\n'.join(lines) + '\n'
        index['regions'][code] = {
            **{k: v for k, v in region.items() if k != 'channels'},
            'playlist': filename,
            'channel_count': len({name for name, _, _ in records[code]}),
            'line_count': len(records[code]),
        }
    staged['index.json'] = json.dumps(index, ensure_ascii=False, indent=2) + '\n'
    for name, content in staged.items():
        (output / (name + '.tmp')).write_text(content, encoding='utf-8')
    for name in staged:
        (output / (name + '.tmp')).replace(output / name)
    return {'region_count': len(regions), 'regions_with_streams': sum(bool(rows) for rows in records.values())}
