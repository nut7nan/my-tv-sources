"""Legacy two-line M3U format. Never rewrite a playback URL."""
import ipaddress
import re
from urllib.parse import urlsplit

HEADERS = ('http-referrer', 'http-user-agent')
FLAGS = {'geo-blocked': 'Geo-blocked', 'not 24/7': 'Not 24/7'}


def public_address(url):
    try:
        parts = urlsplit(url)
        host = (parts.hostname or '').rstrip('.').lower()
        if (parts.scheme not in ('http', 'https') or not host or parts.username is not None
                or parts.port == 0 or re.search(r'[\s\\|\x00-\x1f]', url)):
            return False
        try:
            addr = ipaddress.ip_address(host)
        except ValueError:
            return ('.' in host and not host.endswith(('.local', '.localhost', '.internal', '.lan'))
                    and not re.fullmatch(r'(?:0x[0-9a-f]+|\d+)(?:\.(?:0x[0-9a-f]+|\d+))*', host)
                    and all(re.fullmatch(r'[\w-]+', label) for label in host.split('.')))
        return addr.is_global and not addr.is_multicast and '%' not in host
    except ValueError:
        return False


def metadata(meta, name, options):
    headers = dict(options)
    for key, value in re.findall(r' (http-refer[r]?er|http-user-agent)="([^"]*)"', meta, re.I):
        headers[key.lower().replace('http-referer','http-referrer')] = value
    meta = re.sub(r'\s+(?:http-[\w-]+|authorization|cookie|x-api-key|x-iptv-flags)="[^"]*"', '', meta, flags=re.I)
    for key in HEADERS:
        value = headers.get(key, '').strip()
        if not value or len(value)>512 or re.search(r'["\x00-\x1f]|bearer |token=|cookie=|password=', value, re.I):
            continue
        if key == 'http-referrer' and (not public_address(value) or '?' in value or '#' in value):
            continue
        meta += f' {key}="{value}"'
    flags = [label for key,label in FLAGS.items() if key in name.lower()]
    if flags:
        meta += ' x-iptv-flags="' + ';'.join(flags) + '"'
    return meta


def station(meta):
    match = re.search(r' tvg-id="([^"]+)"', meta)
    return re.sub(r'@(?:hd|sd|fhd|uhd)$', '', match[1].casefold()) if match else ''


def enrich(rendered, inputs, parse, categories):
    """Only supplement a unique EN station from the same configured English/country feeds."""
    candidates = {}
    for text in inputs:
        for name,url,meta,_ in parse(text):
            ident = station(meta)
            if ident and public_address(url):
                candidates.setdefault(ident, []).append((meta,url))
    stats = dict(extra=0, geo_blocked=0, intermittent=0, with_headers=0, duplicates=0)
    # The legacy total playlist interleaves separate English and country passes.
    order = {}
    for line in rendered['all'].splitlines()[1::2]:
        key = (re.search(r' group-title="([^"]+)"', line)[1], line.rsplit(',',1)[1])
        order.setdefault(key, len(order))
    combined = {}
    for slug,label in categories:
        lines = rendered[slug].splitlines()[1:]
        groups = {}
        owners = {}
        for meta,url in zip(lines[::2],lines[1::2]):
            name = meta.rsplit(',',1)[1]
            groups.setdefault(name,[]).append((meta,url))
            owners.setdefault(station(meta),set()).add(name)
        records = []
        used = {u for u in lines[1::2]}
        for name,entries in groups.items():
            unique = {}
            for meta,url in entries:
                if url in unique:
                    stats['duplicates'] += 1
                    if 'http-' not in meta or 'http-' in unique[url]:
                        continue
                unique[url] = meta
            if slug.endswith('-EN'):
                for ident in dict.fromkeys(station(m) for m,_ in entries):
                    if not ident or len(owners[ident]) != 1:
                        continue
                    for meta,url in candidates.get(ident,[]):
                        if url in used or 'Geo-blocked' in meta:
                            continue
                        meta = re.sub(r'\s+group-title="[^"]*"', '', meta)
                        unique[url] = f'{meta} group-title="{label}",{name}'
                        used.add(url)
                        stats['extra'] += 1
            combined[label,name] = []
            for url,meta in sorted(unique.items(), key=lambda t: ('Geo-blocked' in t[1], 'Not 24/7' in t[1])):
                stats['geo_blocked'] += int('Geo-blocked' in meta)
                stats['intermittent'] += int('Not 24/7' in meta)
                stats['with_headers'] += int(any(k+'=' in meta for k in HEADERS))
                records.extend([meta,url])
                combined[label,name].extend([meta,url])
        rendered[slug] = '\n'.join(['#EXTM3U']+records)+'\n'
    combined = [line for key in order for line in combined[key]]
    rendered['all'] = '\n'.join(['#EXTM3U']+combined)+'\n'
    return stats

def select_english(rendered, feeds, parse, categories):
    """Rebuild from today's candidates, never from yesterday's filtered output."""
    minimum = 3
    stats = {'minimum_urls': minimum, 'feeds': {}, 'excluded': {}, 'published': {}}
    original = rendered['all'].splitlines()[1:]
    order = {}
    for meta in original[::2]:
        label = re.search(r' group-title="([^"]+)"', meta)[1]
        order.setdefault((label, meta.rsplit(',', 1)[1]), None)
    output = {}
    for slug, label in categories:
        lines = rendered[slug].splitlines()[1:]
        groups, ids, names = {}, {}, {}

        def add(name, url, meta):
            ident = station(meta)
            if slug.endswith('-EN'):
                if ident and ident in ids:
                    name = ids[ident]
                elif name.casefold() in names:
                    prior = names[name.casefold()]
                    if ident and prior in ids.values() and ident not in ids:
                        name = f'{name} ({ident})'
                    else:
                        name = prior
                if ident:
                    ids[ident] = name
                names[name.casefold()] = name
            order.setdefault((label, name), None)
            groups.setdefault(name, {}).setdefault(url, meta+','+name)

        for meta, url in zip(lines[::2], lines[1::2]):
            prefix, name = meta.rsplit(',', 1)
            add(name, url, prefix)
        for source, target, text in feeds:
            if target != slug:
                continue
            count = 0
            for name, url, meta, _ in parse(text):
                name = re.sub(r'\s*\[(?:Geo-blocked|Not 24/7)[^\]]*\]$', '', name, flags=re.I).strip()
                if not name or not public_address(url):
                    continue
                meta = re.sub(r'\s+group-title="[^"]*"', '', meta)
                add(name, url, f'{meta} group-title="{label}"')
                count += 1
            stats['feeds'][source] = count
        records = []
        if slug.endswith('-EN'):
            stats['excluded'][slug] = {name:len(v) for name,v in groups.items() if len(v)<minimum}
            stats['published'][slug] = len(groups)-len(stats['excluded'][slug])
        for name, entries in groups.items():
            if slug.endswith('-EN') and len(entries)<minimum:
                continue
            block = []
            for url, meta in sorted(entries.items(), key=lambda x: ('Geo-blocked' in x[1], 'Not 24/7' in x[1])):
                block.extend([meta,url])
            output[label,name] = block
            records.extend(block)
        if slug.endswith('-EN'):
            rendered[slug] = '\n'.join(['#EXTM3U']+records)+'\n'
    rendered['all'] = '\n'.join(['#EXTM3U']+[line for key in order for line in output.get(key,[])])+'\n'
    return stats
