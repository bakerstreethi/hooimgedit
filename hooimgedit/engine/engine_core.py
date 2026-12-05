"""HooImgEdit owned raster primitives. Local OCR and bounded candidate fitting.

This module replaces the private prototype dependency; no upstream engine code is
required or distributed. Background reconstruction remains a review candidate.
"""
import base64
import hashlib
import shutil
import subprocess
from pathlib import Path
import cv2
import numpy as np


def png_url(pixels):
    success, encoded = cv2.imencode('.png', pixels)
    if not success:
        raise ValueError('Cannot encode raster')
    return 'data:image/png;base64,' + base64.b64encode(encoded.tobytes()).decode('ascii')


def font_catalog():
    if not shutil.which('fc-list'):
        return []
    rows = subprocess.run(['fc-list', '--format', '%{file}\t%{index}\t%{family}\n'],
                          capture_output=True, text=True, timeout=10, check=True).stdout
    candidates = []
    for row in sorted(set(rows.splitlines())):
        parts = row.split('\t')
        if len(parts) != 3:
            continue
        path, index, family = parts
        if any(name in family.lower() for name in ('noto sans', 'noto serif', 'dejavu', 'liberation')):
            candidates.append((family.split(',')[0], 400, path, int(index or 0)))
    return candidates[:24]


def segment_text(pixels):
    lab = cv2.cvtColor(pixels, cv2.COLOR_BGR2LAB).astype(np.float32)
    edge = np.concatenate((lab[0], lab[-1], lab[:, 0], lab[:, -1]))
    paper = np.median(edge, axis=0)
    deviation = np.linalg.norm(lab-paper, axis=2)
    threshold = max(14., float(np.percentile(np.linalg.norm(edge-paper, axis=1), 80))*1.7)
    return (deviation > threshold).astype(np.uint8)*255


def fit_font(text, mask, fonts):
    from typography import bounded_font_fit
    return bounded_font_fit(text, mask, fonts)


def analyze(path, regions=None, lang='chi_sim+eng', psm=11):
    pixels = cv2.imread(str(path))
    if pixels is None:
        raise ValueError('Unreadable raster')
    height, width = pixels.shape[:2]
    if regions is None:
        import pytesseract
        rows = pytesseract.image_to_data(pixels, lang=lang, config='--psm '+str(psm),
                                         output_type=pytesseract.Output.DATAFRAME).dropna(subset=['text'])
        regions = []
        for _, lines in rows[rows.conf >= 20].groupby(['block_num','par_num','line_num']):
            x, y = int(lines.left.min()), int(lines.top.min())
            regions.append(dict(x=x, y=y, w=int((lines.left+lines.width).max())-x,
                                h=int((lines.top+lines.height).max())-y,
                                text=' '.join(lines.text.astype(str)), origin='tesseract',
                                ocrConfidence=float(lines.conf.mean())))
    fonts = font_catalog()
    layers = []
    for region in regions[:100]:
        x, y, w, h = (int(region[key]) for key in ('x','y','w','h'))
        if not (0 <= x < x+w <= width and 0 <= y < y+h <= height):
            continue
        crop = pixels[y:y+h, x:x+w]
        mask = segment_text(crop)
        ink = crop[mask > 0]
        color = np.median(ink, axis=0).astype(int)[::-1] if len(ink) else [0,0,0]
        repair = cv2.inpaint(crop, cv2.dilate(mask, np.ones((3,3),np.uint8)), 3, cv2.INPAINT_TELEA)
        layer = dict(id='t'+str(len(layers)), type='text', x=x, y=y, w=w, h=h,
                     px=x, py=y, pw=w, ph=h, text=str(region['text']), fs=h,
                     font='sans-serif', weight=400, color='#%02x%02x%02x'%tuple(color),
                     align=region.get('align','left'), lineHeight=1.2, letterSpacing=0,
                     changed=False, editable=True, patch=png_url(repair), patchStatus='unverified',
                     origin=region.get('origin','provided-region'), ocrConfidence=region.get('ocrConfidence'))
        fitted = fit_font(layer['text'], mask, fonts)
        if fitted:
            layer.update(fitted)
        layers.append(layer)
    return dict(schemaVersion='0.5', width=width, height=height, source=png_url(pixels),
                sourceSha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(), layers=layers,
                status='needs_review', warnings=['OCR, font candidates and local repair require visual verification.'])
