"""Assign permanent, category-scoped IDs to exact playback addresses."""
import hashlib
import json
import re
from pathlib import Path

REGISTRY = Path("config/source-ids.json")
GROUP = re.compile(r'\s+group-title="([^"]*)"')
SOURCE_ID = re.compile(r'\s+source-(?:id|code)="[^"]*"')


DIGITS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def source_code(source_id):
    """Keep 1..999, then allocate A00..ZZZ, A000..ZZZZ and so on."""
    if source_id < 1:
        raise ValueError("Invalid source ID")
    if source_id < 1000:
        return str(source_id)
    offset = source_id - 1000
    width = 2
    while offset >= 26 * 36 ** width:
        offset -= 26 * 36 ** width
        width += 1
    suffix = []
    for _ in range(width):
        offset, digit = divmod(offset, 36)
        suffix.append(DIGITS[digit])
    return chr(ord("A") + offset) + "".join(reversed(suffix))


def assign_ids(playlists, categories, registry):
    """Assign in category playlists, then reuse those IDs in the combined list."""
    slugs = {label: slug for slug, label in categories}
    for filename in [key for key in playlists if key != "all"] + ["all"]:
        lines = playlists[filename].splitlines()
        if not lines or lines[0] != "#EXTM3U" or len(lines) % 2 != 1:
            raise ValueError(f"Invalid playlist: {filename}")
        for index in range(1, len(lines), 2):
            metadata, url = lines[index:index + 2]
            group = GROUP.search(metadata.rsplit(",", 1)[0])
            if not metadata.startswith("#EXTINF:") or not group or group[1] not in slugs:
                raise ValueError(f"Missing playlist category: {filename}")
            category = slugs[group[1]]
            if filename != "all" and category != filename:
                raise ValueError(f"Unexpected category: {filename}")
            digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
            state = registry.setdefault(category, {"next_id": 1, "addresses": {}})
            if digest not in state["addresses"]:
                if filename == "all":
                    raise ValueError("Total playlist contains a line absent from its category")
                state["addresses"][digest] = state["next_id"]
                state["next_id"] += 1
            metadata, name = metadata.rsplit(",", 1)
            source_id = state["addresses"][digest]
            lines[index] = f'{SOURCE_ID.sub("", metadata)} source-code="{source_code(source_id)}" source-id="{source_id}",{name}'
        playlists[filename] = "\n".join(lines) + "\n"


def annotate_playlists(playlists, categories, bootstrap=False):
    if REGISTRY.exists():
        document = json.loads(REGISTRY.read_text(encoding="utf-8"))
        if document["schema_version"] != 1:
            raise ValueError("Unsupported source ID registry version")
        registry = document["categories"]
    elif bootstrap:
        registry = {}
    else:
        raise ValueError("Missing source ID registry; refusing to reassign IDs")

    for state in registry.values():
        ids = list(state["addresses"].values())
        if any(type(value) != int or value < 1 for value in ids):
            raise ValueError("Invalid source ID")
        if len(ids) != len(set(ids)) or state["next_id"] != max(ids, default=0) + 1:
            raise ValueError("Invalid source ID allocation history")

    assign_ids(playlists, categories, registry)
    temporary = REGISTRY.with_suffix(".tmp")
    temporary.write_text(json.dumps({"schema_version": 1, "categories": registry}, indent=2) + "\n", encoding="utf-8")
    temporary.replace(REGISTRY)
