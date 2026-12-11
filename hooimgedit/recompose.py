"""Recompose a poster from a short manifest written by the host AI.

The AI only says WHAT is WHERE (a rough box per subject, a box + new string per text);
this module turns that into pixels with no further model calls:

  subjects  -> pixel-accurate cut-out (saliency prior + sticker-outline cue + GrabCut)
  texts     -> old lettering measured (fill, stroke, width) and erased, new lettering drawn in that style
  background-> optional replacement image, cover-fitted behind the subjects
"""
import base64
import os
import hashlib
import io
import urllib.request
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .render import draw_text   # one text drawing routine for the PNG route and the layer document

MODEL_URL = 'https://github.com/danielgatis/rembg/releases/download/v0.0.0/silueta.onnx'
MODEL_SHA256 = '75da6c8d2f8096ec743d071951be73b4a8bc7b3e51d9a6625d63644f90ffeedb'  # 44 MB
MODEL_SIZE = 44173029


class ManifestError(ValueError):
    pass


ELEMENT_ACTIONS = ('text', 'image', 'cutout', 'keep', 'background')


def normalize_manifest(manifest):
    """Accept the general `elements` list and turn it into the classic groups. Idempotent.

    The AI looks at the picture, names whatever it sees (a free `label`: "woman in a red coat", "cat", "doodle sparks",
    "hand-drawn title") and says what to do with it (`action`):
      text        real text to retype (needs box; add "stylised": true for hand-drawn / outlined lettering, which then
                  becomes a movable picture instead, because plain type cannot imitate it)
      image       a picture area that can be replaced (polygon, or box)
      cutout      a thing to lift out as its own movable layer; the spot it leaves is filled from its surroundings (box)
      background  the rest of the picture, whatever is left unlisted (no box needed)
      keep        accepted for old manifests: with a box it is treated as a cutout
    Nothing here knows what a person, an animal or a tree is: the AI decides, the engine only cuts and measures."""
    if not isinstance(manifest, dict) or 'elements' not in manifest:
        return manifest
    elements = manifest['elements']
    if not isinstance(elements, list):
        raise ManifestError('elements must be a list')
    out = {k: v for k, v in manifest.items() if k != 'elements'}
    groups = {g: list(out.get(g) or []) for g in ('texts', 'photos', 'subjects', 'cutouts')}
    notes = list(out.get('notes') or [])
    for i, el in enumerate(elements):
        if not isinstance(el, dict):
            raise ManifestError(f'elements[{i}] must be an object')
        action = str(el.get('action') or '').lower()
        label = str(el.get('label') or action)
        rest = {k: v for k, v in el.items() if k not in ('action', 'label', 'kind', 'stylised', 'note')}
        if action == 'keep' and ('box' in rest or 'polygon' in rest):
            action = 'cutout'          # a thing with a position is a layer; only box-less entries are plan notes
        if action in ('keep', 'background'):
            continue
        if action not in ELEMENT_ACTIONS:
            raise ManifestError(f"elements[{i}].action must be one of {', '.join(ELEMENT_ACTIONS)} (got {action!r})")
        if 'box' not in rest and 'polygon' not in rest:
            raise ManifestError(f'elements[{i}] ({label}) needs a box or a polygon')
        if action == 'text':
            if el.get('stylised'):
                groups['cutouts'].append({'label': label, 'box': rest['box']})
                notes.append(f'"{label}" is stylised lettering: kept as a movable picture, not retyped')
            else:
                groups['texts'].append(rest)
        elif action == 'image':
            if 'polygon' not in rest:
                x0, y0, x1, y1 = rest.pop('box')
                rest['polygon'] = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
            else:
                rest.pop('box', None)
            groups['photos'].append(rest)
        else:
            if 'box' not in rest:
                xs = [p[0] for p in rest['polygon']]
                ys = [p[1] for p in rest['polygon']]
                rest['box'] = [min(xs), min(ys), max(xs), max(ys)]
            rest.pop('polygon', None)
            groups['cutouts'].append({'label': label, **rest})
    out.update(groups)
    if notes:
        out['notes'] = notes
    return out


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


_SESSIONS = {}
GRABCUT_SIDE = 600      # longest side GrabCut works at


SALIENCY_NEEDS_MB = 900      # measured: one run peaks at about 520 MB, and the server needs room beside it


def memory_limit_mb():
    """The container's memory limit in MB, or None when it has none (or cannot be read)."""
    for path in ('/sys/fs/cgroup/memory.max', '/sys/fs/cgroup/memory/memory.limit_in_bytes'):
        try:
            raw = Path(path).read_text().strip()
        except OSError:
            continue
        if raw.isdigit() and int(raw) < 1 << 50:
            return int(raw)//(1 << 20)
    return None


def saliency_allowed():
    """The cut-out model needs about half a GB while it runs. On a small server (512 MB) it would get the whole service killed
    (a 502 for everyone), so there the cut-out falls back to the box only. HOOIMGEDIT_SALIENCY=on|off overrides."""
    setting = os.environ.get('HOOIMGEDIT_SALIENCY', '').lower()
    if setting in ('on', '1', 'true'):
        return True
    if setting in ('off', '0', 'false'):
        return False
    limit = memory_limit_mb()
    return limit is None or limit >= SALIENCY_NEEDS_MB


LOW_MEMORY_MODEL = Path(__file__).resolve().parent/'models'/'u2netp_224.onnx'     # 4.5 MB U2-Net-P at 224 px (Apache-2.0); peak about 220 MB


