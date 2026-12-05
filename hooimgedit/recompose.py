"""Recompose a poster from a short manifest written by the host AI.

The AI only says WHAT is WHERE (a rough box per subject, a box + new string per text);
this module turns that into pixels with no further model calls:

  subjects  -> pixel-accurate cut-out (saliency prior + sticker-outline cue + GrabCut)
  texts     -> old lettering measured (fill, stroke, width) and erased, new lettering drawn in that style
  background-> optional replacement image, cover-fitted behind the subjects
"""
import hashlib
import io
import urllib.request
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

MODEL_URL = 'https://github.com/danielgatis/rembg/releases/download/v0.0.0/silueta.onnx'
MODEL_SHA256 = '75da6c8d2f8096ec743d071951be73b4a8bc7b3e51d9a6625d63644f90ffeedb'  # 44 MB
MODEL_SIZE = 44173029


class ManifestError(ValueError):
    pass


# ---------- subject cut-out ----------

def ensure_model(data_dir, download=True):
    """Return the path of the saliency model, downloading it once (44 MB) if allowed."""
    path = Path(data_dir) / 'models' / 'silueta.onnx'
    if path.is_file() and path.stat().st_size == MODEL_SIZE:
        return path
    if not download:
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(MODEL_URL, timeout=120) as response:
        blob = response.read()
    if hashlib.sha256(blob).hexdigest() != MODEL_SHA256:
        raise ManifestError('Downloaded model failed its checksum; refusing to use it')
    path.write_bytes(blob)
    return path


