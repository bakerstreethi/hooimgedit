"""Headless compositor: render a saved HooImgEdit document to PNG without a browser.

It follows the same recipe as the browser editor's PNG export: source pixels,
cleanup patches of every changed layer at their original position, then changed
text and replacement photos at their current geometry. No OCR, repair or model
call happens here; this is pure local drawing with Pillow.

Two differences from the browser export, both deliberate:

* text is placed on the *baseline of the original text* (see ``originalText``),
  so a new headline sits where the old one sat instead of at the em-box top;
* ``autoFit`` layers (set by the headless edit tools) shrink the font a little
  when the new text is longer than the old box, instead of wrapping or clipping.
"""
import base64
import io
import math
import os
import re
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFont

CJK = re.compile(r'[\u2e80-\u9fff\uac00-\ud7af\uff00-\uffef]')
CJK_FONT_HINT = re.compile(r'cjk|noto|hei|song|ming|yahei|pingfang|hiragino|wenquanyi|source ?han|droid|simsun|simhei|msyh', re.I)
FC_WEIGHT = ((300, 50), (400, 80), (500, 100), (600, 180), (700, 200), (900, 210))
FALLBACK_FONTS = (
    '/System/Library/Fonts/PingFang.ttc',
    '/System/Library/Fonts/Hiragino Sans GB.ttc',
    'C:/Windows/Fonts/msyh.ttc',
    '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    '/System/Library/Fonts/Supplemental/Arial.ttf',
    'C:/Windows/Fonts/arial.ttf',
)
MIN_FIT = 0.5  # autoFit never shrinks below half of the original size


def data_image(url):
    if not isinstance(url, str) or ',' not in url:
        raise ValueError('Invalid embedded image')
    return Image.open(io.BytesIO(base64.b64decode(url.split(',', 1)[1]))).convert('RGBA')


def font_dirs():
    """Directories searched first for brand fonts: $HOOIMGEDIT_FONTS and <data>/fonts."""
    dirs = []
    if os.environ.get('HOOIMGEDIT_FONTS'):
        dirs.append(Path(os.environ['HOOIMGEDIT_FONTS']).expanduser())
    dirs.append(Path(os.environ.get('HOOIMGEDIT_DATA', Path.home()/'.local/share/hooimgedit'))/'fonts')
    return dirs


def _flat(name):
    return re.sub(r'[\s_-]+', '', name or '').lower()


@lru_cache(maxsize=256)
def find_font(family, weight, cjk):
    """Return (path, index) for the closest installed font, or None."""
    key = _flat(family)
    for folder in font_dirs():
        if key and folder.is_dir():
            for file in sorted(folder.iterdir()):
                if file.suffix.lower() in ('.ttf', '.otf', '.ttc') and key in _flat(file.stem):
                    return str(file), 0
    if shutil.which('fc-match'):
        fc_weight = min(FC_WEIGHT, key=lambda pair: abs(pair[0]-(weight or 400)))[1]
        pattern = f"{family or 'sans-serif'}:weight={fc_weight}" + (':lang=zh-cn' if cjk else '')
        try:
            out = subprocess.run(['fc-match', '-f', '%{file}\t%{index}', pattern],
                                 capture_output=True, text=True, timeout=10).stdout.split('\t')
            if len(out) == 2 and Path(out[0]).is_file():
                return out[0], int(out[1] or 0)
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    for path in FALLBACK_FONTS:
        if Path(path).is_file():
            return path, 0
    return None


@lru_cache(maxsize=512)
def load_font(path, index, size):
    return ImageFont.truetype(path, size=max(1, round(size)), index=index)


def measure(font, text, spacing):
    return font.getlength(text) + spacing*len(text)


def wrap_lines(text, font, width, spacing, wrap):
    """Greedy wrap like the browser export, but prefer breaking Latin text at spaces."""
    lines = []
    for paragraph in text.split('\n'):
        if not wrap:
            lines.append(paragraph)
            continue
        line = ''
        for char in paragraph:
            if line and measure(font, line+char, spacing) > width:
                cut = line.rfind(' ')
                if cut > 0 and char != ' ' and not CJK.search(char):
                    lines.append(line[:cut])
                    line = line[cut+1:]
                else:
                    lines.append(line)
                    line = ''
            line += char
        lines.append(line)
    return lines


