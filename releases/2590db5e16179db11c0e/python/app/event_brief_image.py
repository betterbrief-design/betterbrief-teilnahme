"""Paginated JPEG/PNG event briefs, using the existing local Pillow stack."""
import io
import math
import zipfile

from PIL import Image, ImageDraw

from .event_brief_data import FIELD_LABELS
from .profile_image import font

WIDTH, HEIGHT, MARGIN = 1600, 2263, 90
BOTTOM = HEIGHT - 110
LINE = 36
MAX_PAGES = 80
MAX_EXPORT = 64 * 1024 * 1024
INK, MUTED, GREEN = '#222a26', '#5e695f', '#294d37'
TABLE_WIDTHS = (470, 290, 430, 230)


def wrap_text(text, width, face):
    """Preserve explicit newlines and all content, including unbroken words."""
    lines = []
    for paragraph in text.expandtabs(4).split('\n'):
        line = ''
        for char in paragraph:
            if line and face.getlength(line + char) > width:
                lines.append(line)
                line = ''
            line += char
        lines.append(line)
    return lines


def priority_text(priority):
    return 'Unbestimmt' if priority is None else f'{priority} / 5'


def layout_brief(brief):
    """Measured drawing commands; split text rows rather than clip long entries."""
    if not brief.has_content():
        raise ValueError('Bitte zuerst mindestens eine Veranstaltungsinformation eintragen.')
    normal, small = font(26), font(23)
    pages, commands, y = [], [], 0

    def text(x, top, value, size=26, color=INK):
        commands.append(('text', x, top, value, size, color))

    def new_page(table=False):
        nonlocal commands, y
        if commands:
            pages.append(commands)
        if len(pages) >= MAX_PAGES:
            raise ValueError('Der Bogen überschreitet 80 Bildseiten. Bitte Inhalte auf mehrere Bögen verteilen.')
        commands = []
        text(MARGIN, 55, 'Veranstaltungsinformationen', 42)
        text(MARGIN, 120, 'Briefing für die Gestaltung · alle Angaben optional', 24, MUTED)
        text(MARGIN, 163, 'Priorität: 1 = gering, 5 = sehr hoch · keine Gestaltungsvorgabe', 23, MUTED)
        commands.append(('line', MARGIN, 211, WIDTH - MARGIN, 211))
        y = 245
        if table:
            table_header()

    def table_header():
        nonlocal y
        text(MARGIN, y, 'Line-up / Programm', 32)
        y += 55
        x = MARGIN
        for label, width in zip(('Name / Act / Programmpunkt', 'Genre / Art', 'Hinweise', 'Priorität'), TABLE_WIDTHS):
            text(x + 12, y, label, 23, MUTED)
            x += width
        y += 40
        commands.append(('line', MARGIN, y, WIDTH - MARGIN, y))
        y += 15

    def section(label):
        nonlocal y
        if y + 140 > BOTTOM:
            new_page()
        text(MARGIN, y, label, 32)
        y += 60

    def information(label, value, priority):
        nonlocal y
        label_lines = wrap_text(label, WIDTH - 2 * MARGIN - 280, small)
        value_lines = wrap_text(value, WIDTH - 2 * MARGIN, normal)
        header_height = len(label_lines) * 32 + 12
        if y + header_height + LINE + 22 > BOTTOM:
            new_page()
        for i, line in enumerate(label_lines):
            text(MARGIN, y + i * 32, line, 23, MUTED)
        commands.append(('priority', WIDTH - MARGIN - 235, y, priority))
        y += header_height
        for line in value_lines:
            if y + LINE > BOTTOM:
                new_page()
                text(MARGIN, y, 'Fortsetzung', 23, MUTED)
                y += 40
            text(MARGIN, y, line)
            y += LINE
        y += 28

    new_page()
    for key, label in FIELD_LABELS.items():
        field = brief.fields.get(key)
        if not field or not field.value.strip():
            continue
        value = field.value
        if key == 'date':
            year, month, day = value.split('-')
            value = f'{day}.{month}.{year}'
        information(label, value, field.priority)

    programme = [p for p in brief.programme if p.name.strip() or p.genre.strip() or p.notes.strip()]
    if programme:
        if y + 180 > BOTTOM:
            new_page()
        table_header()
        for entry in programme:
            columns = [wrap_text(value, width - 24, normal) for value, width in
                       zip((entry.name, entry.genre, entry.notes), TABLE_WIDTHS)]
            count = max(map(len, columns))
            # Keep ordinary rows together; exceptionally tall rows continue on the next page.
            if y + count * LINE + 24 > BOTTOM and count * LINE + 24 <= BOTTOM - 355:
                new_page(table=True)
            for i in range(count):
                continued = False
                if y + LINE > BOTTOM:
                    new_page(table=True)
                    continued = True
                x = MARGIN
                for lines, width in zip(columns, TABLE_WIDTHS):
                    if i < len(lines):
                        text(x + 12, y, lines[i])
                    x += width
                if i == 0 or continued:
                    commands.append(('priority', x + 12, y, entry.priority))
                y += LINE
            commands.append(('line', MARGIN, y + 6, WIDTH - MARGIN, y + 6))
            y += 26
        y += 24

    notes = [n for n in brief.notes if n.value.strip()]
    if notes:
        section('Weitere Hinweise')
        for i, entry in enumerate(notes, start=1):
            information(f'Hinweis {i}', entry.value, entry.priority)
    custom = [c for c in brief.custom if c.value.strip()]
    if custom:
        section('Weitere Informationen')
        for entry in custom:
            information(entry.label.strip() or 'Eigenes Informationsfeld', entry.value, entry.priority)
    pages.append(commands)
    return pages


