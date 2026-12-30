"""One read-only result snapshot, exported as JSON, a long JPG or paginated PDF."""
import io

from PIL import Image, ImageDraw

from .profile_image import font, render_profile
from .summary_export import render_overview
from .tag_image import render_tag_rankings
from .result_payload import result_payload, result_basis

WIDTH = 1800
MAX_JPG_PIXELS = 40000000


def result_sections(data):
    result_payload(data)
    images = []
    for render in (render_overview, render_profile):
        with Image.open(io.BytesIO(render(data, 'png'))) as source:
            images.append(source.convert('RGB'))
    tags = data.get('tag_analysis') or {}
    if tags.get('status') == 'ok':
        with Image.open(io.BytesIO(render_tag_rankings(data, 'png'))) as source:
            images.append(source.convert('RGB'))
    else:
        image = Image.new('RGB', (WIDTH, 340), 'white')
        draw = ImageDraw.Draw(image)
        draw.text((90, 60), 'Deine Bildvorlieben', font=font(46), fill='#222a26')
        text = tags.get('message') or 'Keine ausreichende Merkmalsgrundlage für diese Auswertung verfügbar.'
        line, y = '', 145
        for word in text.split():
            if line and draw.textlength(line+' '+word, font=font(26)) > WIDTH-180:
                draw.text((90, y), line, font=font(26), fill='#5e695f')
                y += 38
                line = ''
            line = (line+' '+word).strip()
        draw.text((90, y), line, font=font(26), fill='#5e695f')
        images.append(image)
    return images


def pdf_pages(sections):
    """A4-shaped pages; choose whitespace breaks so text/graphs are not sliced."""
    pages = []
    width = max(section.width for section in sections)
    page_height, padding = round(width*2546/WIDTH), 70
    capacity = page_height-2*padding
    for section in sections:
        top = 0
        gray = section.convert('L')
        while top < section.height:
            end = min(top+capacity, section.height)
            if end < section.height:
                # All renderers leave white horizontal gutters between content rows.
                for candidate in range(end, top+capacity//2, -1):
                    if gray.crop((0, candidate-2, section.width, candidate+2)).getextrema()[0] >= 250:
                        end = candidate
                        break
                else:
                    raise ValueError('Ein Ergebnisblock ist zu hoch für eine PDF-Seite. Bitte JPG verwenden.')
            page = Image.new('RGB', (width, page_height), 'white')
            page.paste(section.crop((0, top, section.width, end)), ((width-section.width)//2, padding))
            pages.append(page)
            top = end
    for index, page in enumerate(pages, 1):
        ImageDraw.Draw(page).text((90, page_height-56), f'BetterBrief · {index} / {len(pages)}',
                                  font=font(22), fill='#5e695f')
    return pages


def render_result(data, file_format):
    if file_format not in {'pdf', 'jpg'}:
        raise ValueError('Nur PDF und JPG werden unterstützt.')
    sections = result_sections(data)
    width = max(section.width for section in sections)
    output = io.BytesIO()
    if file_format == 'jpg':
        height = sum(section.height for section in sections)
        if width*height > MAX_JPG_PIXELS or height > 30000:
            raise ValueError('Das Gesamtergebnis ist zu groß für ein lesbares JPG. Bitte PDF herunterladen.')
        image = Image.new('RGB', (width, height), 'white')
        y = 0
        for section in sections:
            image.paste(section, ((width-section.width)//2, y))
            y += section.height
        image.save(output, format='JPEG', quality=95, subsampling=0)
    else:
        pages = pdf_pages(sections)
        pages[0].save(output, format='PDF', save_all=True, append_images=pages[1:],
                      resolution=width/210*25.4, quality=95, title='BetterBrief – Mein gesamtes Ergebnis')
    return output.getvalue()