def composite(canvas, image, left, top):
    """Alpha-composite ``image`` onto ``canvas`` at (left, top), clipping at the edges."""
    left, top = round(left), round(top)
    sx, sy, dx, dy = max(0, -left), max(0, -top), max(0, left), max(0, top)
    width, height = min(image.width-sx, canvas.width-dx), min(image.height-sy, canvas.height-dy)
    if width > 0 and height > 0:
        canvas.alpha_composite(image.crop((sx, sy, sx+width, sy+height)), dest=(dx, dy))


def place(canvas, image, x, y, w, h, rotation):
    """Draw ``image`` in the (x, y, w, h) box, rotated clockwise about the box centre."""
    if not rotation:
        return composite(canvas, image, x, y)
    turned = image.rotate(-rotation, resample=Image.Resampling.BICUBIC, expand=True)
    composite(canvas, turned, x+w/2-turned.width/2, y+h/2-turned.height/2)


def source_ink(document, layer):
    """Ink fraction and median ink colour (hex) of the layer's box in the source pixels."""
    import numpy as np
    x, y, w, h = (round(float(layer[k])) for k in ('x', 'y', 'w', 'h'))
    if w < 4 or h < 4:
        return 0.0, None
    crop = np.asarray(data_image(document['source']).convert('RGB').crop((x, y, x+w, y+h)), dtype=float)
    edge = np.concatenate([crop[0], crop[-1], crop[:, 0], crop[:, -1]])
    mask = np.abs(crop-np.median(edge, axis=0)).max(axis=2) > 60
    colour = None
    if mask.sum() >= 5:
        colour = '#%02x%02x%02x' % tuple(int(v) for v in np.median(crop[mask], axis=0))
    return float(mask.mean()), colour


def estimate_weight(document, layer):
    """Pick regular (400) or bold (700) by comparing the source's ink density with both renderings.

    The recognizer only fits regular weights on most hosts, so bold headlines would come back
    thin after an edit. Returns the layer's current weight when the choice is not clear.
    """
    import numpy as np
    current = layer.get('weight') or 400
    text = str(layer.get('text', ''))
    x, y, w, h = (round(float(layer[k])) for k in ('x', 'y', 'w', 'h'))
    if not text.strip() or w < 4 or h < 4:
        return current
    ink = source_ink(document, layer)[0]
    fs = max(1.0, float(layer.get('fs') or h))
    line = text.split('\n')[0]
    densities = {}
    for weight in (400, 700):
        found = find_font(layer.get('font'), weight, bool(CJK.search(text)))
        if not found:
            return current
        font = load_font(found[0], found[1], fs)
        left, top = font.getbbox(line, anchor='ls')[:2]
        sample = Image.new('L', (w, h))
        ImageDraw.Draw(sample).text((-left, -top), text.replace('\n', ' '), font=font, fill=255, anchor='ls')
        densities[weight] = float((np.asarray(sample) > 127).mean())
    if abs(densities[700]-densities[400]) < 0.01:
        return current  # no real bold face installed
    return 700 if abs(densities[700]-ink) < abs(densities[400]-ink) else 400


