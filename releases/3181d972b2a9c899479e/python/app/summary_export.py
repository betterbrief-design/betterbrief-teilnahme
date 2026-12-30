"""Read-only overview exports, separate from the existing criteria exports."""
import hashlib
import io
import json

from PIL import Image, ImageDraw

from .profile_image import font

CARDS = {
    'main_directions': ('Gestalterische Vorlieben',
                        'Das fällt bei deinen Posterbewertungen besonders auf:', 'phrase'),
    'positive_tags': ('Beliebte Bildmerkmale',
                      'Poster mit diesen Details hast du im Durchschnitt eher positiv bewertet.', 'name'),
    'negative_tags': ('Weniger beliebte Bildmerkmale',
                      'Poster mit diesen Details haben dir im Durchschnitt weniger gefallen.', 'name'),
    'less_distinct': ('Ohne klare Tendenz',
                      'Hier lässt sich aus deinen Bewertungen keine deutliche Richtung ableiten.', 'name'),
}


CARD_ACCENTS = {
    'main_directions': '#59b83d', 'positive_tags': '#59b83d',
    'negative_tags': '#e88932', 'less_distinct': '#d6ad00',
}


def draw_card_symbol(draw, rule, x, y):
    """Outlined 34px circle; inset rounded strokes match the browser's 20px icon."""
    color = '#222a26'
    draw.ellipse((x, y, x+33, y+33), outline=color, width=2)
    if rule == 'less_distinct':
        draw.ellipse((x+14, y+14, x+19, y+19), fill=color)
    else:
        draw.rounded_rectangle((x+10, y+15, x+23, y+18), radius=2, fill=color)
        if rule != 'negative_tags':
            draw.rounded_rectangle((x+15, y+10, x+18, y+23), radius=2, fill=color)


def overview_payload(data):
    summary = data.get('preference_summary')
    if data.get('status') != 'ok' or not isinstance(summary, dict):
        raise ValueError('Meine Übersicht ist erst nach einem abgeschlossenen Durchlauf verfügbar.')
    return {'schema_version': 1, 'export_type': 'preference_overview',
            'run_id': data['run_id'], 'finished_at': data.get('finished_at'),
            'preference_summary': {key: value for key, value in summary.items() if key != 'export_basis'}}


def overview_basis(data):
    content = json.dumps(overview_payload(data), sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def render_overview(data, image_format):
    """Fixed light two-column layout; no screenshots, remote assets or poster images."""
    payload = overview_payload(data)
    if image_format not in {'png', 'jpg'}:
        raise ValueError('Nur PNG und JPG werden unterstützt.')
    summary = payload['preference_summary']
    width, margin, gap = 1800, 90, 36
    column = (width - 2*margin - gap)//2
    heading, title, normal, values = font(48), font(32), font(26), font(38)
    measure = ImageDraw.Draw(Image.new('RGB', (1, 1)))

    def wrap(text, maximum, face):
        lines, line = [], ''
        for paragraph in text.split('\n'):
            if line:
                lines.append(line)
                line = ''
            for word in paragraph.split():
                candidate = f'{line} {word}' if line else word
                if line and measure.textlength(candidate, font=face) > maximum:
                    lines.append(line)
                    line = ''
                while measure.textlength(word, font=face) > maximum:
                    end = 1
                    while end < len(word) and measure.textlength(word[:end+1], font=face) <= maximum:
                        end += 1
                    lines.append(word[:end])
                    word = word[end:]
                line = f'{line} {word}' if line else word
        return lines + ([line.rstrip()] if line else [])

    directional = bool(summary.get('headline_evidence'))
    heading_lines = wrap(summary.get('headline_title') or ('Dein visueller Charakter zeigt sich besonders durch:' if directional
                         else 'Deine Bewertungen im Überblick'), width-2*margin, title)
    result_lines = wrap(summary['headline'], width-2*margin, heading) if directional else []
    start = 170 + len(heading_lines)*44 + len(result_lines)*62
    cards, notices = [], []
    for statement in summary['statements']:
        config = CARDS.get(statement['rule'])
        if not config:
            notices.extend(wrap(statement['text'], width-2*margin, normal))
            continue
        label, description, field = config
        if statement.get('state') == 'fallback':
            description = 'Diese Richtung hebt sich innerhalb deines Kriterienprofils am ehesten ab:'
        labels = [source[field][0].upper()+source[field][1:] for source in statement['evidence']]
        blocks = [(wrap(label, column-64-48, title), title, 44)]
        if labels:
            blocks += [(wrap(description, column-64, normal), normal, 36),
                       (wrap(' · '.join(labels), column-64, values), values, 52)]
        else:
            blocks.append((wrap(statement['text'], column-64, normal), normal, 36))
        height = 64 + sum(len(lines)*line_height+18 for lines, _, line_height in blocks)
        cards.append((blocks, height, statement['rule']))
    rows = [cards[i:i+2] for i in range(0, len(cards), 2)]
    height = start + sum(max(card[1] for card in row)+gap for row in rows) + len(notices)*38 + 120
    if height > 20000 or width*height > 40000000:
        raise ValueError('Die Übersicht enthält zu viel Text für einen einzelnen Bildexport.')
    image = Image.new('RGB', (width, height), '#ffffff')
    draw = ImageDraw.Draw(image)
    draw.text((margin, 55), 'DEINE AUSWERTUNG', font=normal, fill='#294d37')
    y = 110
    for lines, face, line_height in [(heading_lines, title, 44), (result_lines, heading, 62)]:
        for line in lines:
            draw.text((margin, y), line, font=face, fill='#294d37')
            y += line_height
    y = start
    for row in rows:
        row_height = max(card[1] for card in row)
        for index, (blocks, _, rule) in enumerate(row):
            x = margin+index*(column+gap)
            draw.rounded_rectangle((x, y, x+column, y+row_height), radius=16,
                                   fill='#f5f4ee', outline='#dbe0d6', width=2)
            draw.line((x+16, y+4, x+column-16, y+4), fill=CARD_ACCENTS[rule], width=7)
            draw.arc((x, y, x+32, y+32), 180, 270, fill=CARD_ACCENTS[rule], width=7)
            draw.arc((x+column-32, y, x+column, y+32), 270, 360,
                     fill=CARD_ACCENTS[rule], width=7)
            text_y = y+30
            draw_card_symbol(draw, rule, x+32, text_y+6)
            for block_index, (lines, face, line_height) in enumerate(blocks):
                for line in lines:
                    draw.text((x+32+(48 if block_index == 0 else 0), text_y), line, font=face, fill='#222a26')
                    text_y += line_height
                text_y += 18
        y += row_height+gap
    for line in notices:
        draw.text((margin, y), line, font=normal, fill='#222a26')
        y += 38
    output = io.BytesIO()
    image.save(output, format='PNG' if image_format == 'png' else 'JPEG',
               **({'quality': 95, 'subsampling': 0} if image_format == 'jpg' else {}))
    return output.getvalue()