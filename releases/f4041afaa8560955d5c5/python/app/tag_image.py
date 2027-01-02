"""Read-only raster export of both personal tag rankings, without poster images."""
import hashlib
import io
import json

from PIL import Image, ImageDraw

from .profile_image import font, paste_framed_icon
from .tag_icons import ICON_DIRECTORY, tag_icon


def tag_export_basis(data):
    value = {key: data.get(key) for key in ('run_id', 'finished_at', 'tag_analysis')}
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def render_tag_rankings(data, image_format):
    tags = data.get('tag_analysis') or {}
    if image_format not in {'png', 'jpg'} or data.get('status') != 'ok' or tags.get('status') != 'ok':
        raise ValueError('Tag-Bildexport ist nur für eine abgeschlossene Auswertung mit Tag-Grundlage möglich.')
    width, margin, gap = 1800, 90, 60
    column = (width - 2 * margin - gap) // 2
    heading, normal, small = font(46), font(30), font(26)
    measure = ImageDraw.Draw(Image.new('RGB', (1, 1)))

    def wrap(text, maximum, face):
        lines, line = [], ''
        for word in text.split():
            candidate = line + word
            if line and measure.textlength(candidate, font=face) > maximum:
                lines.append(line)
                line = ''
            for char in word:
                candidate = line + char
                if line and measure.textlength(candidate, font=face) > maximum:
                    lines.append(line)
                    line = ''
                line += char
            line += ' '
        return lines + ([line.rstrip()] if line else []) or ['']

    columns = []
    for direction in ('positive', 'negative'):
        rows = []
        for i, entry in enumerate(tags[direction]):
            illustration = tag_icon(entry)
            title = wrap(f'{i + 1}. {entry["name"]}', column - 48 - (152 if illustration else 0), normal)
            rows.append((entry, title, 190 + len(title) * 40))
        columns.append(rows)
    content_height = max(120, *(sum(row[2] + 20 for row in rows) for rows in columns))
    notes = [
        'Durchschnitt auf −2 bis +2. Je Richtung höchstens fünf Tags mit mindestens fünf beantworteten, '
        'sicher zugeordneten Bildern. Sortiert nach Durchschnitt, bei Gleichstand nach Bildanzahl. '
        'Durchschnitt 0 wird nicht aufgelistet. Die Mindestanzahl ist kein statistischer Sicherheitsnachweis.',
        'Balken: Grün = positiv (+1/+2), Grau = neutral (0), Beerenrot = negativ (−1/−2). '
        'Die Anteile beziehen sich auf die bewerteten Bilder mit dem jeweiligen Tag. '
        'Übersprungene Bilder und ungeklärte Zuordnungen zählen nicht mit.',
        'Die Listen zeigen Tendenzen deiner Bildbewertungen. Bilder besitzen mehrere Merkmale; '
        'daraus lässt sich keine eindeutige Vorliebe für ein einzelnes Merkmal ableiten. '
        'Keine Kriteriengewichte oder isolierten Merkmalseffekte. Individuelles Ergebnis: bewusst speichern und weitergeben.'
    ]
    note_lines = [wrap(note, width - 2 * margin, small) for note in notes]
    footer_y = 380 + content_height
    height = footer_y + sum(len(lines) * 36 + 22 for lines in note_lines) + margin
    if height > 20000 or width * height > 40000000:
        raise ValueError('Tag-Beschriftungen sind zu lang für einen einzelnen Bildexport.')
    image = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(image)
    draw.text((margin, 55), 'Deine Bildvorlieben', font=heading, fill='#222a26')
    draw.text((margin, 125), f'{tags["answered"]} von {tags["total"]} Bildern beantwortet · eingefrorene Tag-Grundlage', font=normal, fill='#5e695f')
    draw.text((margin, 175), f'Abgeschlossen: {data.get("finished_at") or "nicht angegeben"}', font=small, fill='#5e695f')
    draw.text((margin, 215), 'Top 5 positiv und Top 5 negativ · Durchschnitt und Antwortverteilung', font=small, fill='#5e695f')
    for col, (title, rows) in enumerate(zip(('Top 5 – eher positiv bewertet', 'Top 5 – eher negativ bewertet'), columns)):
        x, y = margin + col * (column + gap), 330
        draw.text((x, 285), title, font=normal, fill='#222a26')
        if not rows:
            for line in wrap('Keine passenden Tags mit mindestens fünf bewerteten Bildern vorhanden.', column, small):
                draw.text((x, y), line, font=small, fill='#5e695f')
                y += 36
        for entry, lines, row_height in rows:
            draw.rounded_rectangle((x, y, x + column, y + row_height), radius=16, fill='#fafbf8', outline='#c9d2c8', width=2)
            illustration = tag_icon(entry)
            inset = 152 if illustration else 0
            content_x = x + 24 + (inset if col == 0 else 0)
            content_width = column - 48 - inset
            if illustration:
                icon_x = x + 24 if col == 0 else x + column - 24 - 128
                icon_y = y + (row_height - 128) // 2
                with Image.open((ICON_DIRECTORY / illustration['icon']).with_suffix('.png')) as source:
                    paste_framed_icon(image, source, (icon_x, icon_y))
            line_y = y + 20
            for line in lines:
                draw.text((content_x, line_y), line, font=normal, fill='#222a26')
                line_y += 40
            mean = f'{entry["mean"]:+.1f}'.replace('.', ',')
            draw.text((content_x, line_y + 4), f'Ø {mean} · {entry["count"]} bewertete Bilder', font=small, fill='#222a26')
            bar_y, cursor = line_y + 58, content_x
            groups = [entry['groups'][i]['count'] for i in (2, 1, 0)]
            for count, color in zip(groups, ('#428578', '#d6d9d3', '#a64d79')):
                end = cursor + content_width * count / entry['count']
                if count:
                    draw.rectangle((round(cursor), bar_y, round(end) - 1, bar_y + 15), fill=color)
                cursor = end
            label = f'{groups[0]} positiv · {groups[1]} neutral · {groups[2]} negativ'
            draw.text((content_x, bar_y + 35), label, font=small, fill='#5e695f')
            y += row_height + 20
    y = footer_y
    for lines in note_lines:
        for line in lines:
            draw.text((margin, y), line, font=small, fill='#5e695f')
            y += 36
        y += 22
    output = io.BytesIO()
    image.save(output, format='PNG' if image_format == 'png' else 'JPEG',
               **({'quality': 95, 'subsampling': 0} if image_format == 'jpg' else {}))
    return output.getvalue()