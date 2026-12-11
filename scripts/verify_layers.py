#!/usr/bin/env python3
"""Frame interactions in the real editor: controls stay reachable, edges resize, wheel/pinch zoom, window shape, delete/restore.
Uses a generic synthetic poster with one very large cut-out (more than 60% of the picture) and one small one."""
import json, sys, tempfile
from pathlib import Path
import numpy as np, cv2
sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_e2e as v
from playwright.sync_api import sync_playwright

check = v.check


def main():
    tmp = Path(tempfile.mkdtemp())
    poster = tmp/'poster.png'
    v.synthetic_poster(poster)
    for name, c in (('new.png', (40, 160, 150)),):
        im = np.zeros((500, 900, 3), np.uint8); im[:] = c; im[:, 450:] = (50, 100, 230)
        cv2.imwrite(str(tmp/name), im)
    manifest = {'imageSize': [800, 1200], 'elements': [
        {'label': 'headline', 'action': 'text', 'box': [55, 50, 790, 175], 'text': 'SUMMER SALE'},
        {'label': 'big subject', 'action': 'cutout', 'box': [0, 280, 800, 1200]},
        {'label': 'small sticker', 'action': 'cutout', 'box': [640, 1040, 790, 1190]}]}
    process, base = v.start_local(tmp)
    try:
        host = v.Host(base)
        uid = host.upload(poster)
        r = host.rpc('tools/call', {'name': 'edit_poster', 'arguments': {'uploadId': uid, 'manifest': manifest}}, 2)['result']
        url = (r.get('structuredContent') or json.loads(r['content'][0]['text']))['editorUrl']
        with sync_playwright() as p:
            browser = p.chromium.launch()
            ctx = browser.new_context(viewport={'width': 1280, 'height': 900})
            page = ctx.new_page(); errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(url)
            for _ in range(60):
                page.wait_for_timeout(2000)
                if page.locator('#stage .node.photo').count() >= 1:
                    break
            page.wait_for_timeout(1000)
            nodes = page.locator('#stage .node.photo')
            check('the cut-outs became layers', nodes.count() >= 1, str(nodes.count()))
            total = nodes.count()
            # phone: two-finger pinch on the selected picture
            mctx = browser.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            mp = mctx.new_page(); merrors = []
            mp.on('pageerror', lambda e: merrors.append(str(e)))
            mp.goto(url)
            for _ in range(60):
                mp.wait_for_timeout(1500)
                if mp.locator('#stage .node.photo').count() >= 1:
                    break
            mp.wait_for_timeout(800)
            mp.screenshot(path='/tmp/vl_phone.png')
            n = mp.locator('#stage .node.photo').first
            bb = n.bounding_box()
            mp.evaluate("document.body.dataset.panel='layers'"); mp.locator('#layers button.layer', has_text='big subject').click(); mp.wait_for_timeout(400); mp.evaluate("document.body.dataset.panel=''")
            mp.set_input_files('#replace', str(tmp/'new.png')); mp.wait_for_timeout(1500)
            mp.evaluate("document.querySelector('#shapetoggle').click()"); mp.wait_for_timeout(400)
            bb = mp.locator('#stage .node.photo.active').bounding_box()
            vh = 844
            bb = {'x': max(bb['x'], 0), 'y': max(bb['y'], 60), 'width': min(bb['width'], 390-max(bb['x'], 0)), 'height': min(bb['height'], vh-120-max(bb['y'], 60))}
            ok_state = mp.evaluate("!!document.querySelector('#stage .node.photo.active')")
            cdp = mctx.new_cdp_session(mp)
            cx, cy = bb['x']+bb['width']/2, bb['y']+bb['height']/2
            def touch(kind, pts): cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x, 'y': y, 'id': i} for i, (x, y) in enumerate(pts)]})
            z0 = mp.evaluate("(()=>{const i=document.querySelector('#stage .node.photo.active .photo-content img');return i?i.style.transform:''})()")
            touch('touchStart', [(cx-20, cy), (cx+20, cy)])
            for step in range(1, 9): touch('touchMove', [(cx-20-step*8, cy), (cx+20+step*8, cy)])
            touch('touchEnd', []); mp.wait_for_timeout(500)
            z1 = mp.evaluate("(()=>{const i=document.querySelector('#stage .node.photo.active .photo-content img');return i?i.style.transform:''})()")
            check('two-finger pinch on the selected picture zooms it', ok_state and 'scale' in z1 and z1 != z0, f'{z0!r} -> {z1!r}')
            check('no script errors (phone)', not merrors, str(merrors)[:200])
            big = page.locator('#stage .node.photo').first
            check('a large cut-out (>60% of the poster) is a normal layer, not the background', 'bg' not in (big.get_attribute('class') or ''))
            page.set_input_files('#replace', str(tmp/'new.png')) if False else None
            big.click(position={'x': 60, 'y': 60}, force=True); page.wait_for_timeout(300)
            page.set_input_files('#replace', str(tmp/'new.png')); page.wait_for_timeout(1500)
            mask = page.evaluate("getComputedStyle(document.querySelector('#stage .node.photo.active .photo-content')).maskImage")
            check('a replaced picture keeps the window shape by default', mask not in ('none', '', None), str(mask)[:40])
            page.click('#shapetoggle'); page.wait_for_timeout(300)
            mask = page.evaluate("getComputedStyle(document.querySelector('#stage .node.photo.active .photo-content')).maskImage")
            check('"no window shape" turns the clipping off', mask in ('none', '', None), str(mask)[:40])
            left0 = page.evaluate("document.querySelector('#stage .node.photo.active').style.left")
            # wheel zoom (also trackpad pinch) sets the composition
            c = page.locator('#stage .node.photo.active').bounding_box()
            vx0, vx1, vy0, vy1 = max(c['x'], 0), min(c['x']+c['width'], 1280), max(c['y'], 0), min(c['y']+c['height'], 900)
            page.mouse.move((vx0+vx1)/2, (vy0+vy1)/2)
            hit = page.evaluate(f"(()=>{{const e=document.elementFromPoint({(vx0+vx1)/2},{(vy0+vy1)/2});return e?e.className+'|'+(e.closest('.node')||{{}}).className:null}})()")
            page.mouse.wheel(0, -400); page.wait_for_timeout(600)
            zoom = page.evaluate("+document.querySelector('#vzoom').value")
            dbg = page.evaluate("[document.querySelector('#stage .node.photo.active .photo-content img').style.transform, document.querySelector('#viewbox').hidden]")
            check('mouse wheel / trackpad pinch zooms the picture inside its frame', zoom > 110, f'zoom {zoom} {dbg} hit {hit}')
            page.click('#shapetoggle'); page.wait_for_timeout(300)
            # controls never leave the canvas, even with the frame dragged to the corner
            node = page.locator('#stage .node.photo.active')
            mover = node.locator('.mover').bounding_box()
            stage = page.locator('#stage').bounding_box()
            page.mouse.move(mover['x']+16, mover['y']+16); page.mouse.down()
            page.mouse.move(stage['x']-300, stage['y']-300, steps=10); page.mouse.up(); page.wait_for_timeout(400)
            inside = {}
            for cls in ('mover', 'del', 'handle', 'rot'):
                b = page.locator(f'#stage .node.photo.active .{cls}').bounding_box()
                inside[cls] = b is not None and b['x'] >= stage['x']-1 and b['y'] >= stage['y']-1 and b['x']+b['width'] <= stage['x']+stage['width']+1 and b['y']+b['height'] <= stage['y']+stage['height']+1
            check('mover, delete, resize and rotate buttons stay inside the canvas', all(inside.values()), str(inside))
            # edge resize is free (no proportional lock)
            before = page.evaluate("(()=>{const n=document.querySelector('#stage .node.photo.active');return [n.offsetWidth,n.offsetHeight]})()")
            e = page.locator('#stage .node.photo.active .eh-e').bounding_box()
            page.mouse.move(e['x']+e['width']/2, e['y']+e['height']/2); page.mouse.down(); page.mouse.move(e['x']+e['width']/2-60, e['y']+e['height']/2, steps=6); page.mouse.up(); page.wait_for_timeout(400)
            after = page.evaluate("(()=>{const n=document.querySelector('#stage .node.photo.active');return [n.offsetWidth,n.offsetHeight]})()")
            check('dragging a side edge changes only that dimension', after[0] < before[0]-30 and abs(after[1]-before[1]) <= 1, f'{before} -> {after}')
            # a picture the user put in is deleted as a picture (original comes back); a second delete erases the original element
            page.locator('#stage .node.photo.active .del').click(force=True); page.wait_for_timeout(800)
            check('deleting a picture I put in removes that picture, not the frame', page.locator('#layers .layer.gone').count() == 0 and page.locator('#stage .node.photo').count() == total, str(page.locator('#layers .layer.gone').count()))
            page.locator('#stage .node.photo.active .del').click(force=True); page.wait_for_timeout(3000)
            gone = page.locator('#layers .layer.gone')
            check('deleting an original element erases it and keeps it in the list for restoring', gone.count() >= 1, str(gone.count()))
            if gone.count():
                gone.first.click(); page.wait_for_timeout(600)
                check('restoring brings the layer back on the canvas', page.locator('#stage .node.photo').count() == total)
                # drag far away, then bring it home
                page.locator('#layers button.layer', has_text='big subject').click(); page.wait_for_timeout(300)
                x0 = page.evaluate("document.querySelector('#stage .node.photo.active').style.left")
                mv = page.locator('#stage .node.photo.active .mover').bounding_box()
                page.mouse.move(mv['x']+16, mv['y']+16); page.mouse.down(); page.mouse.move(mv['x']+200, mv['y']+120, steps=6); page.mouse.up(); page.wait_for_timeout(300)
                x1 = page.evaluate("document.querySelector('#stage .node.photo.active').style.left")
                page.evaluate("document.querySelector('#homebtn').click()"); page.wait_for_timeout(300)
                x2 = page.evaluate("document.querySelector('#stage .node.photo.active').style.left")
                check('"back to its original place" returns a moved frame', x2 == left0 and x2 != x1, f'{left0} ... {x1} -> {x2}')
            check('no script errors (desktop)', not errors, str(errors)[:200])
            browser.close()
    finally:
        process.terminate()
    failed = [n for n, ok, _ in v.RESULTS if not ok]
    print(f'\n{len(v.RESULTS)-len(failed)} passed, {len(failed)} failed')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