def saliency(img_bgr, model_path):
    """Soft 0..1 map of salient things; coarse, used only as a prior for GrabCut."""
    import onnxruntime as ort
    h, w = img_bgr.shape[:2]
    session = ort.InferenceSession(str(model_path), providers=['CPUExecutionProvider'])
    x = cv2.cvtColor(cv2.resize(img_bgr, (320, 320), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype('float32')/255
    x = ((x-[0.485, 0.456, 0.406])/[0.229, 0.224, 0.225]).transpose(2, 0, 1)[None].astype('float32')
    out = session.run(None, {session.get_inputs()[0].name: x})[0][0, 0]
    out = (out-out.min())/(out.max()-out.min()+1e-8)
    return cv2.resize(out, (w, h), interpolation=cv2.INTER_CUBIC)


def outline_hull(img_bgr):
    """Filled regions enclosed by white sticker outlines (common in AI-made posters)."""
    white = ((img_bgr > 235).all(2)).astype('uint8')*255
    closed = cv2.morphologyEx(white, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))
    contours, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    hull = np.zeros(img_bgr.shape[:2], np.uint8)
    for contour in contours:
        if cv2.contourArea(contour) > 1500:
            cv2.drawContours(hull, [contour], -1, 255, -1)
    return hull


def clamp_box(box, w, h):
    if not isinstance(box, (list, tuple)) or len(box) != 4:
        raise ManifestError('A box must be [x0, y0, x1, y1]')
    x0, y0, x1, y1 = [int(round(v)) for v in box]
    x0, x1 = sorted((max(0, min(w, x0)), max(0, min(w, x1))))
    y0, y1 = sorted((max(0, min(h, y0)), max(0, min(h, y1))))
    if x1-x0 < 8 or y1-y0 < 8:
        raise ManifestError(f'Box {box} is empty or outside the image ({w}x{h})')
    return x0, y0, x1, y1


def rect_cut(img_bgr, box, iters=6, pad=8):
    x0, y0, x1, y1 = box
    roi = img_bgr[y0:y1, x0:x1]
    labels = np.zeros(roi.shape[:2], np.uint8)
    pad = min(pad, roi.shape[0]//4, roi.shape[1]//4)
    cv2.setRNGSeed(1)
    cv2.grabCut(roi, labels, (pad, pad, roi.shape[1]-2*pad, roi.shape[0]-2*pad),
                np.zeros((1, 65)), np.zeros((1, 65)), iters, cv2.GC_INIT_WITH_RECT)
    out = np.zeros(img_bgr.shape[:2], np.uint8)
    out[y0:y1, x0:x1] = np.where((labels == 1) | (labels == 3), 255, 0)
    return out


def color_cut(img_bgr, box, iters=6):
    """Thin dark-green things (branches) that saliency ignores: seed from hue, in its own GrabCut so the
    green does not leak into the colour model of the other subjects."""
    h, w = img_bgr.shape[:2]
    x0, y0, x1, y1 = box
    region = np.zeros((h, w), bool)
    region[y0:y1, x0:x1] = True
    hsv = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    green = ((hsv[..., 0] > 35) & (hsv[..., 0] < 90) & (hsv[..., 1] > 60) & (hsv[..., 2] < 170) & region).astype('uint8')
    if green.sum() < 200:
        return rect_cut(img_bgr, box, iters)
    labels = np.full((h, w), cv2.GC_BGD, np.uint8)
    labels[region] = cv2.GC_PR_BGD
    labels[(cv2.dilate(green, np.ones((15, 15), np.uint8)) > 0) & region] = cv2.GC_PR_FGD
    labels[cv2.erode(green, np.ones((3, 3), np.uint8)) > 0] = cv2.GC_FGD
    cv2.setRNGSeed(1)
    cv2.grabCut(img_bgr, labels, None, np.zeros((1, 65)), np.zeros((1, 65)), iters, cv2.GC_INIT_WITH_MASK)
    return np.where((labels == cv2.GC_FGD) | (labels == cv2.GC_PR_FGD), 255, 0).astype('uint8')


def extract_subjects(img_bgr, subjects, prior=None, iters=6):
    """subjects: [{'box': [...], 'mode': 'auto'|'rect'}]. 'rect' skips the prior (for things it misses, e.g. trees)."""
    h, w = img_bgr.shape[:2]
    prior = np.zeros((h, w), np.float32) if prior is None else prior
    labels = np.full((h, w), cv2.GC_BGD, np.uint8)
    hull = outline_hull(img_bgr)
    rects, colors, seeded = [], [], False
    for subject in subjects:
        box = clamp_box(subject['box'], w, h)
        if subject.get('mode') == 'color':
            colors.append(box)
            continue
        if subject.get('mode') == 'rect' or prior.max() == 0:
            rects.append(box)
            continue
        x0, y0, x1, y1 = box
        region = np.zeros((h, w), bool)
        region[y0:y1, x0:x1] = True
        labels[region] = cv2.GC_PR_BGD
        labels[region & (prior > 0.35)] = cv2.GC_PR_FGD
        labels[region & (hull > 0)] = cv2.GC_PR_FGD
        labels[cv2.erode(((prior > 0.85) & region).astype('uint8'), np.ones((25, 25), np.uint8)) > 0] = cv2.GC_FGD
        seeded = True
    for subject in subjects:
        for hole in subject.get('exclude') or []:
            ex0, ey0, ex1, ey1 = clamp_box(hole, w, h)
            labels[ey0:ey1, ex0:ex1] = cv2.GC_BGD     # the host AI saw a leftover of the old background here
    mask = np.zeros((h, w), np.uint8)
    if seeded:
        cv2.setRNGSeed(1)
        cv2.grabCut(img_bgr, labels, None, np.zeros((1, 65)), np.zeros((1, 65)), iters, cv2.GC_INIT_WITH_MASK)
        mask = np.where((labels == cv2.GC_FGD) | (labels == cv2.GC_PR_FGD), 255, 0).astype('uint8')
    for box in rects:
        mask = cv2.bitwise_or(mask, rect_cut(img_bgr, box, iters))
    for box in colors:
        mask = cv2.bitwise_or(mask, color_cut(img_bgr, box, iters))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    count, lab, stats, _ = cv2.connectedComponentsWithStats(mask)
    keep = np.zeros_like(mask)
    for i in range(1, count):
        if stats[i, 4] > 2500:
            keep[lab == i] = 255
    return keep


def soft_alpha(mask):
    return cv2.GaussianBlur(cv2.erode(mask, np.ones((3, 3), np.uint8)), (0, 0), 1.2).astype('float32')/255


# ---------- text: measure, erase, redraw ----------

def measure_text_style(img_bgr, box):
    """Measure the lettering inside a tight box: fill colour, stroke colour, stroke width, text mask."""
    h, w = img_bgr.shape[:2]
    x0, y0, x1, y1 = box
    ring = 14
    ox0, oy0, ox1, oy1 = max(0, x0-ring), max(0, y0-ring), min(w, x1+ring), min(h, y1+ring)
    outer = img_bgr[oy0:oy1, ox0:ox1]
    around = np.ones(outer.shape[:2], bool)
    around[y0-oy0:y1-oy0, x0-ox0:x1-ox0] = False
    backdrop = np.median(outer[around], axis=0) if around.any() else np.median(outer.reshape(-1, 3), axis=0)
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB).astype('float32')
    back_lab = cv2.cvtColor(np.uint8([[backdrop]]), cv2.COLOR_BGR2LAB).astype('float32')[0, 0]
    distance = np.linalg.norm(lab-back_lab, axis=2)
    text = np.zeros((h, w), np.uint8)
    text[y0:y1, x0:x1] = (distance[y0:y1, x0:x1] > 28).astype('uint8')*255
    text = cv2.morphologyEx(text, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    if text.sum() == 0:
        raise ManifestError('No lettering found in the text box; give a tighter box around the old text')
    interior = cv2.erode(text, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    pixels = img_bgr[interior > 0] if (interior > 0).sum() > 50 else img_bgr[text > 0]
    fill = np.median(pixels, axis=0)
    fill_lab = cv2.cvtColor(np.uint8([[fill]]), cv2.COLOR_BGR2LAB).astype('float32')[0, 0]
    is_fill = (np.linalg.norm(lab-fill_lab, axis=2) < 30) & (text > 0)
    rim = (text > 0) & ~is_fill
    stroke_pixels = img_bgr[rim]
    if len(stroke_pixels) > 200:
        sample = stroke_pixels[::max(1, len(stroke_pixels)//4000)].astype('float32')
        _, label, centers = cv2.kmeans(sample, 2, None, (cv2.TERM_CRITERIA_EPS+cv2.TERM_CRITERIA_MAX_ITER, 20, 0.5), 3, cv2.KMEANS_PP_CENTERS)
        stroke = centers[np.bincount(label.ravel()).argmax()]      # the dominant rim colour, not a blend of fill and backdrop
    else:
        stroke = fill*0.25
    contours, _ = cv2.findContours(is_fill.astype('uint8'), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    perimeter = sum(cv2.arcLength(c, True) for c in contours) or 1.0
    width = float(np.clip(rim.sum()/perimeter, 0, 24))
    return {'fill': [int(v) for v in fill[::-1]], 'stroke': [int(v) for v in stroke[::-1]],
            'strokeWidth': round(width, 1), 'lineHeight': y1-y0, 'mask': text}


def erase(img_bgr, mask):
    grown = cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    return cv2.inpaint(img_bgr, grown, 5, cv2.INPAINT_TELEA)


def draw_text(canvas, box, text, style, font_file, index=0):
    """Fit `text` (lines split on \\n) inside `box`, centred, with the measured fill and stroke."""
    x0, y0, x1, y1 = box
    lines = [line for line in text.split('\n') if line.strip()]
    if not lines:
        return
    box_w, box_h = x1-x0, y1-y0
    stroke_ratio = style['strokeWidth']/max(1.0, style.get('lineHeight') or box_h/len(lines))
    size = int(box_h/len(lines)*0.95)
    while size > 8:
        font = ImageFont.truetype(font_file, size, index=index)
        sw = int(round(size*min(stroke_ratio, 0.25)))
        widest = max(font.getbbox(line, stroke_width=sw)[2]-font.getbbox(line, stroke_width=sw)[0] for line in lines)
        if widest <= box_w:
            break
        size -= 2
    font = ImageFont.truetype(font_file, size, index=index)
    sw = int(round(size*min(stroke_ratio, 0.25)))
    layer = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    line_h = box_h/len(lines)
    for i, line in enumerate(lines):
        bbox = font.getbbox(line, stroke_width=sw)
        cx = x0+box_w/2
        cy = y0+line_h*(i+0.5)
        draw.text((cx-(bbox[0]+bbox[2])/2, cy-(bbox[1]+bbox[3])/2), line, font=font, fill=tuple(style['fill']),
                  stroke_width=sw, stroke_fill=tuple(style['stroke']))
    canvas.alpha_composite(layer)


def cover(image_bgr, width, height, focus=(0.5, 0.5), zoom=1.0):
    """Fill width x height; focus (0..1, 0..1) picks which part of the photo stays in frame, zoom>1 moves closer."""
    h, w = image_bgr.shape[:2]
    scale = max(width/w, height/h)*max(1.0, float(zoom))
    resized = cv2.resize(image_bgr, (int(np.ceil(w*scale)), int(np.ceil(h*scale))), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    fx, fy = [min(1.0, max(0.0, float(v))) for v in focus]
    top, left = int(round((resized.shape[0]-height)*fy)), int(round((resized.shape[1]-width)*fx))
    return resized[top:top+height, left:left+width]


# ---------- decor: lift small doodles into sprites, keep them or re-scatter them ----------

def find_sprites(img_bgr, source, keep_out, min_area=30, max_area=6000, max_side=220):
    """Thin doodles (sparks, snowflakes, flames) differ from the smooth backdrop; return [(x, y, rgba_array)]."""
    h, w = img_bgr.shape[:2]
    x0, y0, x1, y1 = source
    backdrop = cv2.medianBlur(img_bgr, 41)     # strokes thinner than ~20 px vanish, so this is the paper without them
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB).astype('float32')
    diff = np.linalg.norm(lab-cv2.cvtColor(backdrop, cv2.COLOR_BGR2LAB).astype('float32'), axis=2)
    region = np.zeros((h, w), bool)
    region[y0:y1, x0:x1] = True
    blocked = cv2.dilate(keep_out, np.ones((9, 9), np.uint8)) > 0
    found = (diff > 24) & region & ~blocked
    found = cv2.morphologyEx(found.astype('uint8'), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(cv2.dilate(found, np.ones((7, 7), np.uint8)))
    alpha_all = np.clip((diff-16)/22, 0, 1)*(found > 0)
    sprites = []
    for i in range(1, count):
        x, y, cw, ch, area = stats[i]
        if area < min_area or area > max_area or max(cw, ch) > max_side:
            continue
        pad = 3
        ax0, ay0, ax1, ay1 = max(0, x-pad), max(0, y-pad), min(w, x+cw+pad), min(h, y+ch+pad)
        a = alpha_all[ay0:ay1, ax0:ax1].astype('float32')
        a = cv2.GaussianBlur(a, (0, 0), 0.8)
        color = img_bgr[ay0:ay1, ax0:ax1].astype('float32')
        base = backdrop[ay0:ay1, ax0:ax1].astype('float32')
        safe = np.maximum(a[..., None], 0.25)
        color = np.clip((color-(1-a[..., None])*base)/safe, 0, 255)       # remove the old backdrop from soft edges
        sprites.append((ax0, ay0, np.dstack([color[..., ::-1], a*255]).astype('uint8')))
    return sprites


def place_decor(canvas, sprites, item, avoid, rng):
    """keep: paste where they were. scatter: re-place the same sprites at random in item['area'], away from `avoid`."""
    w, h = canvas.size
    if item.get('mode', 'keep') == 'keep':
        for x, y, rgba in sprites:
            canvas.alpha_composite(Image.fromarray(rgba, 'RGBA'), (int(x), int(y)))
        return len(sprites)
    ax0, ay0, ax1, ay1 = clamp_box(item['area'], w, h)
    lo, hi = item.get('scale', [0.8, 1.25])
    r0, r1 = item.get('rotate', [-25, 25])
    placed, boxes = 0, []
    for _ in range(int(item.get('count', len(sprites)))):
        for _attempt in range(30):
            _, _, rgba = sprites[rng.integers(len(sprites))]
            image = Image.fromarray(rgba, 'RGBA')
            factor = rng.uniform(lo, hi)
            image = image.resize((max(2, int(image.width*factor)), max(2, int(image.height*factor))), Image.LANCZOS)
            image = image.rotate(rng.uniform(r0, r1), expand=True, resample=Image.BICUBIC)
            if ax1-ax0 <= image.width or ay1-ay0 <= image.height:
                continue
            x = int(rng.integers(ax0, ax1-image.width))
            y = int(rng.integers(ay0, ay1-image.height))
            spot = (x-6, y-6, x+image.width+6, y+image.height+6)
            if avoid[max(0, spot[1]):spot[3], max(0, spot[0]):spot[2]].any():
                continue
            if any(not (spot[2] < b[0] or spot[0] > b[2] or spot[3] < b[1] or spot[1] > b[3]) for b in boxes):
                continue
            canvas.alpha_composite(image, (x, y))
            boxes.append(spot)
            placed += 1
            break
    return placed


# ---------- outline: redraw a sticker edge from a (new) subject shape ----------

def parse_color(value):
    if isinstance(value, str) and value.startswith('#') and len(value) == 7:
        return tuple(int(value[i:i+2], 16) for i in (1, 3, 5))
    if isinstance(value, (list, tuple)) and len(value) == 3:
        return tuple(int(v) for v in value)
    raise ManifestError('Colours are "#rrggbb" or [r, g, b]')


def add_outline(base_bgr, mask, width=7, color='#ffffff', inner=None):
    """White sticker ring around the mask plus an optional thin inner line. Follows whatever shape the mask has."""
    ring = (cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*width+1, 2*width+1))) > 0) & (mask == 0)
    out = base_bgr.astype('float32')
    soft = cv2.GaussianBlur(ring.astype('float32'), (0, 0), 0.9)[..., None]
    out = out*(1-soft)+np.array(parse_color(color)[::-1], 'float32')*soft
    if inner:
        offset, line = int(inner.get('offset', 4)), int(inner.get('width', 2))
        edge = (cv2.erode(mask, np.ones((2*offset+1,)*2, np.uint8)) > 0) & ~(cv2.erode(mask, np.ones((2*(offset+line)+1,)*2, np.uint8)) > 0)
        # the line sits inside the shape, so it must be drawn on top of the subject pixels
        soft2 = cv2.GaussianBlur(edge.astype('float32'), (0, 0), 0.7)[..., None]
        out = out*(1-soft2)+np.array(parse_color(inner.get('color', '#d9534f'))[::-1], 'float32')*soft2
    return out.clip(0, 255).astype('uint8')


# ---------- the whole job ----------

def recompose(source_path, manifest, data_dir, find_font):
    """Returns (png_bytes, report). manifest keys: subjects, texts, background, decor, outline."""
    img = cv2.imread(str(source_path))
    if img is None:
        raise ManifestError('Cannot read the poster image')
    h, w = img.shape[:2]
    warnings, report = [], {'subjects': [], 'texts': []}
    subjects = manifest.get('subjects') or []
    texts = manifest.get('texts') or []
    decor = manifest.get('decor') or []
    background = manifest.get('background')
    if not (subjects or texts or background):
        raise ManifestError('Give at least one of: subjects, texts, background')
    if background and not subjects:
        raise ManifestError('Replacing the background needs subjects to keep: give a box for each')

    mask = None
    if subjects:
        prior = None
        if any(s.get('mode') not in ('rect', 'color') for s in subjects):
            try:
                prior = saliency(img, ensure_model(data_dir))
            except Exception as error:  # no onnxruntime, offline, bad checksum: degrade, do not fail
                warnings.append(f'Saliency model unavailable ({type(error).__name__}: {error}); '
                                'using box-only cut-out, edges will be rougher. pip install onnxruntime to enable it.')
        mask = extract_subjects(img, subjects, prior)
        report['subjects'] = [{'box': s['box'], 'mode': s.get('mode', 'auto')} for s in subjects]
        report['subjectArea'] = round(float((mask > 0).mean()), 3)
        if report['subjectArea'] < 0.01:
            warnings.append('Cut-out is almost empty; check the subject boxes')

    styles = []
    for item in texts:
        box = clamp_box(item['box'], w, h)
        style_box = clamp_box(item['styleBox'], w, h) if item.get('styleBox') else box
        style = measure_text_style(img, style_box)
        style['eraseMask'] = style['mask'] if style_box == box else measure_text_style(img, box)['mask']
        place = clamp_box(item['place'], w, h) if item.get('place') else box
        styles.append((place, item['text'], style))
        report['texts'].append({'box': list(box), 'styleBox': list(style_box), 'place': list(place), 'text': item['text'],
                                'fill': style['fill'], 'stroke': style['stroke'], 'strokeWidth': style['strokeWidth']})

    if background:
        spec = background if isinstance(background, dict) else {'path': background}
        scene = cv2.imread(str(Path(spec['path']).expanduser()))
        if scene is None:
            raise ManifestError('Cannot read the background image')
        base = cover(scene, w, h, spec.get('focus', (0.5, 0.5)), spec.get('zoom', 1.0))
    else:
        base = img.copy()
        for _, _, style in styles:
            base = erase(base, style['eraseMask'])

    old_text = np.zeros((h, w), np.uint8)
    for _, _, style in styles:
        old_text = cv2.bitwise_or(old_text, style['eraseMask'])
    keep_out = old_text if mask is None else cv2.bitwise_or(old_text, mask)
    canvas = Image.fromarray(cv2.cvtColor(base, cv2.COLOR_BGR2RGB)).convert('RGBA')

    # decor goes under the subjects so a spark never sits on a face
    avoid = np.zeros((h, w), np.uint8)
    for place, _, _ in styles:
        avoid[place[1]:place[3], place[0]:place[2]] = 1
    if mask is not None:
        avoid = cv2.bitwise_or(avoid, (cv2.dilate(mask, np.ones((9, 9), np.uint8)) > 0).astype('uint8'))
    rng = np.random.default_rng(int(manifest.get('seed', 7)))
    report['decor'] = []
    for item in decor:
        sprites = find_sprites(img, clamp_box(item['source'], w, h), keep_out)
        if not sprites:
            warnings.append('Decor: nothing found inside the source box')
            continue
        report['decor'].append({'found': len(sprites), 'placed': place_decor(canvas, sprites, item, avoid, rng), 'mode': item.get('mode', 'keep')})

    if mask is not None:
        arr = cv2.cvtColor(np.array(canvas.convert('RGB')), cv2.COLOR_RGB2BGR)
        alpha = soft_alpha(mask)[..., None]
        arr = (arr*(1-alpha)+img*alpha).astype('uint8')
        outline = manifest.get('outline')
        if outline:
            arr = add_outline(arr, mask, int(outline.get('width', 7)), outline.get('color', '#ffffff'), outline.get('inner'))
        canvas = Image.fromarray(cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)).convert('RGBA')

    if styles:
        font = find_font('Noto Sans CJK SC', 900, True)
        if not font:
            raise ManifestError('No CJK-capable font found; set HOOIMGEDIT_FONTS')
        for place, text, style in styles:
            draw_text(canvas, place, text, style, font[0], font[1])
    out = io.BytesIO()
    canvas.convert('RGB').save(out, format='PNG')
    return out.getvalue(), {**report, 'warnings': warnings}