def draw_text(canvas, box, text, style, font_file, index=0, align='center', rotate=0.0):
    """Fit `text` (lines split on \\n) inside `box` with the measured fill and stroke; optional left align and rotation."""
    x0, y0, x1, y1 = box
    lines = [line for line in text.split('\n') if line.strip()]
    if not lines:
        return
    box_w, box_h = x1-x0, y1-y0
    line_h = box_h/len(lines)
    stroke_ratio = style['strokeWidth']/max(1.0, style.get('lineHeight') or line_h)
    stroke_fill = tuple(style['stroke'])

    def measure(size):
        font = ImageFont.truetype(font_file, size, index=index)
        sw = int(round(size*min(stroke_ratio, 0.25)))
        boxes = [font.getbbox(line, stroke_width=sw) for line in lines]
        return font, sw, boxes, max(b[2]-b[0] for b in boxes)
    size = int(line_h*0.95)
    while size > 8:
        font, sw, boxes, widest = measure(size)
        if widest <= box_w:
            break
        size -= 2
    font, sw, boxes, widest = measure(size)
    pad = sw+4
    layer = Image.new('RGBA', (box_w+2*pad, box_h+2*pad), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    for i, line in enumerate(lines):
        bbox = boxes[i]
        cy = pad+line_h*(i+0.5)
        px = pad-bbox[0] if align == 'left' else pad+box_w/2-(bbox[0]+bbox[2])/2
        kwargs = {'stroke_width': sw, 'stroke_fill': stroke_fill} if sw > 0 else {}
        draw.text((px, cy-(bbox[1]+bbox[3])/2), line, font=font, fill=tuple(style['fill']), **kwargs)
    if rotate:
        layer = layer.rotate(rotate, expand=True, resample=Image.BICUBIC)
    cx, cy = x0+box_w/2, y0+box_h/2
    canvas.alpha_composite(layer, (int(round(cx-layer.width/2)), int(round(cy-layer.height/2))))


def render_fit_text(canvas, layer, warnings):
    """Text of a layer built from a manifest: the measured fill and stroke, fitted inside its box (the PNG route's drawing)."""
    text = str(layer.get('text', ''))
    found = find_font(layer.get('font'), layer.get('weight') or 900, True)
    if not found:
        raise ValueError('No usable font found. Install Noto Sans CJK or put a font in $HOOIMGEDIT_FONTS.')
    style = {'fill': layer.get('fillRgb') or [0, 0, 0], 'stroke': layer.get('strokeRgb') or [0, 0, 0],
             'strokeWidth': float(layer.get('strokeWidth') or 0)}
    box = layer.get('fitBox') or [layer['x'], layer['y'], layer['x']+layer['w'], layer['y']+layer['h']]
    if canvas.mode != 'RGBA':
        warnings.append('canvas is not RGBA; text drawn without alpha')
    draw_text(canvas, [int(v) for v in box], text, style, found[0], found[1], layer.get('align') or 'center', float(layer.get('drawRotate') or 0))


def render_text(canvas, layer, warnings):
    text = str(layer.get('text', ''))
    if not text.strip():
        return
    if layer.get('engine') == 'fit':
        return render_fit_text(canvas, layer, warnings)
    box = layer.get('layoutBox') or layer
    x, y, w, h = (float(box[k]) for k in ('x', 'y', 'w', 'h'))
    fs0 = max(1.0, float(layer.get('fs') or h))
    line_ratio = float(layer.get('lineHeight') or 1.2)
    spacing = float(layer.get('letterSpacing') or 0)
    align = layer.get('align') or 'left'
    rotation = float(layer.get('rotation') or 0)
    original = str(layer.get('originalText') or text)
    first_original = original.split('\n')[0]
    cjk = bool(CJK.search(text+original))
    found = find_font(layer.get('font'), layer.get('weight') or 400, cjk)
    if not found:
        raise ValueError('No usable font found. Install Noto Sans CJK or put a font in $HOOIMGEDIT_FONTS.')
    path, index = found
    if cjk and not CJK_FONT_HINT.search(Path(path).name):
        warnings.append(f"Layer {layer.get('id')}: font {Path(path).name} may lack Chinese glyphs; install Noto Sans CJK.")

    # Where did the original text sit? Its ink top (at the original size) is the box top,
    # which fixes the first baseline and the left bearing for every later size.
    reference = load_font(path, index, fs0)
    left_bearing, ink_top = reference.getbbox(first_original or 'H', anchor='ls')[:2]
    baseline = y - ink_top

    single = '\n' not in original and h <= fs0*line_ratio*1.5
    size = fs0
    if layer.get('autoFit'):
        while True:
            font = load_font(path, index, size)
            lines = wrap_lines(text, font, w, spacing, wrap=not single)
            too_wide = max(measure(font, line, spacing) for line in lines) > w+0.5
            too_tall = len(lines)*size*line_ratio > max(h, size*line_ratio)*1.08
            if not (too_wide or too_tall) or size <= fs0*MIN_FIT:
                break
            size = max(fs0*MIN_FIT, size*0.95)
        if too_wide or too_tall:
            warnings.append(f"Layer {layer.get('id')}: text is still longer than its box at {round(size)}px; shorten it or widen the layer.")
        elif size < fs0:
            warnings.append(f"Layer {layer.get('id')}: font size reduced {round(fs0)}→{round(size)}px to fit the original text box.")
    else:
        font = load_font(path, index, size)
        lines = wrap_lines(text, font, w, spacing, wrap=True)

    placed = []
    for number, line in enumerate(lines):
        width = measure(font, line, spacing)
        if align == 'center':
            pen = x+w/2-width/2
        elif align == 'right':
            pen = x+w-width
        else:
            pen = x-left_bearing
        placed.append((pen, baseline+number*size*line_ratio, line))

    try:
        colour = ImageColor.getrgb(layer.get('color') or '#000000')
    except ValueError:
        colour = (0, 0, 0)
    fill = tuple(colour[:3])+(255,)

    if rotation:
        radius = math.ceil(math.hypot(w, h)/2+size*3)
        ox, oy = x+w/2-radius, y+h/2-radius
        target = Image.new('RGBA', (2*radius, 2*radius))
    else:
        ox = oy = 0
        target = canvas
    pen_draw = ImageDraw.Draw(target)
    for pen, base, line in placed:
        if spacing:
            cursor = pen-ox
            for char in line:
                pen_draw.text((cursor, base-oy), char, font=font, fill=fill, anchor='ls')
                cursor += font.getlength(char)+spacing
        elif line:
            pen_draw.text((pen-ox, base-oy), line, font=font, fill=fill, anchor='ls')
    if rotation:
        turned = target.rotate(-rotation, resample=Image.Resampling.BICUBIC)
        composite(canvas, turned, ox, oy)


def render_frame(canvas, frame):
    x, y, w, h = (round(float(frame[k])) for k in ('x', 'y', 'w', 'h'))
    if w < 1 or h < 1:
        return
    photo = data_image(frame['source'])
    fx, fy = (frame.get('focus') or (0.5, 0.5))[:2]
    zoom = max(1.0, float(frame.get('zoom') or 1.0))
    scale = max(w/photo.width, h/photo.height)  # object-fit: cover, then zoomed about the focus point like the editor does
    iw, ih = photo.width*scale, photo.height*scale
    left, top = (w-iw)*fx, (h-ih)*fy
    left, top = fx*w+zoom*(left-fx*w), fy*h+zoom*(top-fy*h)
    fitted = photo.resize((max(1, round(iw*zoom)), max(1, round(ih*zoom))), Image.Resampling.LANCZOS)
    tile = Image.new('RGBA', (w, h))
    tile.paste(fitted, (round(left), round(top)))
    if frame.get('alphaMask'):
        mask = data_image(frame['alphaMask']).resize((w, h), Image.Resampling.BILINEAR)
        tile.putalpha(ImageChops.multiply(tile.getchannel('A'), mask.getchannel('A')))
    if frame.get('borderOverlay'):
        tile = Image.alpha_composite(tile, data_image(frame['borderOverlay']).resize((w, h), Image.Resampling.BILINEAR))
    place(canvas, tile, x, y, w, h, float(frame.get('rotation') or 0))


def render_document(document):
    """Return (png_bytes, warnings) for the document's current layers."""
    warnings = []
    canvas = data_image(document['source'])
    layers = list(document.get('layers', []))
    frames = list(document.get('imageFrames', []))
    frame_ids = {id(frame) for frame in frames}
    changed = [item for item in layers+frames if item.get('changed')]
    for item in changed:
        if item.get('patch'):
            px, py = item.get('px', item['x']), item.get('py', item['y'])
            pw, ph = round(item.get('pw', item['w'])), round(item.get('ph', item['h']))
            patch = data_image(item['patch'])
            if patch.size != (pw, ph) and pw > 0 and ph > 0:
                patch = patch.resize((pw, ph), Image.Resampling.LANCZOS)
            composite(canvas, patch, px, py)
    for item in changed:
        if id(item) in frame_ids:
            render_frame(canvas, item)
        else:
            render_text(canvas, item, warnings)
    out = io.BytesIO()
    canvas.convert('RGB').save(out, format='PNG')
    return out.getvalue(), warnings
