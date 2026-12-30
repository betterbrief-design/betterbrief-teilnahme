"""Portable event export validation, without server or Pydantic dependencies."""
from datetime import date
import re
from types import SimpleNamespace

FIELD_LABELS = {
    'title': 'Titel der Veranstaltung', 'theme': 'Motto / Thema',
    'location': 'Location (Name des Veranstaltungsortes)', 'address': 'Adresse',
    'date': 'Datum', 'start_time': 'Startzeit', 'end_time': 'Endzeit',
    'age': 'Altersbeschränkung', 'dresscode': 'Dresscode',
}


def validated_brief(data):
    """Strictly validate the browser JSON before handing it to the shared renderer."""
    total = 0

    def obj(value, allowed):
        if type(value) is not dict or set(value) - set(allowed):
            raise ValueError('Unbekannte oder ungültige Veranstaltungsfelder.')
        return value

    def text(value, maximum=10000):
        nonlocal total
        if type(value) is not str or len(value) > maximum:
            raise ValueError('Text überschreitet die erlaubte Länge oder ist ungültig.')
        if any((ord(c) < 32 and c not in '\n\r\t') or 0xD800 <= ord(c) <= 0xDFFF for c in value):
            raise ValueError('Text enthält nicht unterstützte Steuerzeichen.')
        value = value.replace('\r\n', '\n').replace('\r', '\n')
        total += len(value)
        return value

    def entry(value, keys):
        obj(value, [*keys, 'priority'])
        priority = value.get('priority')
        if priority is not None and (type(priority) is not int or not 1 <= priority <= 5):
            raise ValueError('Priorität muss zwischen 1 und 5 liegen.')
        return SimpleNamespace(priority=priority, **{k: text(value.get(k, ''), 200 if k == 'label' else 10000) for k in keys})

    obj(data, ('version', 'fields', 'programme', 'notes', 'custom'))
    if type(data.get('version', 1)) is not int or data.get('version', 1) != 1:
        raise ValueError('Unbekannte Entwurfsversion.')
    fields = obj(data.get('fields', {}), FIELD_LABELS)
    fields = {k: entry(v, ['value']) for k, v in fields.items()}
    day = fields.get('date', SimpleNamespace(value='')).value
    if day:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', day):
            raise ValueError('Datum bitte im Format JJJJ-MM-TT angeben.')
        date.fromisoformat(day)
    for key in ('start_time', 'end_time'):
        value = fields.get(key, SimpleNamespace(value='')).value
        if value and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', value):
            raise ValueError('Uhrzeit bitte im Format HH:MM angeben.')
    lists = {}
    for key, keys in [('programme', ['name', 'genre', 'notes']), ('notes', ['value']), ('custom', ['label', 'value'])]:
        values = data.get(key, [])
        if type(values) is not list or len(values) > 500:
            raise ValueError('Höchstens 500 Einträge je Liste erlaubt.')
        lists[key] = [entry(v, keys) for v in values]
    if total > 100000:
        raise ValueError('Der Informationsbogen darf insgesamt höchstens 100.000 Zeichen enthalten.')
    result = SimpleNamespace(fields=fields, **lists)
    result.has_content = lambda: (any(f.value.strip() for f in fields.values())
        or any(p.name.strip() or p.genre.strip() or p.notes.strip() for p in result.programme)
        or any(n.value.strip() for n in result.notes) or any(c.value.strip() for c in result.custom))
    if not result.has_content():
        raise ValueError('Bitte zuerst mindestens eine Veranstaltungsinformation eintragen.')
    return result