"""Bounded headless host adapter. JSON stdin/stdout; no remote URL/credential access."""
import base64, io, json, os, pathlib, re, shutil, subprocess, sys, tempfile, difflib
ROOT=pathlib.Path(__file__).resolve().parent
import engine_core as engine
import cv2
from regions import solid_surfaces,photo_mask,contour_path,infer_photo_windows
from PIL import Image
from typography import bounded_font_fit,calibrate_regions,plain_background_patch

def host_fonts():
    fonts=engine_font_catalog()
    out=list(fonts)
    # Resolve actual collection faces and weights; index 0 is Songti Black, not Regular.
    from PIL import ImageFont
    collection='/System/Library/Fonts/Supplemental/Songti.ttc'
    if pathlib.Path(collection).is_file():
        for index in (0,1,3,6):
            try:
                family,style=ImageFont.truetype(collection,20,index=index).getname()
                weight=900 if 'Black' in style else 700 if 'Bold' in style else 300 if 'Light' in style else 400
                out.append((family,weight,collection,index))
            except OSError:pass
    # Include real Chinese sans faces; do not force every Chinese poster into Songti.
    for filename,indices in [('PingFang.ttc',(2,5,8)),('STHeiti Medium.ttc',(1,)),('Hiragino Sans GB.ttc',(0,2))]:
        path='/System/Library/Fonts/'+filename
        if not pathlib.Path(path).is_file():continue
        for index in indices:
            try:
                family,style=ImageFont.truetype(path,24,index=index).getname()
                weight=600 if any(v in style for v in ('Semibold','W6')) else 500 if 'Medium' in style else 400
                out.append((family,weight,path,index))
            except OSError:pass
    for weight,path in [(400,'/System/Library/Fonts/Supplemental/Arial.ttf'),(700,'/System/Library/Fonts/Supplemental/Arial Bold.ttf')]:
        if pathlib.Path(path).is_file():out.append(('Arial',weight,path,0))
    return out

engine_font_catalog=engine.font_catalog
engine.font_catalog=host_fonts
engine.fit_font=bounded_font_fit

def host_font_faces():
    if sys.platform!='darwin':return {}
    try:
        cache=pathlib.Path(tempfile.gettempdir())/'hoo-editable-vision-cache'
        result=subprocess.run(['xcrun','swift','-module-cache-path',str(cache),str(ROOT/'fonts.swift')],capture_output=True,text=True,timeout=30,check=True)
        return {(r['path'],r['index']):r['face'] for r in json.loads(result.stdout)}
    except (OSError,ValueError,subprocess.SubprocessError):return {}

def automatic_regions(path):
    if shutil.which('tesseract'):
        return None,'tesseract'
    if sys.platform=='darwin' and shutil.which('xcrun'):
        cache=pathlib.Path(tempfile.gettempdir())/'hoo-editable-vision-cache'
        result=subprocess.run(['xcrun','swift','-module-cache-path',str(cache),str(ROOT/'vision.swift'),str(path)],capture_output=True,text=True,timeout=90,check=True)
        return json.loads(result.stdout),'apple-vision'
    raise RuntimeError('OCR runtime unavailable: install Tesseract with chi_sim/eng or configure a supported host.')