def draw_page(commands, page_number, total):
    image = Image.new('RGB', (WIDTH, HEIGHT), 'white')
    draw = ImageDraw.Draw(image)
    faces = {size: font(size) for size in (23, 24, 26, 32, 42)}
    for command in commands:
        kind, *args = command
        if kind == 'text':
            x, y, value, size, color = args
            draw.text((x, y), value, font=faces[size], fill=color)
        elif kind == 'line':
            draw.line(tuple(args), fill='#d8ddd3', width=2)
        else:
            x, y, priority = args
            if priority is None:
                draw.text((x, y), priority_text(priority), font=faces[23], fill=MUTED)
            else:
                for i in range(5):
                    cx, cy = x + 13 + i * 30, y + 15
                    points = [(cx + (13 if k % 2 == 0 else 6) * math.cos(-math.pi / 2 + k * math.pi / 5),
                               cy + (13 if k % 2 == 0 else 6) * math.sin(-math.pi / 2 + k * math.pi / 5)) for k in range(10)]
                    draw.polygon(points, fill=GREEN if i < priority else '#edf0e9', outline=GREEN)
                draw.text((x + 158, y), priority_text(priority), font=faces[23], fill=MUTED)
    draw.text((MARGIN, HEIGHT - 67), f'Veranstaltungsbogen · Seite {page_number} / {total}', font=faces[23], fill=MUTED)
    return image


def export_brief(brief, image_format):
    if image_format not in {'jpg', 'png'}:
        raise ValueError('Nur JPG und PNG werden unterstützt.')
    pages = layout_brief(brief)

    def encode(commands, index):
        output = io.BytesIO()
        with draw_page(commands, index, len(pages)) as image:
            image.save(output, format='JPEG' if image_format == 'jpg' else 'PNG',
                       **({'quality': 95, 'subsampling': 0} if image_format == 'jpg' else {}))
        return output.getvalue()

    if len(pages) == 1:
        return encode(pages[0], 1), 'image/jpeg' if image_format == 'jpg' else 'image/png', f'veranstaltungsbogen.{image_format}'
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_STORED) as archive:
        for index, commands in enumerate(pages, start=1):
            archive.writestr(f'veranstaltungsbogen-{index:03d}.{image_format}', encode(commands, index))
            if output.tell() > MAX_EXPORT:
                raise ValueError('Der Bildexport überschreitet 64 MiB. Bitte den Bogen aufteilen.')
    return output.getvalue(), 'application/zip', f'veranstaltungsbogen-{image_format}.zip'


def export_brief_pdf(brief):
    """Reuse measured page breaks; cap raster memory rather than truncate content."""
    commands = layout_brief(brief)
    if len(commands) * WIDTH * HEIGHT > 40000000:
        raise ValueError('Dieser PDF-Bogen ist zu umfangreich. Bitte JPG-Seiten als ZIP herunterladen oder den Bogen aufteilen.')
    pages = []
    try:
        for i, page in enumerate(commands, 1):
            pages.append(draw_page(page, i, len(commands)))
        output = io.BytesIO()
        pages[0].save(output, format='PDF', save_all=True, append_images=pages[1:],
                      resolution=WIDTH / 210 * 25.4, quality=95, title='Veranstaltungsinformationen')
        if output.tell() > MAX_EXPORT:
            raise ValueError('Der Export überschreitet 64 MiB. Bitte den Bogen aufteilen.')
        return output.getvalue(), 'application/pdf', 'veranstaltungsbogen.pdf'
    finally:
        for page in pages:
            page.close()