def saliency(img_bgr, model_path):
    """Soft 0..1 map of salient things; coarse, used only as a prior for GrabCut.

    A server with under 900 MB uses the small model (coarser prior, GrabCut still refines the edge) instead of dropping to a plain box."""
    import onnxruntime as ort
    h, w = img_bgr.shape[:2]
    if saliency_allowed():
        path, side = str(model_path), 320
    elif LOW_MEMORY_MODEL.is_file() and os.environ.get('HOOIMGEDIT_SALIENCY', '').lower() not in ('off', '0', 'false'):
        path, side = str(LOW_MEMORY_MODEL), 224
    else:
        raise MemoryError(f'this server has {memory_limit_mb()} MB of memory and the cut-out model needs about 0.5 GB while it runs; '
                          'set HOOIMGEDIT_SALIENCY=on to force it, or use a 1 GB+ server')
    session = _SESSIONS.get(path)
    if session is None:
        options = ort.SessionOptions()
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False
        options.intra_op_num_threads = 1
        session = _SESSIONS[path] = ort.InferenceSession(path, sess_options=options, providers=['CPUExecutionProvider'])
    x = cv2.cvtColor(cv2.resize(img_bgr, (side, side), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype('float32')/255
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


SMALL_BOX = 90000          # px area: logos, icons, stickers, tape; people and scenes are bigger


def backdrop_cut(img_bgr, box, tolerance=24):
    """For small flat things without the model: the backdrop is the colour around the edge of the box, the thing is whatever differs
    from it. Gaps in line art are closed and the outer shape is filled."""
    h, w = img_bgr.shape[:2]
    x0, y0, x1, y1 = box
    roi = img_bgr[y0:y1, x0:x1]
    if roi.shape[0] < 8 or roi.shape[1] < 8:
        return np.zeros((h, w), np.uint8)
    lab = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB).astype('float32')
    ring = np.concatenate([lab[:3].reshape(-1, 3), lab[-3:].reshape(-1, 3), lab[:, :3].reshape(-1, 3), lab[:, -3:].reshape(-1, 3)])
    backdrop = np.median(ring, axis=0)
    diff = (np.linalg.norm(lab-backdrop, axis=2) > tolerance).astype('uint8')*255
    diff = cv2.morphologyEx(diff, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7)))
    contours, _ = cv2.findContours(diff, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = np.zeros((h, w), np.uint8)
    local = np.zeros(diff.shape, np.uint8)
    keep = [c for c in contours if cv2.contourArea(c) >= 0.01*diff.size]
    if keep:
        cv2.drawContours(local, keep, -1, 255, -1)
        if local.mean() > 0.92*255:          # the whole box differs from its rim: nothing separable
            return out
        out[y0:y1, x0:x1] = local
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


def paper_cut(img_bgr, box, paper_bgr, tolerance=30):
    """Paper labels and tags: whatever in the box is paper-coloured, lettering holes filled, biggest piece only."""
    h, w = img_bgr.shape[:2]
    x0, y0, x1, y1 = box
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB).astype('float32')
    paper_lab = cv2.cvtColor(np.uint8([[paper_bgr]]), cv2.COLOR_BGR2LAB).astype('float32')[0, 0]
    near = np.zeros((h, w), np.uint8)
    near[y0:y1, x0:x1] = (np.linalg.norm(lab[y0:y1, x0:x1]-paper_lab, axis=2) < tolerance).astype('uint8')*255
    near = cv2.morphologyEx(near, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)))
    contours, _ = cv2.findContours(near, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = np.zeros((h, w), np.uint8)
    if contours:
        cv2.drawContours(out, [max(contours, key=cv2.contourArea)], -1, 255, -1)       # filled: lettering holes included
    return out


def extract_subjects(img_bgr, subjects, prior=None, iters=6, paper=None):
    """subjects: [{'box': [...], 'mode': 'auto'|'rect'}]. 'rect' skips the prior (for things it misses, e.g. trees)."""
    h, w = img_bgr.shape[:2]
    prior = np.zeros((h, w), np.float32) if prior is None else prior
    labels = np.full((h, w), cv2.GC_BGD, np.uint8)
    hull = outline_hull(img_bgr)
    rects, colors, papers, seeded = [], [], [], False
    for subject in subjects:
        box = clamp_box(subject['box'], w, h)
        if subject.get('mode') == 'color':
            colors.append(box)
            continue
        if subject.get('mode') == 'paper':
            papers.append(box)
            continue
        if subject.get('mode') == 'rect' or prior.max() == 0:
            rects.append(box)
            continue
        x0, y0, x1, y1 = box
        region = np.zeros((h, w), bool)
        region[y0:y1, x0:x1] = True
        local = np.full((h, w), cv2.GC_BGD, np.uint8)
        local[region] = cv2.GC_PR_BGD
        local[region & (prior > 0.35)] = cv2.GC_PR_FGD
        local[region & (hull > 0)] = cv2.GC_PR_FGD
        local[cv2.erode(((prior > 0.85) & region).astype('uint8'), np.ones((25, 25), np.uint8)) > 0] = cv2.GC_FGD
        if not ((local == cv2.GC_PR_FGD) | (local == cv2.GC_FGD))[region].any():
            rects.append(box)          # the model sees nothing here (flat lettering, a logo): GrabCut would have no foreground sample and abort the whole call
            continue
        labels[region] = local[region]
        seeded = True
    for subject in subjects:
        for hole in subject.get('exclude') or []:
            ex0, ey0, ex1, ey1 = clamp_box(hole, w, h)
            labels[ey0:ey1, ex0:ex1] = cv2.GC_BGD     # the host AI saw a leftover of the old background here
    mask = np.zeros((h, w), np.uint8)
    if seeded:
        try:
            cv2.setRNGSeed(1)
            ys, xs = np.nonzero(labels != cv2.GC_BGD)     # run GrabCut only around the boxes: same result, a fraction of the time on a big poster
            m = 48
            y0, y1, x0, x1 = max(0, ys.min()-m), min(h, ys.max()+m+1), max(0, xs.min()-m), min(w, xs.max()+m+1)
            crop = np.ascontiguousarray(labels[y0:y1, x0:x1])
            patch = np.ascontiguousarray(img_bgr[y0:y1, x0:x1])
            cw, ch = x1-x0, y1-y0
            k = min(1.0, GRABCUT_SIDE/max(cw, ch))          # work at a capped size, then scale the mask back: GrabCut cost grows with pixels
            if k < 1.0:
                small = cv2.resize(patch, (max(1, int(cw*k)), max(1, int(ch*k))), interpolation=cv2.INTER_AREA)
                lab = cv2.resize(crop, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_NEAREST)
            else:
                small, lab = patch, crop
            cv2.grabCut(small, lab, None, np.zeros((1, 65)), np.zeros((1, 65)), iters, cv2.GC_INIT_WITH_MASK)
            fg = np.where((lab == cv2.GC_FGD) | (lab == cv2.GC_PR_FGD), 255, 0).astype('uint8')
            if k < 1.0:
                fg = (cv2.resize(fg, (cw, ch), interpolation=cv2.INTER_LINEAR) > 127).astype('uint8')*255
            mask = np.zeros((h, w), np.uint8)
            mask[y0:y1, x0:x1] = fg
        except cv2.error:
            seeded = False
            rects.extend(clamp_box(s['box'], w, h) for s in subjects if s.get('mode') not in ('color', 'paper', 'rect') and clamp_box(s['box'], w, h) not in rects)
    def safe(fn, *args):
        try:
            return fn(*args)
        except cv2.error:
            out = np.zeros((h, w), np.uint8)
            x0, y0, x1, y1 = args[1]
            out[y0:y1, x0:x1] = 255          # last resort: the box itself, never a failed call
            return out
    small_only = bool(rects or colors or papers) and all((b[2]-b[0])*(b[3]-b[1]) < SMALL_BOX for b in rects+colors+papers) and not seeded
    for box in rects:
        piece = backdrop_cut(img_bgr, box) if (box[2]-box[0])*(box[3]-box[1]) < SMALL_BOX else None
        if piece is None or not piece.any():
            piece = safe(rect_cut, img_bgr, box, iters)
        mask = cv2.bitwise_or(mask, piece)
    for box in colors:
        mask = cv2.bitwise_or(mask, safe(color_cut, img_bgr, box, iters))
    for box in papers:
        mask = cv2.bitwise_or(mask, paper_cut(img_bgr, box, np.array([235, 225, 205], 'float32') if paper is None else paper))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((3, 3) if small_only else (5, 5), np.uint8))
    count, lab, stats, _ = cv2.connectedComponentsWithStats(mask)
    keep = np.zeros_like(mask)
    for i in range(1, count):
        if stats[i, 4] > (80 if small_only else 2500):
            keep[lab == i] = 255
    return keep


