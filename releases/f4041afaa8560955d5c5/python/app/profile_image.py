"""Standalone raster profile renderer; no poster images or individual answers."""
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from .display import project_display, DEFAULT_DISPLAY
from .criterion_icons import ICON_DIRECTORY, icon_pair

NOTICE = ('Exploratives Präferenzprofil: Die Skalen zeigen geschätzte lineare Zusammenhänge '
          'innerhalb dieses Durchlaufs, keine absolute Präferenzstärke. Ein Gewicht nahe null '
          'bedeutet nicht, dass die Mitte bevorzugt wird.')


def font(size):
    for path in ('C:/Windows/Fonts/segoeui.ttf', 'C:/Windows/Fonts/arial.ttf',
                 '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if Path(path).is_file():
            return ImageFont.truetype(path,size)
    return ImageFont.load_default(size=size)


def paste_framed_icon(image, source, position, size=128):
    """White tile with a rounded 1 CSS-pixel-equivalent frame at export scale."""
    icon = source.convert('RGBA').resize((size, size), Image.Resampling.LANCZOS)
    tile = Image.new('RGB', (size, size), 'white')
    tile.paste(icon, (0, 0), icon)
    radius = round(size * 6 / 64)
    mask = Image.new('L', (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size-1, size-1), radius=radius, fill=255)
    ImageDraw.Draw(tile).rounded_rectangle((0, 0, size-1, size-1), radius=radius,
                                         outline='#dbe0d6', width=max(1, round(size / 64)))
    image.paste(tile, position, mask)


def render_profile(data, image_format):
    if image_format not in {'png','jpg'} or data.get('status') != 'ok':
        raise ValueError('Bildexport ist nur für eine verfügbare abgeschlossene Auswertung möglich.')
    data = project_display(data, data.get('display', dict(DEFAULT_DISPLAY)))
    bound = data['display_bound']
    has_icons = any(icon_pair(c) for c in data['criteria'])
    width, margin = (2128 if has_icons else 1800), 100
    icon_size, icon_gap = 128, 36
    graph_margin = margin + icon_size + icon_gap if has_icons else margin
    normal, heading, small = font(30), font(45), font(26)
    measure = ImageDraw.Draw(Image.new('RGB',(1,1)))

    def wrap(text, maximum, face):
        lines, line = [], ''
        # Character-wise fallback also wraps long unbroken criterion labels.
        for char in text:
            if char == '\n' or (line and measure.textlength(line+char,font=face) > maximum):
                lines.append(line.rstrip()); line = ''
            if char != '\n': line += char
        if line: lines.append(line.rstrip())
        return lines or ['']

    rows = []
    for c in data['criteria']:
        title = wrap(c['name'],width-2*margin,normal)
        left = wrap(c['left_pole'],(width-2*graph_margin)//2-40,small)
        right = wrap(c['right_pole'],(width-2*graph_margin)//2-40,small)
        rows.append((c,title,left,right,160+len(title)*40+max(len(left),len(right))*34))
    notes = [NOTICE, 'Die Antwortskala ist ordinal; OLS behandelt die Abstände vereinfachend als gleich. '
             'Gute Modellanpassung beweist keine Validität.']
    if not data['profile_available']:
        notes.insert(0, 'Kein belastbares gerichtetes Profil verfügbar. Rohkoeffizienten mit Vorsicht interpretieren.')
    if any(c['overflow'] for c in data['criteria']):
        notes.append('Überlauf: Dreiecke kennzeichnen begrenzte Balken. Die angezeigten Zahlenwerte sind nicht abgeschnitten.')
    notes += data.get('warnings',[])
    note_lines = [wrap(t,width-2*margin,small) for t in notes]
    height = 300+sum(r[-1] for r in rows)+sum(len(lines)*38+24 for lines in note_lines)+margin
    if height > 30000 or width*height > 40000000:
        raise ValueError('Zu viele oder zu lange Kriterien für ein einzelnes Bild.')
    image = Image.new('RGB',(width,height),'white')
    draw = ImageDraw.Draw(image)
    draw.text((margin,60),'Visuelles Präferenzprofil',font=heading,fill='#222a26')
    draw.text((margin,130),f'{data["n"]} von {data["total"]} Postern beantwortet · Intercept '
              + ('aktiv' if data['intercept_enabled'] else 'aus'),font=normal,fill='#5e695f')
    mode_label = f'β × {data["display"]["factor"]:g} · Grenzen ±{bound:g}'
    draw.text((margin,180),mode_label+' · eingefrorene Merkmalswerte',font=small,fill='#5e695f')
    draw.text((margin,220),f'Abgeschlossen: {data.get("finished_at") or "nicht angegeben"}',font=small,fill='#5e695f')
    y = 290
    for c,title,left,right,row_height in rows:
        top = y
        for line in title:
            draw.text((margin,y),line,font=normal,fill='#222a26'); y += 40
        pole_y = y+8
        icons = icon_pair(c)
        if icons:
            for side, x in (('left', margin), ('right', width-margin-icon_size)):
                path = ICON_DIRECTORY / Path(icons[side]).with_suffix('.png')
                with Image.open(path) as source:
                    paste_framed_icon(image, source, (x, pole_y), icon_size)
        for i,line in enumerate(left): draw.text((graph_margin,pole_y+i*34),line,font=small,fill='#5e695f')
        for i,line in enumerate(right):
            draw.text((width-graph_margin-draw.textlength(line,font=small),pole_y+i*34),line,font=small,fill='#5e695f')
        bar_y = pole_y+max(len(left),len(right))*34+24
        start,end,center = graph_margin,width-graph_margin,width//2
        unit = (end-start)/(2*bound)
        value = c['display_clipped']
        draw.rounded_rectangle((start,bar_y,end,bar_y+20),radius=10,fill='#e8ece5')
        if value:
            draw.rectangle((center+min(0,value)*unit,bar_y,center+max(0,value)*unit,bar_y+20),fill='#42664d')
        for i in range(11):
            x = start+i*(end-start)/10
            draw.line((x,bar_y-10 if i==5 else bar_y+3,x,bar_y+30 if i==5 else bar_y+17),
                      fill='#283e2e' if i==5 else '#a8b3a6',width=3 if i==5 else 2)
        if c['overflow']:
            edge = end if value > 0 else start
            inner = edge-20 if value > 0 else edge+20
            draw.polygon(((inner,bar_y-8),(edge,bar_y+10),(inner,bar_y+28)),fill='#8c3d13')
        for x,label in ((start,f'−{bound:g}'),(center,'0'),(end,f'+{bound:g}')):
            offset = 0 if x==start else draw.textlength(label,font=small) if x==end else draw.textlength(label,font=small)/2
            draw.text((x-offset,bar_y+35),label,font=small,fill='#5e695f')
        text = f'β × Faktor: {c["display_value"]:.6g}'.replace('.',',')
        if c['overflow']: text += ' · Überlauf (Balken begrenzt)'
        draw.text((graph_margin,bar_y+78),text,font=small,fill='#222a26')
        y = top+row_height
    y += 10
    for lines in note_lines:
        for line in lines:
            draw.text((margin,y),line,font=small,fill='#5e695f'); y += 38
        y += 24
    output = io.BytesIO()
    image.save(output,format='PNG' if image_format=='png' else 'JPEG',**({'quality':95,'subsampling':0} if image_format=='jpg' else {}))
    return output.getvalue()