"""Portable result snapshot and fingerprint; no image-runtime dependencies."""
import copy
import hashlib
import json


def result_payload(data):
    if data.get('status') != 'ok' or not isinstance(data.get('preference_summary'), dict):
        raise ValueError('Meine Übersicht ist erst nach einem abgeschlossenen Durchlauf verfügbar.')
    excluded = {'answer_groups', 'catalog_order_available', 'tag_export_basis', 'result_export_basis'}
    result = copy.deepcopy({key: value for key, value in data.items() if key not in excluded})
    result['preference_summary'].pop('export_basis', None)
    result.get('tag_analysis', {}).pop('posters', None)
    return {'schema_version': 2, 'export_type': 'complete_result', **result}


def result_basis(data):
    content = json.dumps(result_payload(data), sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(content.encode('utf-8')).hexdigest()