def soft_alpha(mask):
    return cv2.GaussianBlur(cv2.erode(mask, np.ones((3, 3), np.uint8)), (0, 0), 1.2).astype('float32')/255


# ---------- text: measure, erase, redraw ----------

def measure_text_style(img_bgr, box, ring=6):
    """Measure the lettering inside a tight box: fill colour, stroke colour, stroke width, text mask."""
    h, w = img_bgr.shape[:2]
    x0, y0, x1, y1 = box
    ox0, oy0, ox1, oy1 = max(0, x0-ring), max(0, y0-ring), min(w, x1+ring), min(h, y1+ring)
    outer = img_bgr[oy0:oy1, ox0:ox1]
    around = np.ones(outer.shape[:2], bool)
    around[y0-oy0:y1-oy0, x0-ox0:x1-ox0] = False
    backdrop = np.median(outer[around], axis=0) if around.any() else np.median(outer.reshape(-1, 3), axis=0)
    # Lettering inside a pill or tag: the ring straddles the pill's edge, so also look at what dominates the box itself.
    inside = img_bgr[y0:y1, x0:x1].reshape(-1, 3)
    if len(inside) > 400:
        sample = inside[::max(1, len(inside)//4000)].astype('float32')
        _, label, centers = cv2.kmeans(sample, 2, None, (cv2.TERM_CRITERIA_EPS+cv2.TERM_CRITERIA_MAX_ITER, 20, 0.5), 3, cv2.KMEANS_PP_CENTERS)
        counts = np.bincount(label.ravel(), minlength=2)
        big = centers[counts.argmax()]
        gap = np.linalg.norm(cv2.cvtColor(np.uint8([[big]]), cv2.COLOR_BGR2LAB).astype('float32')[0, 0]
                             - cv2.cvtColor(np.uint8([[backdrop]]), cv2.COLOR_BGR2LAB).astype('float32')[0, 0])
        if counts.max()/counts.sum() > 0.6 and gap > 25:
            backdrop = big
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB).astype('float32')
    back_lab = cv2.cvtColor(np.uint8([[backdrop]]), cv2.COLOR_BGR2LAB).astype('float32')[0, 0]
    distance = np.linalg.norm(lab-back_lab, axis=2)
    text = np.zeros((h, w), np.uint8)
    text[y0:y1, x0:x1] = (distance[y0:y1, x0:x1] > 28).astype('uint8')*255
    text = cv2.morphologyEx(text, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    if text.sum() == 0:
        raise ManifestError('No lettering found in the text box; give a tighter box around the old text')
    # The fill is the colour along the middle of the strokes (the ridge of the distance transform): for thin dark lettering that is the ink core,
    # for outlined lettering it is the fill inside the outline; edge halos and anti-aliasing sit outside the ridge.
    depth = cv2.distanceTransform((text > 0).astype('uint8'), cv2.DIST_L2, 3)
    ridge = (depth >= max(1.0, 0.55*np.percentile(depth[text > 0], 95))) & (text > 0)
    extreme = (text > 0) & (distance >= np.percentile(distance[text > 0], 92))
    if ridge.sum() < 20:
        ridge = extreme
    middle, ink = np.median(img_bgr[ridge], axis=0), np.median(img_bgr[extreme], axis=0)
    to_lab = lambda c: cv2.cvtColor(np.uint8([[c]]), cv2.COLOR_BGR2LAB).astype('float32')[0, 0]
    m_lab, i_lab = to_lab(middle), to_lab(ink)
    line = back_lab-i_lab
    t = float(np.clip(np.dot(m_lab-i_lab, line)/(np.dot(line, line)+1e-6), 0, 1))
    # thin lettering: the middle of the strokes is only a blur of ink and backdrop, so the strongest pixels are the ink;
    # outlined lettering: the middle is a colour of its own (the fill inside the outline) and wins
    pixels = img_bgr[extreme] if np.linalg.norm(m_lab-(i_lab+t*line)) < 18 else img_bgr[ridge]
    fill = np.median(pixels, axis=0)
    fill_lab = cv2.cvtColor(np.uint8([[fill]]), cv2.COLOR_BGR2LAB).astype('float32')[0, 0]
    is_fill = (np.linalg.norm(lab-fill_lab, axis=2) < 30) & (text > 0)
    rim = (text > 0) & ~is_fill
    # A real outline is a colour that is NOT on the line between the ink and the backdrop (those are just anti-aliased edge pixels).
    edge = back_lab-fill_lab
    rim_lab = lab[rim]
    stroke = fill*0.25
    if len(rim_lab) > 50:
        t = np.clip((rim_lab-fill_lab)@edge/(edge@edge+1e-6), 0, 1)[:, None]
        off_line = np.linalg.norm(rim_lab-(fill_lab+t*edge), axis=1) > 18
        if off_line.sum() >= 0.12*len(rim_lab) and off_line.sum() > 30:
            stroke = np.median(img_bgr[rim][off_line], axis=0)
            rim = rim & np.isin(np.arange(rim.size).reshape(rim.shape), np.flatnonzero(rim.ravel())[off_line])
        else:
            rim = np.zeros_like(rim)
    else:
        rim = np.zeros_like(rim)
    contours, _ = cv2.findContours(is_fill.astype('uint8'), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    perimeter = sum(cv2.arcLength(c, True) for c in contours) or 1.0
    width = float(np.clip(rim.sum()/perimeter, 0, 24))
    return {'fill': [int(v) for v in fill[::-1]], 'stroke': [int(v) for v in stroke[::-1]],
            'strokeWidth': round(width, 1), 'lineHeight': y1-y0, 'mask': text}


def inpaint_near(img_bgr, hole):
    """Telea inpaint of the 0/255 `hole`, computed on the neighbourhood of the hole only (same result, much less work)."""
    ys, xs = np.where(hole > 0)
    if len(xs) == 0:
        return img_bgr.copy()
    h, w = img_bgr.shape[:2]
    margin = 16
    x0, y0, x1, y1 = max(0, xs.min()-margin), max(0, ys.min()-margin), min(w, xs.max()+1+margin), min(h, ys.max()+1+margin)
    out = img_bgr.copy()
    out[y0:y1, x0:x1] = cv2.inpaint(np.ascontiguousarray(img_bgr[y0:y1, x0:x1]), np.ascontiguousarray(hole[y0:y1, x0:x1]), 5, cv2.INPAINT_TELEA)
    return out


def erase(img_bgr, mask):
    """Fill the masked pixels (a little grown) from their surroundings."""
    return inpaint_near(img_bgr, cv2.dilate(mask, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))))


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


# ---------- photos: swap an irregular (torn-paper) photo area, keep the paper edge ----------

def sample_color(img_bgr, point, radius=4):
    x, y = [int(v) for v in point]
    patch = img_bgr[max(0, y-radius):y+radius+1, max(0, x-radius):x+radius+1]
    return np.median(patch.reshape(-1, 3), axis=0)


def photo_mask(img_bgr, polygon, paper_bgr, band=14, tolerance=30):
    """Rough polygon from the host AI -> exact photo area: the inside stays, and in a band around the outline
    anything that looks like the paper (torn white edge included) is left alone. Computed in the neighbourhood of the polygon only."""
    H, W = img_bgr.shape[:2]
    pts = np.array(polygon, np.int32)
    pad = 2*band+8
    x0, y0 = max(0, int(pts[:, 0].min())-pad), max(0, int(pts[:, 1].min())-pad)
    x1, y1 = min(W, int(pts[:, 0].max())+pad+1), min(H, int(pts[:, 1].max())+pad+1)
    crop = np.ascontiguousarray(img_bgr[y0:y1, x0:x1])
    h, w = crop.shape[:2]
    inside = np.zeros((h, w), np.uint8)
    cv2.fillPoly(inside, [pts-np.array([x0, y0], np.int32)], 255)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*band+1, 2*band+1))
    core, outer = cv2.erode(inside, kernel), cv2.dilate(inside, kernel)
    lab = cv2.cvtColor(crop, cv2.COLOR_BGR2LAB).astype('float32')
    paper_lab = cv2.cvtColor(np.uint8([[paper_bgr]]), cv2.COLOR_BGR2LAB).astype('float32')[0, 0]
    paperish = np.linalg.norm(lab-paper_lab, axis=2) < tolerance
    final = np.where((core > 0) | ((outer > 0) & (core == 0) & ~paperish), 255, 0).astype('uint8')
    final = cv2.morphologyEx(final, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    final = cv2.morphologyEx(final, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(final)
    if count > 1:
        final = np.where(labels == 1+int(np.argmax(stats[1:, 4])), 255, 0).astype('uint8')
    full = np.zeros((H, W), np.uint8)
    full[y0:y1, x0:x1] = final
    return full


def ellipse_mask(polygon, shape):
    """A round (or oval) window inscribed in the four-sided area the caller gave; a tilted area gives a tilted oval."""
    h, w = shape
    pts = np.array(polygon, 'float32')
    if len(pts) == 4:
        quad = order_quad(pts)
        across, down = (quad[1]-quad[0]+quad[2]-quad[3])/2, (quad[3]-quad[0]+quad[2]-quad[1])/2
        center = quad.mean(axis=0)
        axes = (float(np.linalg.norm(across))/2, float(np.linalg.norm(down))/2)
        angle = float(np.degrees(np.arctan2(across[1], across[0])))
    else:
        (cx, cy), (rw, rh), angle = cv2.minAreaRect(pts)
        center, axes = (cx, cy), (rw/2, rh/2)
    mask = np.zeros((h, w), np.uint8)
    cv2.ellipse(mask, (int(round(center[0])), int(round(center[1]))), (max(1, int(round(axes[0]))), max(1, int(round(axes[1])))),
                angle, 0, 360, 255, -1)
    return mask


def order_quad(points):
    """Four points -> top-left, top-right, bottom-right, bottom-left."""
    pts = np.array(points, 'float32')
    by_y = pts[np.argsort(pts[:, 1])]
    top, bottom = by_y[:2][np.argsort(by_y[:2, 0])], by_y[2:][np.argsort(by_y[2:, 0])]
    return np.array([top[0], top[1], bottom[1], bottom[0]], 'float32')


def crop_quad(origin_bgr, polygon, inset=0.0):
    """Lift a (possibly tilted) four-sided area out of the picture as an upright image. inset trims a fraction of each side."""
    quad = order_quad(polygon)
    width = int(round((np.linalg.norm(quad[1]-quad[0])+np.linalg.norm(quad[2]-quad[3]))/2))
    height = int(round((np.linalg.norm(quad[3]-quad[0])+np.linalg.norm(quad[2]-quad[1]))/2))
    if width < 8 or height < 8:
        raise ManifestError('A crop area is too small')
    flat = cv2.warpPerspective(origin_bgr, cv2.getPerspectiveTransform(quad, np.array([[0, 0], [width, 0], [width, height], [0, height]], 'float32')), (width, height), flags=cv2.INTER_CUBIC)
    if inset:
        mx, my = int(width*inset), int(height*inset)
        flat = flat[my:height-my, mx:width-mx]
    return flat


def load_photo(ref, origin_bgr):
    """A photo reference is a file path, or {"crop": polygon} = take that area of the poster itself (reorder or reuse its pictures)."""
    if isinstance(ref, dict) and ref.get('crop'):
        if origin_bgr is None:
            raise ManifestError('image.crop needs the poster itself')
        crop = ref['crop']
        if len(crop) == 4 and all(isinstance(v, (int, float)) for v in crop):
            crop = [[crop[0], crop[1]], [crop[2], crop[1]], [crop[2], crop[3]], [crop[0], crop[3]]]
        if len(crop) != 4:
            raise ManifestError('image.crop must be a box [x0,y0,x1,y1] or four corner points')
        return crop_quad(origin_bgr, crop, float(ref.get('inset', 0.03)))
    new = cv2.imread(str(Path(ref).expanduser()))
    if new is None:
        raise ManifestError(f'Cannot read photo {ref}')
    return new


def fit_photo(new, polygon, shape, bbox, item):
    """The new picture laid onto the area at full canvas size. A four-sided area keeps its tilt (the picture is fitted
    upright, then laid onto the quad); any other shape gets the picture fitted to its bounding box."""
    h, w = shape
    x0, y0, x1, y1 = bbox
    focus, zoom = item.get('focus', (0.5, 0.5)), item.get('zoom', 1.0)
    if len(polygon) == 4 and item.get('tilt', True):
        quad = order_quad(polygon)
        qw = int(round((np.linalg.norm(quad[1]-quad[0])+np.linalg.norm(quad[2]-quad[3]))/2))
        qh = int(round((np.linalg.norm(quad[3]-quad[0])+np.linalg.norm(quad[2]-quad[1]))/2))
        upright = cover(new, max(qw, 8), max(qh, 8), focus, zoom)
        matrix = cv2.getPerspectiveTransform(np.array([[0, 0], [qw, 0], [qw, qh], [0, qh]], 'float32'), quad)
        return cv2.warpPerspective(upright, matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    fitted = np.zeros((h, w, 3), np.uint8)
    fitted[y0:y1, x0:x1] = cover(new, x1-x0, y1-y0, focus, zoom)
    return fitted


def replace_photo(base_bgr, item, paper_bgr, origin_bgr=None):
    h, w = base_bgr.shape[:2]
    polygon = [[int(min(w-1, max(0, p[0]))), int(min(h-1, max(0, p[1])))] for p in item['polygon']]
    if len(polygon) < 3:
        raise ManifestError('A photo polygon needs at least 3 points')
    new = load_photo(item['image'], origin_bgr if origin_bgr is not None else base_bgr)
    mask = photo_mask(base_bgr, polygon, paper_bgr, band=int(item.get('band', 14)))
    ys, xs = np.where(mask > 0)
    if len(xs) == 0:        # the frame could not be told apart from the paper: the polygon itself is the window
        mask = np.zeros((h, w), np.uint8)
        cv2.fillPoly(mask, [np.array(polygon, np.int32)], 255)
        ys, xs = np.where(mask > 0)
    if len(xs) == 0:
        raise ManifestError('Photo polygon covers nothing; check its points')
    x0, y0, x1, y1 = xs.min(), ys.min(), xs.max()+1, ys.max()+1
    fitted = fit_photo(new, polygon, (h, w), (x0, y0, x1, y1), item)
    alpha = cv2.GaussianBlur(mask.astype('float32')/255, (0, 0), 0.8)[..., None]
    return (base_bgr*(1-alpha)+fitted*alpha).astype('uint8'), float((mask > 0).mean())


# ---------- the whole job ----------

def recompose(source_path, manifest, data_dir, find_font):
    """Returns (png_bytes, report). manifest keys: subjects, texts, background, decor, outline."""
    img = cv2.imread(str(source_path))
    if img is None:
        raise ManifestError('Cannot read the poster image')
    h, w = img.shape[:2]
    warnings, report = [], {'subjects': [], 'texts': []}
    manifest = normalize_manifest(manifest)
    background = manifest.get('background')
    # `cutouts` are the inventory of things that exist; they only matter here when the backdrop is replaced (then they are the things kept on top)
    subjects = (manifest.get('subjects') or []) + ([{'box': c['box'], 'mode': c.get('mode', 'auto')} for c in manifest.get('cutouts') or []] if background else [])
    texts = manifest.get('texts') or []
    if any(item.get('changed') for item in texts):
        texts = [item for item in texts if item.get('changed')]    # lines the person did not change keep their real pixels
    decor = manifest.get('decor') or []
    photos = [p for p in manifest.get('photos') or [] if p.get('image')]      # an area listed with no new picture stays as it is
    if not (subjects or texts or background or photos):
        raise ManifestError('Give at least one of: subjects, texts, photos, background')
    if background and not subjects:
        raise ManifestError('Replacing the background needs subjects to keep: give a box for each')

    mask = None
    if subjects:
        prior = None
        if any(s.get('mode') not in ('rect', 'color', 'paper') for s in subjects):
            try:
                prior = saliency(img, ensure_model(data_dir) if saliency_allowed() else None)
            except Exception as error:  # no onnxruntime, offline, bad checksum: degrade, do not fail
                warnings.append(f'Saliency model unavailable ({type(error).__name__}: {error}); '
                                'using box-only cut-out, edges will be rougher. pip install onnxruntime to enable it.')
        paper_color = sample_color(img, manifest['paper']) if manifest.get('paper') else None
        mask = extract_subjects(img, subjects, prior, paper=paper_color)
        report['subjects'] = [{'box': s['box'], 'mode': s.get('mode', 'auto')} for s in subjects]
        report['subjectArea'] = round(float((mask > 0).mean()), 3)
        if report['subjectArea'] < 0.01:
            warnings.append('Cut-out is almost empty; check the subject boxes')

    styles = []
    for item in texts:
        item = {**(manifest.get('textDefaults') or {}), **item}
        box = clamp_box(item['box'], w, h)
        style_box = clamp_box(item['styleBox'], w, h) if item.get('styleBox') else box
        style = measure_text_style(img, style_box)
        style['eraseMask'] = style['mask'] if style_box == box else measure_text_style(img, box)['mask']
        if item.get('fill'):
            style['fill'] = list(parse_color(item['fill']))
        if item.get('stroke') in (0, 'none', False):
            style['strokeWidth'] = 0
        elif item.get('stroke'):
            style['stroke'] = list(parse_color(item['stroke']))
        if item.get('strokeWidth') is not None:
            style['strokeWidth'] = float(item['strokeWidth'])
        font_spec = item.get('font') or manifest.get('font') or {}
        style['font'] = (font_spec.get('family', 'Noto Sans CJK SC'), int(font_spec.get('weight', 900)))
        style['align'], style['rotate'] = item.get('align', 'center'), float(item.get('rotate', 0))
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
    clean = img.copy()                           # the poster without its old lettering: subjects are taken from here
    for _, _, style in styles:
        clean = erase(clean, style['eraseMask'])
    if not background:
        base = clean.copy()
    if photos:
        paper = sample_color(img, manifest['paper']) if manifest.get('paper') else np.array([235, 225, 205], 'float32')
        report['photos'] = []
        for item in photos:
            base, covered = replace_photo(base, item, paper, img)
            report['photos'].append({'image': 'crop' if isinstance(item['image'], dict) else Path(item['image']).name, 'area': round(covered, 3)})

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
        arr = (arr*(1-alpha)+clean*alpha).astype('uint8')
        outline = manifest.get('outline')
        if outline:
            arr = add_outline(arr, mask, int(outline.get('width', 7)), outline.get('color', '#ffffff'), outline.get('inner'))
        canvas = Image.fromarray(cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)).convert('RGBA')

    if styles:
        fonts = {}
        for place, text, style in styles:
            if style['font'] not in fonts:
                fonts[style['font']] = find_font(style['font'][0], style['font'][1], True)
            font = fonts[style['font']]
            if not font:
                raise ManifestError('No CJK-capable font found; set HOOIMGEDIT_FONTS')
            draw_text(canvas, place, text, style, font[0], font[1], style['align'], style['rotate'])
    out = io.BytesIO()
    canvas.convert('RGB').save(out, format='PNG')
    return out.getvalue(), {**report, 'warnings': warnings}


def photo_regions(img_bgr, block=12, distinct=80, min_fraction=0.012):
    """Large picture-like areas (photos, scenes), found without any model: a photo block holds many different colours, flat
    paper, lettering and line art hold few. Returns a 0/255 mask the size of the picture."""
    h, w = img_bgr.shape[:2]
    gh, gw = h//block, w//block
    if gh < 4 or gw < 4:
        return np.zeros((h, w), np.uint8)
    q = (img_bgr >> 3).astype(np.uint32)
    code = (q[..., 0] << 10) | (q[..., 1] << 5) | q[..., 2]
    counts = np.zeros((gh, gw), np.float32)
    for y in range(gh):
        row = code[y*block:(y+1)*block]
        for x in range(gw):
            counts[y, x] = len(np.unique(row[:, x*block:(x+1)*block]))
    grid = (counts >= distinct).astype(np.uint8)
    grid = cv2.morphologyEx(grid, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    grid = cv2.morphologyEx(grid, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    full = np.zeros((h, w), np.uint8)
    full[:gh*block, :gw*block] = cv2.resize(grid*255, (gw*block, gh*block), interpolation=cv2.INTER_NEAREST)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(full)
    keep = np.zeros_like(full)
    for i in range(1, count):
        if stats[i, 4] >= min_fraction*h*w:
            keep[labels == i] = 255
    return keep


def unlisted_pictures(photo_mask, covered_mask):
    """Boxes of picture-like areas that no element covers: they stay in the background."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(photo_mask)
    out = []
    for i in range(1, count):
        region = labels == i
        if (covered_mask[region] > 0).mean() < 0.4:
            x, y, w, h = [int(v) for v in stats[i, :4]]
            out.append([x, y, x+w, y+h])
    return out


def _palette(layers, img_bgr, count=6, photos=None):
    """The poster's design colours: dominant colours of everything that is not a photo, weighted towards colour over plain paper,
    then the text colours. A poster with no text still gets a real palette (colour schemes, swatches)."""
    colours = []
    try:
        small = cv2.resize(img_bgr, (160, int(160*img_bgr.shape[0]/img_bgr.shape[1]) or 1), interpolation=cv2.INTER_AREA)
        pixels = small.reshape(-1, 3)
        if photos is not None:
            keep = cv2.resize(photos, (small.shape[1], small.shape[0]), interpolation=cv2.INTER_NEAREST).reshape(-1) == 0
            if keep.sum() > 200:
                pixels = pixels[keep]
        pixels = pixels.astype(np.float32)
        cv2.setRNGSeed(1)
        _, labels, centres = cv2.kmeans(pixels, count, None, (cv2.TERM_CRITERIA_EPS+cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0), 2, cv2.KMEANS_PP_CENTERS)
        sizes = np.bincount(labels.ravel(), minlength=count)
        def sat(c):
            b, g, r = c
            return (max(c)-min(c))/(max(c)+1e-6)
        order = sorted(range(count), key=lambda i: -(sizes[i]*(0.6+sat(centres[i]))))
        for i in order:
            b, g, r = [int(v) for v in centres[i]]
            colours.append('#%02x%02x%02x' % (r, g, b))
    except Exception:
        pass
    colours += [l['color'] for l in layers]
    return list(dict.fromkeys(colours))[:max(count, 6)]


# ---------- the same manifest, but as layers for the browser editor ----------

def _clip_path(local_mask):
    """The outline of a layer as a CSS clip-path (percent of its own box). The editor uses it so a tap only counts on the layer's real
    shape: boxes of neighbouring pictures overlap, shapes do not."""
    h, w = local_mask.shape[:2]
    contours, _ = cv2.findContours((local_mask > 127).astype('uint8'), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea)
    epsilon = max(0.5, 0.0012*cv2.arcLength(contour, True))
    approx = cv2.approxPolyDP(contour, epsilon, True).reshape(-1, 2)
    if len(approx) < 3:
        return None
    return 'polygon(' + ','.join('%.2f%% %.2f%%' % (x/w*100, y/h*100) for x, y in approx[:600]) + ')'


def _data_url(bgr_or_rgba):
    ok, buf = cv2.imencode('.png', bgr_or_rgba)
    return 'data:image/png;base64,' + base64.b64encode(buf.tobytes()).decode()


def _hex(rgb):
    return '#%02x%02x%02x' % tuple(int(max(0, min(255, round(v)))) for v in rgb)


def ocr_box(img_bgr, box):
    """Read the wording inside one box with the local OCR, so the AI only has to give the box."""
    import re
    try:
        import pytesseract
        x0, y0, x1, y1 = box
        crop = cv2.copyMakeBorder(img_bgr[y0:y1, x0:x1], 8, 8, 8, 8, cv2.BORDER_REPLICATE)
        crop = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        text = pytesseract.image_to_string(crop, lang='chi_sim+eng', config='--psm 7').strip()
    except Exception:
        return ''
    cjk = r'[\u3000-\u303f\u3400-\u9fff\uff00-\uffef]'
    return re.sub(rf'(?<={cjk}) +(?={cjk})', '', text)


def build_layers(source_path, manifest, data_dir, find_font, lite=False):
    """Turn a manifest into an editable layer document instead of a finished PNG.

    texts  -> text layers you can retype in the browser (wording in the manifest is the CURRENT wording)
    photos -> photo frames you can drop a new picture on; stickers, tags and torn edges stay on top because
              `subjects` are cut out of each frame's mask
    No model call happens here or while editing.

    lite=True builds only what the finished picture needs: the changed lines, the photo areas that got a new picture, and the
    cut-outs that overlap those areas. Everything the person did not touch is left as the original pixels, so it is quick."""
    img = cv2.imread(str(source_path))
    if img is None:
        raise ManifestError('Cannot read the poster image')
    h, w = img.shape[:2]
    manifest = normalize_manifest(manifest)
    paper = sample_color(img, manifest['paper']) if manifest.get('paper') else np.array([235, 225, 205], 'float32')
    subjects = manifest.get('subjects') or []
    cutouts = manifest.get('cutouts') or []
    if lite:
        windows = [[int(v) for v in (min(p[0] for p in ph['polygon']), min(p[1] for p in ph['polygon']),
                                     max(p[0] for p in ph['polygon']), max(p[1] for p in ph['polygon']))]
                   for ph in manifest.get('photos') or [] if ph.get('image')]
        cutouts = [c for c in cutouts if any(c['box'][0] < wb[2] and c['box'][2] > wb[0] and c['box'][1] < wb[3] and c['box'][3] > wb[1] for wb in windows)]
    warnings = ['Layers came from a host-model manifest; review before publishing.'] + [str(n) for n in manifest.get('notes') or []]
    paper_color = sample_color(img, manifest['paper']) if manifest.get('paper') else None
    prior = None
    if any(s.get('mode', 'auto') not in ('rect', 'color', 'paper') for s in subjects + cutouts):
        try:
            prior = saliency(img, ensure_model(data_dir) if saliency_allowed() else None)      # same model and GrabCut refinement the PNG route uses
        except Exception as error:
            warnings.append(f'Saliency model unavailable ({type(error).__name__}); cut-outs use the box only and edges will be rougher')
    keep = np.zeros((h, w), np.uint8)
    if subjects:
        keep = extract_subjects(img, subjects, prior, paper=paper_color)
    cut_masks = []
    for item in cutouts:
        spec = {'box': item['box'], 'mode': item.get('mode', 'auto'), 'exclude': item.get('exclude')}
        mask = extract_subjects(img, [spec], prior, paper=paper_color)
        cut_masks.append(mask)
        keep = cv2.bitwise_or(keep, mask)       # photo areas never swallow a cut-out thing
    layers, frames = [], []
    for index, item in enumerate(manifest.get('texts') or []):
        item = {**(manifest.get('textDefaults') or {}), **item}
        if lite and not item.get('changed'):
            continue
        box = clamp_box(item['box'], w, h)
        style_box = clamp_box(item['styleBox'], w, h) if item.get('styleBox') else box
        style = measure_text_style(img, style_box)
        if style_box != box:
            style['mask'] = measure_text_style(img, box)['mask']         # erase what is inside the text box, style from the style box
        fill = list(parse_color(item['fill'])) if item.get('fill') else style['fill']
        stroke, stroke_width = style['stroke'], style['strokeWidth']
        if item.get('stroke') in (0, 'none', False):
            stroke_width = 0
        elif item.get('stroke'):
            stroke = list(parse_color(item['stroke']))
        if item.get('strokeWidth') is not None:
            stroke_width = float(item['strokeWidth'])
        spec = item.get('font') or manifest.get('font') or {}
        family, weight = spec.get('family', 'Noto Sans CJK SC'), int(spec.get('weight', 900))
        place = clamp_box(item['place'], w, h) if item.get('place') else box
        font_file = find_font(family, weight, True)
        x0, y0, x1, y1 = box
        if not item.get('text'):
            item = {**item, 'text': ocr_box(img, box) or '…'}
        lines = item['text'].split('\n')
        size = int((y1-y0)/len(lines)*0.95)
        while font_file and size > 8:
            f = ImageFont.truetype(font_file[0], size, index=font_file[1])
            if max(f.getbbox(t)[2]-f.getbbox(t)[0] for t in lines) <= (x1-x0)*0.93:
                break
            size -= 2
        eraser = style['mask']
        clean = erase(img, eraser)
        pad = 6
        px0, py0, px1, py1 = max(0, x0-pad), max(0, y0-pad), min(w, x1+pad), min(h, y1+pad)
        layers.append({
            'id': f't{index}', 'type': 'text', 'x': x0, 'y': y0, 'w': x1-x0, 'h': y1-y0,
            'px': px0, 'py': py0, 'pw': px1-px0, 'ph': py1-py0, 'text': item['text'], 'fs': size, 'font': family,
            'weight': weight, 'color': _hex(fill[::-1]) if item.get('fill') is None and False else _hex(fill),
            'align': item.get('align', 'center'), 'lineHeight': 1.2, 'letterSpacing': 0, 'rotation': -float(item.get('rotate', 0)),
            'changed': False, 'editable': True, 'patch': _data_url(clean[py0:py1, px0:px1]), 'patchStatus': 'unverified',
            'origin': 'host-model-manifest', 'patchMethod': 'measured-backdrop-inpaint',
            'engine': 'fit', 'fitBox': list(place), 'fillRgb': [int(v) for v in fill], 'strokeRgb': [int(v) for v in stroke],
            'strokeWidth': float(stroke_width), 'drawRotate': float(item.get('rotate', 0))})
        layers[-1]['originalColor'] = layers[-1]['color']
    for index, item in enumerate(manifest.get('photos') or []):
        if lite and not item.get('image'):
            continue
        polygon = [[int(min(w-1, max(0, p[0]))), int(min(h-1, max(0, p[1])))] for p in item['polygon']]
        window = ellipse_mask(polygon, (h, w)) if item.get('shape') == 'ellipse' else photo_mask(img, polygon, paper, band=int(item.get('band', 14)))
        mask = cv2.bitwise_and(window, cv2.bitwise_not(keep))
        ys, xs = np.where(mask > 0)
        if len(xs) == 0 and not window.any():      # frame not told apart from the paper: the polygon itself is the window
            window = np.zeros((h, w), np.uint8)
            cv2.fillPoly(window, [np.array(polygon, np.int32)], 255)
            mask = cv2.bitwise_and(window, cv2.bitwise_not(keep))
            ys, xs = np.where(mask > 0)
        if len(xs) == 0:
            raise ManifestError('Photo polygon covers nothing; check its points')
        x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max())+1, int(ys.max())+1
        alpha = cv2.GaussianBlur(mask[y0:y1, x0:x1], (0, 0), 0.8)
        rgba = np.dstack([np.full_like(alpha, 255)]*3 + [alpha])
        frame = {'id': f'image-{index}', 'x': x0, 'y': y0, 'w': x1-x0, 'h': y1-y0, 'px': x0, 'py': y0, 'pw': x1-x0, 'ph': y1-y0,
                 'source': _data_url(img[y0:y1, x0:x1]), 'alphaMask': _data_url(rgba), 'changed': False,
                 'clip': _clip_path(mask[y0:y1, x0:x1]), 'mask': 'polygon', 'origin': 'host-model-manifest', 'rotation': 0}
        if item.get('image'):          # optional: arrive with the new picture already in (a file, or {crop: area of the poster})
            new = load_photo(item['image'], img)
            upright = len(polygon) != 4 or item.get('shape') == 'ellipse'
            if not upright:        # four corners: upright only if each corner sits on a corner of their bounding box (no tilt, no skew)
                quad = order_quad(polygon)
                bx0, by0, bx1, by1 = quad[:, 0].min(), quad[:, 1].min(), quad[:, 0].max(), quad[:, 1].max()
                corners = np.array([[bx0, by0], [bx1, by0], [bx1, by1], [bx0, by1]], 'float32')
                upright = float(np.abs(quad-corners).max()) <= 0.015*max(bx1-bx0, by1-by0) or item.get('tilt') is False
            # Every window keeps the WHOLE new picture (nothing is cropped away): the window is a hole in the design and the
            # picture sits under it, so it can be moved and zoomed inside. A tilted window is a rotated rectangle with the
            # window's exact outline as its mask.
            longest = max(new.shape[:2])
            keep_new = cv2.resize(new, None, fx=1600/longest, fy=1600/longest, interpolation=cv2.INTER_AREA) if longest > 1600 else new
            frame.update(source=_data_url(keep_new), changed=True, focus=[float(v) for v in item.get('focus', (0.5, 0.5))],
                         zoom=float(item.get('zoom', 1.0)))
            if not upright:
                quad = order_quad(polygon)
                top, bottom = quad[1]-quad[0], quad[2]-quad[3]
                theta = (np.arctan2(top[1], top[0])+np.arctan2(bottom[1], bottom[0]))/2          # the window's tilt
                cos, sin = float(np.cos(theta)), float(np.sin(theta))
                centre = quad.mean(axis=0)
                turn = np.array([[cos, sin], [-sin, cos]], 'float32')                          # image -> the window's own upright frame
                local_pts = (quad-centre) @ turn.T
                low, high = local_pts.min(axis=0), local_pts.max(axis=0)
                fw, fh = max(8, int(np.ceil(high[0]-low[0]))), max(8, int(np.ceil(high[1]-low[1])))
                affine = np.hstack([turn, (-(turn @ centre)-low).reshape(2, 1)]).astype('float32')
                local = cv2.GaussianBlur(cv2.warpAffine(mask, affine, (fw, fh), flags=cv2.INTER_LINEAR), (0, 0), 0.8)
                middle = centre+np.array([[cos, -sin], [sin, cos]], 'float32') @ ((low+high)/2)
                frame.update(x=int(round(middle[0]-fw/2)), y=int(round(middle[1]-fh/2)), w=fw, h=fh, rotation=round(float(np.degrees(theta)), 2),
                             alphaMask=_data_url(np.dstack([np.full_like(local, 255)]*3 + [local])))
                frame.pop('clip', None)
        frames.append(frame)
    for index, (item, mask) in enumerate(zip(cutouts, cut_masks)):
        if lite:
            continue
        ys, xs = np.where(mask > 0)
        label = str(item.get('label') or 'object')
        if len(xs) == 0:
            warnings.append(f'Could not cut out "{label}": the box held nothing separable; try a tighter box')
            continue
        x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max())+1, int(ys.max())+1
        alpha = cv2.GaussianBlur(mask[y0:y1, x0:x1], (0, 0), 0.8)
        rgba = np.dstack([np.full_like(alpha, 255)]*3 + [alpha])
        # The spot the thing leaves: filled from its surroundings, so moving or replacing it exposes plain backdrop.
        hole = cv2.dilate(mask, np.ones((9, 9), np.uint8))
        filled = inpaint_near(img, hole)
        pad = 8
        px0, py0, px1, py1 = max(0, x0-pad), max(0, y0-pad), min(w, x1+pad), min(h, y1+pad)
        patch = np.dstack([filled[py0:py1, px0:px1], cv2.GaussianBlur(hole[py0:py1, px0:px1], (0, 0), 1.0)])
        frames.append({'id': f'cutout-{index}', 'label': label, 'kind': 'cutout', 'x': x0, 'y': y0, 'w': x1-x0, 'h': y1-y0,
                       'px': px0, 'py': py0, 'pw': px1-px0, 'ph': py1-py0, 'source': _data_url(img[y0:y1, x0:x1]),
                       'alphaMask': _data_url(rgba), 'clip': _clip_path(mask[y0:y1, x0:x1]), 'patch': _data_url(patch), 'patchStatus': 'unverified',
                       'patchMethod': 'telea-inpaint', 'changed': False, 'mask': 'cutout', 'origin': 'host-model-manifest', 'rotation': 0})
        if (x1-x0)*(y1-y0) > 0.15*w*h:
            warnings.append(f'"{label}" is large: the filled background behind it is approximate; check it after moving it')
    if not (layers or frames or lite):
        raise ManifestError('Give texts, photos or cutouts (or an elements list)')
    photos_found = photo_regions(img)
    listed = np.zeros((h, w), np.uint8)
    if lite:        # the inventory itself says what is listed; the frames above are only the changed ones
        for entry in list(manifest.get('photos') or [])+list(manifest.get('cutouts') or []):
            if entry.get('polygon'):
                px = [int(p[0]) for p in entry['polygon']]
                py = [int(p[1]) for p in entry['polygon']]
                bx = (min(px), min(py), max(px), max(py))
            else:
                bx = tuple(int(v) for v in entry['box'])
            listed[max(0, bx[1]):min(h, bx[3]), max(0, bx[0]):min(w, bx[2])] = 255
    for frame in frames:
        listed[max(0, frame['y']):max(0, frame['y']+frame['h']), max(0, frame['x']):max(0, frame['x']+frame['w'])] = 255
    unlisted = unlisted_pictures(photos_found, listed)
    for box in unlisted:
        warnings.append(f'A picture-like area at {box} is not listed. It stays in the background and disappears if the background is replaced. '
                        'If the person may swap or move it, add it as an image or cutout and call again.')
    if lite:
        return {'schemaVersion': '0.5', 'width': w, 'height': h, 'source': _data_url(img), 'status': 'needs_review', 'warnings': warnings,
                'layers': layers, 'imageFrames': frames, 'unlisted': unlisted, 'lite': True}
    document = {'schemaVersion': '0.5', 'width': w, 'height': h, 'source': _data_url(img), 'status': 'needs_review',
                'warnings': warnings, 'layers': layers, 'imageFrames': frames, 'unlisted': unlisted,
                'originalPalette': _palette(layers, img, photos=photos_found)}
    if photos_found.any():
        document['photoMask'] = _data_url(np.dstack([np.full_like(photos_found, 255)]*3 + [photos_found]))
    return document
