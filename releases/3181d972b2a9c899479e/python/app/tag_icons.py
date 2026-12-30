"""Bundled descriptive tag illustrations, independent of ranking and scoring."""
import json
from pathlib import Path

ICON_DIRECTORY = Path(__file__).parent / 'web/tag-icons'
REGISTRY = json.loads((ICON_DIRECTORY / 'registry.json').read_text(encoding='utf-8'))
STATIC_ASSETS = {'tag-icons/registry.json'} | {
    f'tag-icons/{entry["icon"]}' for entry in REGISTRY}


def tag_icon(tag):
    return next((entry for entry in REGISTRY if all(
        tag.get(key) == entry[key] for key in ('id', 'name'))), None)