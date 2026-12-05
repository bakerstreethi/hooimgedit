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


def extract_subjects(img_bgr, subjects, prior=None, iters=6):
    """subjects: [{'box': [...], 'mode': 'auto'|'rect'}]. 'rect' skips the prior (for things it misses, e.g. trees)."""
    h, w = img_bgr.shape[:2]
    prior = np.zeros((h, w), np.float32) if prior is None else prior
    labels = np.full((h, w), cv2.GC_BGD, np.uint8)
    hull = outline_hull(img_bgr)
    rects, seeded = [], False
    for subject in subjects:
        box = clamp_box(subject['box'], w, h)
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
    mask = np.zeros((h, w), np.uint8)
    if seeded:
        cv2.setRNGSeed(1)
        cv2.grabCut(img_bgr, labels, None, np.zeros((1, 65)), np.zeros((1, 65)), iters, cv2.GC_INIT_WITH_MASK)
        mask = np.where((labels == cv2.GC_FGD) | (labels == cv2.GC_PR_FGD), 255, 0).astype('uint8')
    for box in rects:
        mask = cv2.bitwise_or(mask, rect_cut(img_bgr, box, iters))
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
    stroke = np.median(stroke_pixels, axis=0) if len(stroke_pixels) > 50 else fill*0.25
    contours, _ = cv2.findContours(is_fill.astype('uint8'), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    perimeter = sum(cv2.arcLength(c, True) for c in contours) or 1.0
    width = float(np.clip(rim.sum()/perimeter, 0, 24))
    return {'fill': [int(v) for v in fill[::-1]], 'stroke': [int(v) for v in stroke[::-1]],
            'strokeWidth': round(width, 1), 'mask': text}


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
    stroke_ratio = style['strokeWidth']/max(1.0, box_h/len(lines))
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


def cover(image_bgr, width, height):
    h, w = image_bgr.shape[:2]
    scale = max(width/w, height/h)
    resized = cv2.resize(image_bgr, (int(np.ceil(w*scale)), int(np.ceil(h*scale))), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    top, left = (resized.shape[0]-height)//2, (resized.shape[1]-width)//2
    return resized[top:top+height, left:left+width]


# ---------- the whole job ----------

def recompose(source_path, manifest, data_dir, find_font):
    """Returns (png_bytes, report). manifest keys: subjects, texts, background (path), keepSubjects."""
    img = cv2.imread(str(source_path))
    if img is None:
        raise ManifestError('Cannot read the poster image')
    h, w = img.shape[:2]
    warnings, report = [], {'subjects': [], 'texts': []}
    subjects = manifest.get('subjects') or []
    texts = manifest.get('texts') or []
    background = manifest.get('background')
    if not (subjects or texts or background):
        raise ManifestError('Give at least one of: subjects, texts, background')
    if background and not subjects:
        raise ManifestError('Replacing the background needs subjects to keep: give a box for each')

    mask = None
    if subjects:
        prior = None
        needs_prior = any(s.get('mode') != 'rect' for s in subjects)
        if needs_prior:
            try:
                model = ensure_model(data_dir)
                prior = saliency(img, model)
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
        style = measure_text_style(img, box)
        styles.append((clamp_box(item['place'], w, h) if item.get('place') else box, item['text'], style))
        report['texts'].append({'box': list(box), 'place': list(styles[-1][0]), 'text': item['text'], 'fill': style['fill'],
                                'stroke': style['stroke'], 'strokeWidth': style['strokeWidth']})

    if background:
        scene = cv2.imread(str(Path(background).expanduser()))
        if scene is None:
            raise ManifestError('Cannot read the background image')
        base = cover(scene, w, h)
    else:
        base = img.copy()
        for _, _, style in styles:
            base = erase(base, style['mask'])
    if mask is not None:
        alpha = soft_alpha(mask)[..., None]
        base = (base*(1-alpha)+img*alpha).astype('uint8')

    canvas = Image.fromarray(cv2.cvtColor(base, cv2.COLOR_BGR2RGB)).convert('RGBA')
    if styles:
        font = find_font('Noto Sans CJK SC', 900, True)
        if not font:
            raise ManifestError('No CJK-capable font found; set HOOIMGEDIT_FONTS')
        for box, text, style in styles:
            draw_text(canvas, box, text, style, font[0], font[1])
    out = io.BytesIO()
    canvas.convert('RGB').save(out, format='PNG')
    return out.getvalue(), {**report, 'warnings': warnings}
