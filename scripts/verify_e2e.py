#!/usr/bin/env python3
"""End-to-end check of the whole product without any chat host.

It plays the host's part (tools/list, upload, one edit_poster call with an inventory in the skill's format),
then opens the editor link in a real browser at phone and desktop size and judges what a person would see.
Every check prints PASS or FAIL; the exit code is non-zero if any fails. Screenshots go to --out.

    python3 scripts/verify_e2e.py                       # starts a local server (hosted-like settings)
    python3 scripts/verify_e2e.py --base https://hooimgedit.onrender.com
    python3 scripts/verify_e2e.py --image poster.png --manifest m.json   # your own picture and inventory

Needs: playwright with chromium, numpy, opencv, Pillow.
"""
import argparse
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
RESULTS = []


def check(name, ok, detail=''):
    RESULTS.append((name, bool(ok), detail))
    print(('PASS  ' if ok else 'FAIL  ')+name+(f'  [{detail}]' if detail else ''), flush=True)
    return ok


TILTED = [[470, 650], [730, 610], [760, 880], [495, 925]]        # a window tilted about -9 degrees and slightly skewed


def synthetic_poster(path):
    """A generic poster: textured paper, headline, subtitle, a circular window, two photo windows, a sticker."""
    rng = np.random.default_rng(7)
    h, w = 1200, 800
    paper = np.full((h, w, 3), (214, 226, 236), np.uint8)
    paper = np.clip(paper.astype(int)+rng.normal(0, 4, paper.shape), 0, 255).astype(np.uint8)
    from PIL import Image, ImageDraw, ImageFont
    image = Image.fromarray(cv2.cvtColor(paper, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(image)
    font_big = ImageFont.truetype(_font(), 96)
    font_small = ImageFont.truetype(_font(), 44)
    draw.text((60, 60), 'SUMMER SALE', font=font_big, fill=(30, 40, 90))
    draw.text((60, 190), 'Up to 50% off this week', font=font_small, fill=(60, 60, 60))
    for box, color in (((60, 300, 400, 640), (200, 90, 60)), ((440, 300, 740, 560), (60, 140, 200))):
        photo = np.zeros((box[3]-box[1], box[2]-box[0], 3), np.uint8)
        photo[:] = color[::-1]
        noise = rng.integers(0, 70, photo.shape, dtype=np.uint8)
        photo = cv2.add(photo, noise)
        image.paste(Image.fromarray(cv2.cvtColor(photo, cv2.COLOR_BGR2RGB)), box[:2])
    tilt = np.array(TILTED, np.int32)
    canvas = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
    region = np.zeros(canvas.shape[:2], np.uint8)
    cv2.fillPoly(region, [tilt], 255)
    noise = np.clip(np.array((60, 120, 160))+rng.integers(0, 70, canvas.shape), 0, 255).astype(np.uint8)
    canvas[region > 0] = noise[region > 0]
    image = Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(image)
    circle = Image.new('L', (300, 300), 0)
    ImageDraw.Draw(circle).ellipse((0, 0, 299, 299), fill=255)
    fill = Image.fromarray(rng.integers(60, 200, (300, 300, 3), dtype=np.uint8))
    image.paste(fill, (60, 700), circle)
    draw.text((60, 1060), 'www.example.com', font=font_small, fill=(30, 40, 90))
    image.save(path)
    return w, h


def _font():
    for candidate in ('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', '/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf',
                      '/System/Library/Fonts/Supplemental/Arial Bold.ttf'):
        if os.path.exists(candidate):
            return candidate
    out = subprocess.run(['fc-match', '-f', '%{file}', 'sans:bold'], capture_output=True, text=True).stdout
    return out


def synthetic_manifest(images=None):
    """What a host model should send, in exactly the documented format."""
    return {'imageSize': [800, 1200], 'paper': [790, 1190], 'elements': [
        {'label': 'headline', 'action': 'text', 'box': [55, 50, 790, 175], 'text': 'SUMMER SALE'},
        {'label': 'subtitle', 'action': 'text', 'box': [55, 185, 700, 255], 'text': 'Up to 50% off this week'},
        dict({'label': 'photo left', 'action': 'image', 'polygon': [[60, 300], [400, 300], [400, 640], [60, 640]]}, **({'image': images[0]} if images else {})),
        {'label': 'photo right', 'action': 'image', 'polygon': [[440, 300], [740, 300], [740, 560], [440, 560]]},
        {'label': 'round window', 'action': 'image', 'shape': 'ellipse', 'box': [60, 700, 360, 1000]},
        dict({'label': 'tilted photo', 'action': 'image', 'polygon': TILTED}, **({'image': images[1]} if images else {})),
        {'label': 'web address', 'action': 'text', 'box': [55, 1050, 460, 1115], 'text': 'www.example.com'},
    ]}


class Host:
    """The part a chat host plays, over plain MCP JSON-RPC."""

    def __init__(self, base):
        self.base = base.rstrip('/')

    def rpc(self, method, params=None, ident=1, timeout=300):
        body = json.dumps({'jsonrpc': '2.0', 'id': ident, 'method': method, 'params': params or {}}).encode()
        request = urllib.request.Request(self.base+'/mcp', data=body, headers={'content-type': 'application/json', 'accept': 'application/json, text/event-stream'})
        text = urllib.request.urlopen(request, timeout=timeout).read().decode()
        return json.loads(re.search(r'\{.*\}', text, re.S).group(0))

    def upload(self, path):
        result = self.rpc('tools/call', {'name': 'create_upload', 'arguments': {}})['result']
        url = (result.get('structuredContent') or json.loads(result['content'][0]['text']))['uploadUrl']
        out = subprocess.run(['curl', '-s', '-m', '120', '--data-binary', '@'+str(path), url], capture_output=True, text=True).stdout
        return json.loads(out)['uploadId']


def start_local(tmp):
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    env = dict(os.environ, HOOIMGEDIT_DATA=str(tmp/'data'), HOOIMGEDIT_PUBLIC_URL=f'http://127.0.0.1:{port}', HOOIMGEDIT_DEFER_EDITOR='1',
               HOOIMGEDIT_SALIENCY='off', HOOIMGEDIT_TEST_BUILD_DELAY='6', PYTHONPATH=str(ROOT))
    code = f"from hooimgedit.remote import serve_remote; serve_remote('127.0.0.1', {port}, 'http://127.0.0.1:{port}').serve_forever()"
    process = subprocess.Popen([sys.executable, '-c', code], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=1)
            break
        except Exception:
            time.sleep(0.5)
    return process, f'http://127.0.0.1:{port}'


def judge_contract(host, poster, manifest, out):
    listing = host.rpc('tools/list')['result']['tools']
    names = sorted(tool['name'] for tool in listing)
    check('tools/list offers exactly create_upload + edit_poster', names == ['create_upload', 'edit_poster'], str(names))
    edit = next(tool for tool in listing if tool['name'] == 'edit_poster')
    check('edit_poster description tells the host when to use it', 'USE THIS' in edit['description'] or 'existing picture' in edit['description'])
    check('edit_poster schema has manifest', 'manifest' in edit['inputSchema'].get('properties', {}))

    upload = host.upload(poster)
    started = time.time()
    reply = host.rpc('tools/call', {'name': 'edit_poster', 'arguments': {'uploadId': upload, 'manifest': manifest}}, 2)
    seconds = time.time()-started
    check('edit_poster returns without error', 'result' in reply and not reply['result'].get('isError'), json.dumps(reply.get('error') or '')[:200])
    sc = reply['result'].get('structuredContent') or {}
    check('reply has imageUrl and editorUrl', bool(sc.get('imageUrl')) and bool(sc.get('editorUrl')))
    check('call time under 60 s', seconds < 60, f'{seconds:.1f}s {sc.get("timings")}')
    check('all text and photo elements counted', sc.get('textLayers') == 3 and sc.get('photoFrames') == 4, f'text {sc.get("textLayers")} photos {sc.get("photoFrames")}')
    image_bytes = urllib.request.urlopen(sc['imageUrl'], timeout=60).read()
    (out/'result.png').write_bytes(image_bytes)
    result = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    original = cv2.imread(str(poster))
    check('result has the original size', result is not None and result.shape == original.shape, str(None if result is None else result.shape))
    return sc, result, original


def judge_replaced(result):
    left = result[470:630, 80:380].reshape(-1, 3)
    check('replaced upright window shows the new picture', (np.abs(left.astype(int)-np.array([0, 200, 255])).sum(1) < 60).mean() > 0.3)
    tilted = result[700:850, 540:700].reshape(-1, 3)
    magenta = (np.abs(tilted.astype(int)-np.array([255, 0, 120])).sum(1) < 60).mean()
    other = (np.abs(tilted.astype(int)-np.array([0, 255, 135])).sum(1) < 60).mean()
    check('replaced tilted window shows the new picture (both halves, nothing cropped away)', magenta > 0.15 and other > 0.15, f'{magenta:.2f} / {other:.2f}')


def judge_unchanged(result, original):
    """No element carries a replacement here, so the result must be (almost) the original everywhere outside the text boxes."""
    diff = (np.abs(result.astype(int)-original.astype(int)).sum(2) > 24)
    for x0, y0, x1, y1 in ((55, 50, 790, 175), (55, 185, 700, 255), (55, 1050, 460, 1115), (55, 295, 405, 645), (460, 600, 770, 935)):
        diff[max(0, y0-12):y1+12, max(0, x0-12):x1+12] = False
    check('pixels outside the changed boxes unchanged (<=0.5% differ)', diff.mean() <= 0.005, f'{diff.mean()*100:.3f}% differ')


def judge_editor(url, out, wait):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for label, viewport, mobile in (('phone', {'width': 390, 'height': 844}, True), ('desktop', {'width': 1280, 'height': 800}, False)):
            context = browser.new_context(viewport=viewport, device_scale_factor=2 if mobile else 1, is_mobile=mobile, has_touch=mobile)
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(url)
            page.wait_for_timeout(2500)
            nodes = page.locator('#stage .node').count()
            note = page.locator('#emptynote').is_visible() if page.locator('#emptynote').count() else False
            page.screenshot(path=str(out/f'{label}_1_first.png'))
            check(f'[{label}] first 2.5 s: either the editor or a visible "preparing" message (never blank)', nodes > 0 or note, f'nodes {nodes}, note visible {note}')
            if nodes == 0:
                box = page.evaluate("(()=>{const n=document.querySelector('#emptynote');if(!n)return null;const r=n.getBoundingClientRect();return [r.top,r.bottom]})()")
                check(f'[{label}] the preparing message is inside the first screen', bool(box) and box[1] < viewport['height'], str(box))
            deadline = time.time()+wait
            while time.time() < deadline and page.locator('#stage .node').count() == 0:
                page.wait_for_timeout(1500)
            nodes = page.locator('#stage .node').count()
            check(f'[{label}] editor layers appear within {wait} s', nodes > 0, f'{nodes} layers')
            page.wait_for_timeout(1500)
            page.screenshot(path=str(out/f'{label}_2_ready.png'))
            width = viewport['width']
            check(f'[{label}] no sideways scrolling', page.evaluate('document.documentElement.scrollWidth') <= width+1, f'{page.evaluate("document.documentElement.scrollWidth")} vs {width}')
            buttons = page.eval_on_selector_all('header nav button', 'els=>els.map(e=>{const r=e.getBoundingClientRect();return [e.id,r.left,r.right,r.width]})')
            check(f'[{label}] every header button fully on screen', all(left >= -0.5 and right <= width+0.5 for _, left, right, _ in buttons), str([(i, round(r)) for i, l, r, w in buttons]))
            stage = page.evaluate("(()=>{const r=document.querySelector('#stage').getBoundingClientRect();return [r.left,r.top,r.right,r.bottom,r.width]})()")
            check(f'[{label}] whole poster fits the width on first view', stage[0] >= -0.5 and stage[2] <= width+0.5, str([round(v) for v in stage]))
            if mobile:
                bar = page.evaluate("(()=>{const r=document.querySelector('#tabs').getBoundingClientRect();return [r.top,r.bottom]})()")
                check('[phone] bottom tab bar fully on screen', bar[1] <= viewport['height']+0.5 and bar[0] < viewport['height'], str([round(v) for v in bar])+f' of {viewport["height"]}')
            # tap a text layer, change its words, check the canvas follows
            text_node = page.locator('#stage .node .words').first
            check(f'[{label}] the poster has text layers to click', text_node.count() > 0)
            if text_node.count():
                text_node.click(force=True)
                page.wait_for_timeout(600)
                if mobile and not page.locator('#copy').is_visible():
                    page.locator('#tabs button[data-panel=props]').click()
                    page.wait_for_timeout(500)
                field = page.locator('#copy')
                check(f'[{label}] selecting a text layer shows its text box', field.is_visible())
                if field.is_visible():
                    field.fill('EDITED TITLE')
                    page.wait_for_timeout(500)
                    shown = page.locator('#stage .node .words').first.inner_text()
                    check(f'[{label}] editing the text changes the canvas', 'EDITED' in shown, shown[:40])
                    page.screenshot(path=str(out/f'{label}_3_edited.png'))
            judge_pictures(page, label, mobile, viewport, out)
            check(f'[{label}] no script errors', not errors, '; '.join(errors)[:200])
            context.close()
        browser.close()


def judge_pictures(page, label, mobile, viewport, out):
    """Adding pictures from the file picker, and the on-canvas controls of a picture."""
    work = Path(tempfile.mkdtemp())
    for name, array, params in (('a.jpg', np.random.default_rng(1).integers(0, 255, (300, 400, 3), dtype=np.uint8), []),
                                ('b.png', np.random.default_rng(2).integers(0, 255, (200, 200, 3), dtype=np.uint8), [])):
        cv2.imwrite(str(work/name), array)
    (work/'c.jpeg').write_bytes((work/'b.png').read_bytes())          # a PNG that claims to be a JPEG, as some pickers hand over
    if mobile:
        page.evaluate("document.body.dataset.panel='layers'")
    page.set_input_files('#trayfile', [str(work/'a.jpg'), str(work/'b.png'), str(work/'c.jpeg')])
    page.wait_for_timeout(1200)
    shown = page.eval_on_selector_all('#tray img', 'els=>els.map(e=>e.naturalWidth)')
    check(f'[{label}] pictures added with the file picker all display', len(shown) >= 3 and all(width > 0 for width in shown), str(shown))
    if mobile:
        page.evaluate("document.body.dataset.panel=''")
    shape = page.evaluate("""(()=>{try{const l=(doc.imageFrames||[]).find(f=>/^cutout/.test(f.id)&&f.alphaMask);if(!l)return null;setPhoto(l,tray[0]);const h=[...document.querySelectorAll('#stage .node')].find(n=>n.dataset.id===l.id||n.id===l.id);const all=[...document.querySelectorAll('#stage .photo-content')].map(e=>getComputedStyle(e).maskImage||getComputedStyle(e).webkitMaskImage);return {free:l.freeShape===true,masks:all}}catch(e){return 'err '+e}})()""")
    if shape and isinstance(shape, dict):
        check(f'[{label}] a picture put on a cut-out is not clipped to the old silhouette', shape['free'], str(shape))
    frame = page.locator('#stage .node.photo:not(.bg) .photo-content').first
    if not frame.count():
        check(f'[{label}] there is a picture layer to select', False)
        return
    frame.click(force=True)
    page.wait_for_timeout(500)
    node = page.locator('#stage .node.photo.active')
    visible = {name: node.locator('.'+name).first.is_visible() for name in ('rot', 'handle', 'del', 'mover')}
    check(f'[{label}] selected picture shows rotate, resize, move and delete controls', all(visible.values()), str(visible))
    if mobile:
        page.screenshot(path=str(out/f'{label}_4_picture_selected.png'))
        return
    before = node.bounding_box()
    focus_before = page.evaluate("document.querySelector('#stage .node.photo.active .photo-content img').style.objectPosition")
    page.mouse.move(before['x']+before['width']/2, before['y']+before['height']/2)
    page.mouse.down()
    page.mouse.move(before['x']+before['width']/2-40, before['y']+before['height']/2, steps=6)
    page.mouse.up()
    page.wait_for_timeout(400)
    after = page.locator('#stage .node.photo.active').bounding_box()
    focus_after = page.evaluate("document.querySelector('#stage .node.photo.active .photo-content img').style.objectPosition")
    check(f'[{label}] dragging a replaced picture slides it under its window (window stays, composition changes)', abs(after['x']-before['x']) < 2 and focus_after != focus_before, f'{focus_before} -> {focus_after}')
    mover = page.locator('#stage .node.photo.active .mover').bounding_box()
    page.mouse.move(mover['x']+mover['width']/2, mover['y']+mover['height']/2)
    page.mouse.down()
    page.mouse.move(mover['x']+mover['width']/2+40, mover['y']+mover['height']/2+30, steps=6)
    page.mouse.up()
    page.wait_for_timeout(400)
    moved = page.locator('#stage .node.photo.active').bounding_box()
    check(f'[{label}] the move handle moves the whole window', abs(moved['x']-before['x']) > 20, f'moved {moved["x"]-before["x"]:.0f}px')
    box = page.locator('#stage .node.photo.active').bounding_box()
    rot = page.locator('#stage .node.photo.active .rot').bounding_box()
    cx, cy = box['x']+box['width']/2, box['y']+box['height']/2
    page.mouse.move(rot['x']+rot['width']/2, rot['y']+rot['height']/2)
    page.mouse.down()
    page.mouse.move(cx+box['width']/2+60, cy, steps=8)
    page.mouse.up()
    page.wait_for_timeout(400)
    angle = page.evaluate("(()=>{const n=document.querySelector('#stage .node.photo.active');return n?n.style.transform:''})()")
    check(f'[{label}] dragging the rotate handle rotates the picture', 'rotate(0deg)' not in angle and 'rotate' in angle, angle)
    page.screenshot(path=str(out/f'{label}_4_picture_selected.png'))
    count = page.locator('#stage .node').count()
    erase_reply = []
    page.on('response', lambda r: erase_reply.append((r.status, r.url.split('?')[0][-12:])) if '/api/erase' in r.url else None)
    page.locator('#stage .node.photo.active .del').click(force=True)
    page.wait_for_timeout(3000)
    check(f'[{label}] the top-right x erases the picture layer', page.locator('#stage .node').count() == count-1, f'{count} -> {page.locator("#stage .node").count()}; erase reply {erase_reply}; status: {page.locator("#status").inner_text() if page.locator("#status").count() else ""}')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base', help='server to test (default: start a local one)')
    parser.add_argument('--image')
    parser.add_argument('--manifest')
    parser.add_argument('--out', default=str(ROOT/'e2e-out'))
    parser.add_argument('--wait', type=int, default=120, help='seconds to wait for editor layers')
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp())
    process = None
    if args.base:
        base = args.base
    else:
        process, base = start_local(work)
    try:
        if args.image:
            poster = Path(args.image)
            manifest = json.load(open(args.manifest))
        else:
            poster = work/'poster.png'
            synthetic_poster(poster)
            host = Host(base)
            ids = []
            for index, color in enumerate(((0, 200, 255), (255, 0, 120))):
                picture = np.zeros((300, 420, 3), np.uint8)
                picture[:, :210] = color
                picture[:, 210:] = (255-color[0], 255-color[1], 255-color[2])
                cv2.imwrite(str(work/f'new{index}.png'), picture)
                ids.append(host.upload(work/f'new{index}.png'))
            manifest = synthetic_manifest(ids)
        host = Host(base)
        sc, result, original = judge_contract(host, poster, manifest, out)
        if not args.image:
            judge_unchanged(result, original)
            judge_replaced(result)
        judge_editor(sc['editorUrl'], out, args.wait)
    finally:
        if process:
            process.terminate()
    failed = [name for name, ok, _ in RESULTS if not ok]
    print(f'\n{len(RESULTS)-len(failed)} passed, {len(failed)} failed; screenshots in {out}')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