def process(payload):
    source=payload.get('imageBase64','')
    if not isinstance(source,str) or len(source)>16000000:raise ValueError('Image input too large')
    if source.strip().startswith(('https://','http://','blob:','/')):raise ValueError('未收到海报图片字节，请先由宿主读取图片；不接受图片地址作为Base64')
    if source.startswith('data:'):
        if not re.match(r'^data:image/(png|jpeg|webp);base64,',source):raise ValueError('Unsupported image format')
        source=source.split(',',1)[1]
    try:data=base64.b64decode(source,validate=True)
    except Exception:raise ValueError('海报图片编码无效，原图保留')
    Image.MAX_IMAGE_PIXELS=17000000
    image=Image.open(io.BytesIO(data));image.load()
    if max(image.size)>4096:raise ValueError('Image exceeds 4096 pixels')
    with tempfile.TemporaryDirectory(prefix='hoo-editable-') as tmp:
        path=pathlib.Path(tmp)/'source.png';image.convert('RGB').save(path)
        detected,ocr=automatic_regions(path)
        if detected is None:
            # First pass is actual OCR, not reviewed fixture input.
            initial=engine.analyze(path);detected=[{k:l[k] for k in ('x','y','w','h','text','origin','ocrConfidence')} for l in initial['layers']]
        scene=payload.get('hostScene') or {};w,h=image.size
        host=[]
        for i,n in enumerate(scene.get('nodes',[])[:100]):
            if n.get('type')!='text':continue
            text=n.get('contentText',n.get('text',''))
            if not isinstance(text,str) or not text.strip() or len(text)>2000:continue
            r={k:round(float(n.get(s,0))*scale/100) for k,s,scale in [('x','x',w),('y','y',h),('w','width',w),('h','height',h)]}
            if r['x']<0 or r['y']<0 or r['w']<=0 or r['h']<=0 or r['x']+r['w']>w or r['y']+r['h']>h:continue
            host.append({**r,'text':text,'origin':'host-model-auto'})
        # Host model may group OCR lines; retain its provenance, never call it Tesseract output.
        regions,calibration=calibrate_regions(host,detected,w,h) if host else (detected,[])
        alignments={r['text']:r.get('align','left') for r in regions};faces=host_font_faces()
        engine.fit_font=lambda text,mask,fonts:bounded_font_fit(text,mask,fonts,alignments.get(text,'left'),faces)
        doc=engine.analyze(path,regions=regions)
        pixels=cv2.imread(str(path))
        for layer,region in zip(doc['layers'],regions):
            clean=plain_background_patch(pixels,layer)
            if clean is not None:layer['patch']=engine.png_url(clean);layer['patchMethod']='flat-background-surrounding-pixels'
            if region.get('lineAdvance'):layer['lineHeight']=max(.5,min(3,region['lineAdvance']/max(1,layer['fs'])))
        for layer in doc['layers']:
            if layer['h']>layer['w']*2.8 and len(layer['text'].strip())>=4 and '\n' not in layer['text'] and not re.search(r'[\u3400-\u9fff]',layer['text']):
                x,y,bw,bh=[layer[k] for k in ('x','y','w','h')];rotated=cv2.rotate(engine.segment_text(pixels[y:y+bh,x:x+bw]),cv2.ROTATE_90_CLOCKWISE)
                fit=bounded_font_fit(layer['text'],rotated,host_fonts(),faces=faces)
                if fit:layer.update(fit)
                layer['rotation']=-90;layer['layoutBox']={'x':x+bw/2-bh/2,'y':y+bh/2-bw/2,'w':bh,'h':bw}
        ai=None
        if payload.get('mode')=='repair':
            if payload.get('cleanedImageBase64'):
                encoded=payload['cleanedImageBase64']
                if not isinstance(encoded,str) or not re.match(r'^data:image/(png|jpeg|webp);base64,',encoded) or len(encoded)>16000000:raise ValueError('Invalid cleaned image bytes')
                candidate=Image.open(io.BytesIO(base64.b64decode(encoded.split(',',1)[1],validate=True))).convert('RGB')
                if max(candidate.size)>4096:raise ValueError('Cleaned image exceeds bounds')
                candidate=candidate.resize((w,h),Image.Resampling.LANCZOS)
                ai=cv2.cvtColor(engine.np.array(candidate),cv2.COLOR_RGB2BGR)
            for layer in doc['layers']:
                pad=max(5,min(20,round(layer['fs']*.22)))
                x=max(0,layer['x']-pad);y=max(0,layer['y']-pad);right=min(w,layer['x']+layer['w']+pad);bottom=min(h,layer['y']+layer['h']+pad)
                region=dict(x=x,y=y,w=right-x,h=bottom-y)
                flat=plain_background_patch(pixels,region)
                clean=ai[y:bottom,x:right].copy() if ai is not None else flat
                if ai is not None and flat is not None:
                    colour=engine.np.median(flat.reshape(-1,3),axis=0);candidate=clean.astype(float);median=engine.np.median(candidate.reshape(-1,3),axis=0)
                    clean=engine.np.clip(candidate+(colour-median),0,255).astype('uint8')
                    if engine.np.mean(engine.np.max(engine.np.abs(clean.astype(float)-colour),axis=2)>45)>.01:clean=flat
                if clean is not None:
                    # Keep neighbouring unedited lettering outside this region's glyph box intact.
                    for other in doc['layers']:
                        if other is layer:continue
                        ox=max(x,other['x']);oy=max(y,other['y']);orr=min(right,other['x']+other['w']);obb=min(bottom,other['y']+other['h'])
                        if ox<orr and oy<obb and flat is None:clean[oy-y:obb-y,ox-x:orr-x]=pixels[oy:obb,ox:orr]
                    layer.update(px=x,py=y,pw=right-x,ph=bottom-y,patch=engine.png_url(clean),patchMethod='ai-mask-composite' if ai is not None else 'expanded-flat-background')
            doc['cleanup']={'version':1,'method':'ai-mask-composite' if ai is not None else 'local-flat-background','scope':'original source text regions only; untouched source pixels remain immutable'}
        doc['ocrEngine']=ocr;doc['automaticOcrCandidates']=detected
        doc['hostModelRegions']=len(host)
        doc['regionCalibration']=calibration
        doc['warnings']=[warning.replace('Do not activate patches without review.','Direct edits are drafts; cleanup quality is not approved.') for warning in doc['warnings']]
        doc['warnings']+=['Local cleanup and font candidates remain approximate; direct edits are drafts, not quality approval.']
        doc['surfaces'],surface_masks=solid_surfaces(pixels,regions,True)
        inferred=infer_photo_windows(pixels,surface_masks,regions) if not any(n.get('type')=='image' for n in scene.get('nodes',[])) else []
        photo_nodes=list(scene.get('nodes',[]))
        for frame in inferred:photo_nodes.append({'type':'image','x':frame['x']/w*100,'y':frame['y']/h*100,'width':frame['w']/w*100,'height':frame['h']/h*100,'mask':'path','pathData':frame['pathData'],'origin':frame['origin'],'_pixelMask':frame['_pixelMask']})
        frames=[]
        for n in photo_nodes[:120]:
            if len(frames)>=20:break
            if n.get('type')!='image':continue
            x,y,bw,bh=[round(float(n.get(k,0))*s/100) for k,s in [('x',w),('y',h),('width',w),('height',h)]]
            if not(0<=x<x+bw<=w and 0<=y<y+bh<=h):continue
            crop=pixels[y:y+bh,x:x+bw].copy();overlap=[];mask=photo_mask(n,bw,bh) if n.get('_pixelMask') is None else cv2.erode(n['_pixelMask'],engine.np.ones((3,3),engine.np.uint8))
            for layer in doc['layers']:
                lx=max(x,layer['px']);ly=max(y,layer['py']);lr=min(x+bw,layer['px']+layer['pw']);lb=min(y+bh,layer['py']+layer['ph'])
                if lx<lr and ly<lb and engine.np.mean(mask[ly-y:lb-y,lx-x:lr-x]>0)>.05:
                    overlap.append(layer['text']);patch=engine.cv2.imdecode(engine.np.frombuffer(base64.b64decode(layer['patch'].split(',',1)[1]),dtype='uint8'),engine.cv2.IMREAD_COLOR)
                    crop[ly-y:lb-y,lx-x:lr-x]=patch[ly-layer['py']:lb-layer['py'],lx-layer['px']:lr-layer['px']]
            # A photography region is not safe to erase automatically. This is a review candidate.
            # Avoid inventing triangular/black photo-removal artefacts with full-frame TELEA.
            left=pixels[max(0,y-8):y,x:x+bw];right=pixels[y+bh:min(h,y+bh+8),x:x+bw]
            samples=engine.np.concatenate([a.reshape(-1,3) for a in (left,right) if a.size]) if left.size or right.size else pixels.reshape(-1,3)[::50]
            colour=engine.np.median(samples,axis=0);patch=engine.np.zeros((bh,bw,4),dtype='uint8');patch[:,:,:3]=colour;patch[:,:,3]=mask
            edge_overlay=cv2.cvtColor(pixels[y:y+bh,x:x+bw],cv2.COLOR_BGR2BGRA)
            edge_overlay[:,:,3]=cv2.subtract(mask,cv2.erode(mask,engine.np.ones((5,5),engine.np.uint8))) if n.get('mask')!='rect' else engine.np.zeros_like(mask)
            path=contour_path(mask) if n.get('mask') in ('polygon','path') else None
            frames.append(dict(id='image-'+str(len(frames)),x=x,y=y,w=bw,h=bh,source=engine.png_url(crop),alphaMask=engine.png_url(engine.np.dstack([engine.np.full_like(mask,255)]*3+[mask])),borderOverlay=engine.png_url(edge_overlay),patch=engine.png_url(patch),patchStatus='unverified',origin=n.get('origin','host-model-auto'),overlapTexts=overlap,mask='path' if path else n.get('mask','rect'),pathData=path,rotation=n.get('rotation',0),cleanupMethod='surrounding-colour-candidate'))
        doc['imageFrames']=frames
        manifest=payload.get('manifest') or {}
        clean=lambda t:''.join(c for c in str(t).casefold() if c.isalnum())
        visible=''.join(clean(r['text']) for r in regions)
        comparisons=[{'field':key,'visibleMatch':clean(text) in visible,'closestSimilarity':round(max([difflib.SequenceMatcher(None,clean(text),clean(r['text'])).ratio() for r in regions] or [0]),3)} for key,text in manifest.items() if key in ('title','body') and isinstance(text,str) and text.strip()]
        doc['manifestComparison']={'provided':bool(manifest),'comparisons':comparisons,'policy':'Comparison only; visible text is never silently replaced by source copy.'}
        return doc
if __name__=='__main__':
    try:
        raw=sys.stdin.read(20000001)
        if len(raw)>20000000:raise ValueError('Request too large')
        result=process(json.loads(raw));sys.stdout.write(json.dumps(result,ensure_ascii=False))
    except Exception as error:
        print(json.dumps({'error':str(error)},ensure_ascii=False));sys.exit(1)
