"""Frozen semantic mapping of bundled pole illustrations, independent of weights."""
import json
from pathlib import Path

ICON_DIRECTORY = Path(__file__).parent / 'web/criterion-icons'
REGISTRY = json.loads((ICON_DIRECTORY / 'registry.json').read_text(encoding='utf-8'))
STATIC_ASSETS = {'criterion-icons/registry.json'} | {
    f'criterion-icons/{entry[side]}' for entry in REGISTRY for side in ('left', 'right')}


def icon_pair(criterion):
    return next((entry for entry in REGISTRY if all(
        criterion.get(key) == entry[key] for key in ('name', 'left_pole', 'right_pole'))), None)