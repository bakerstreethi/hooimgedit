"""Host typography bounds and OCR geometry calibration; independent owned rendering core."""
import difflib, math
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

def normalized(text):return ''.join(c for c in str(text).casefold() if c.isalnum())

def calibrate_regions(host,detected,width,height):
    result=[];used=set();calibrations=[]
    for index,region in enumerate(host):
        query=normalized(region['text']);best=None
        if not query:continue
        for start,first in enumerate(detected):
            if not normalized(first.get('text','')):continue
            cx=first['x']+first['w']/2;cy=first['y']+first['h']/2
            if not(region['x']-width*.025<=cx<=region['x']+region['w']+width*.025 and region['y']-height*.025<=cy<=region['y']+region['h']+height*.025):continue
            group=[start]
            for count in range(6):
                chunks=[detected[i] for i in group];joined=''.join(normalized(r['text']) for r in chunks)
                similarity=difflib.SequenceMatcher(None,query,joined).ratio()
                if similarity>=.78 and (best is None or similarity>best[0]):best=(similarity,list(group))
                last=detected[group[-1]];candidates=[]
                for n,r in enumerate(detected):
                    if n in group:continue
                    gap=r['y']-(last['y']+last['h']);overlap=max(0,min(first['x']+first['w'],r['x']+r['w'])-max(first['x'],r['x']))
                    if -.15*last['h']<=gap<=2*max(last['h'],r['h']) and r['y']>last['y'] and overlap>=.3*min(first['w'],r['w']):candidates.append((gap,n))
                if not candidates or len(joined)>len(query)*1.3:break
                group.append(min(candidates)[1])
        if best:
            similarity,ids=best;chunks=[detected[i] for i in ids];x=min(r['x'] for r in chunks);y=min(r['y'] for r in chunks);right=max(r['x']+r['w'] for r in chunks);bottom=max(r['y']+r['h'] for r in chunks)
            corrected={**region,'x':x,'y':y,'w':right-x,'h':bottom-y,'origin':'host-model-ocr-calibrated'}
            # Add line breaks only when every visible character agrees; never correct text silently.
            if normalized(region['text'])==''.join(normalized(r['text']) for r in chunks) and len(chunks)>1:corrected['text']='\n'.join(r['text'] for r in chunks)
            if len(chunks)>1:
                corrected['lineAdvance']=sum(chunks[i+1]['y']-chunks[i]['y'] for i in range(len(chunks)-1))/(len(chunks)-1)
                centers=[r['x']+r['w']/2 for r in chunks];lefts=[r['x'] for r in chunks];rights=[r['x']+r['w'] for r in chunks]
                if max(centers)-min(centers)<(right-x)*.08:corrected['align']='center'
                elif max(rights)-min(rights)<(right-x)*.04:corrected['align']='right'
            result.append(corrected);used.update(ids);calibrations.append({'hostIndex':index,'similarity':round(similarity,3),'ocrLines':len(ids),'originalBox':{k:region[k] for k in ('x','y','w','h')},'correctedBox':{k:corrected[k] for k in ('x','y','w','h')}})
        else:result.append(region)
    for i,region in enumerate(detected):
        if i in used or not normalized(region.get('text','')) or region.get('ocrConfidence',100)<35:continue
        if any((normalized(region['text']) in normalized(r['text']) or difflib.SequenceMatcher(None,normalized(region['text']),normalized(r['text'])).ratio()>.6) and max(0,min(r['x']+r['w'],region['x']+region['w'])-max(r['x'],region['x']))*max(0,min(r['y']+r['h'],region['y']+region['h'])-max(r['y'],region['y']))>region['w']*region['h']*.3 for r in result):continue
        result.append(region)
    return result[:100],calibrations

def bounded_font_fit(text,mask,fonts,align='left',faces=None):
    if not text or len(text)>500:return None
    h,w=mask.shape;pts=cv2.findNonZero(mask)
    if pts is None:return None
    tx,ty,tw,th=cv2.boundingRect(pts);target=mask[ty:ty+th,tx:tx+tw]>0;best=None
    pen=ImageDraw.Draw(Image.new('L',(1,1)))
    for family,weight,path,index in fonts:
        try:
            def bounds(size):
                font=ImageFont.truetype(path,size,index=index)
                return font,pen.multiline_textbbox((0,0),text,font=font,spacing=round(size*.2),align=align)
            low,high=1,max(2,min(512,h*2))
            while low<high:
                middle=(low+high+1)//2;_,box=bounds(middle)
                if box[2]-box[0]<=w*1.01 and box[3]-box[1]<=h*1.01:low=middle
                else:high=middle-1
            for size in sorted({max(1,round(low*r)) for r in (.85,.93,1)}):
                font,box=bounds(size);rw,rh=math.ceil(box[2]-box[0]),math.ceil(box[3]-box[1])
                if rw<1 or rh<1 or rw>w*1.03 or rh>h*1.03:continue
                image=Image.new('L',(rw,rh));ImageDraw.Draw(image).multiline_text((-box[0],-box[1]),text,font=font,fill=255,spacing=round(size*.2),align=align)
                pixels=np.array(image);p=cv2.findNonZero(pixels)
                if p is None:continue
                x,y,pw,ph=cv2.boundingRect(p);glyph=pixels[y:y+ph,x:x+pw];pred=cv2.resize(glyph,(tw,th))>127
                score=float(np.sum(pred&target)/max(1,np.sum(pred|target)))-.4*abs(math.log(pw/max(1,tw)))-.4*abs(math.log(ph/max(1,th)))
                if best is None or score>best['fitScore']:best={'font':family,'weight':weight,'fs':size,'fitScore':round(score,4),'fitMethod':'bounded-real-render','lineHeight':1.2,**({'fontFace':faces[(path,index)]} if faces and (path,index) in faces else {})}
        except (OSError,ValueError):continue
    return best

def plain_background_patch(image,layer):
    """Repair flat-paper text from clean surrounding pixels, avoiding TELEA glyph ghosts.

    Only use when the whole surrounding ring agrees on the background colour.
    Photo/gradient regions keep the supplied inpainting candidate.
    """
    x,y,w,h=(int(layer[k]) for k in ('x','y','w','h'));H,W=image.shape[:2]
    pad=12
    if x<pad or y<pad or x+w+pad>W or y+h+pad>H:return None
    left=image[y:y+h,x-pad:x-3];right=image[y:y+h,x+w+3:x+w+pad]
    ring=np.concatenate([left.reshape(-1,3),right.reshape(-1,3)])
    median=np.median(ring,axis=0)
    if np.mean(np.max(np.abs(ring.astype(float)-median),axis=1)<18)<.6:return None
    crop=image[y:y+h,x:x+w]
    if np.percentile(np.max(np.abs(crop.astype(float)-median),axis=2),95)<30:return None
    def clean_rows(strip):
        return np.array([np.median(row[np.max(np.abs(row.astype(float)-median),axis=1)<18],axis=0) if np.any(np.max(np.abs(row.astype(float)-median),axis=1)<18) else median for row in strip])
    l=clean_rows(left);r=clean_rows(right);t=np.linspace(0,1,w)[None,:,None]
    reference=np.rint(np.clip(l[:,None,:]*(1-t)+r[:,None,:]*t,0,255)).astype('uint8')
    # Replace ink only, retaining existing paper pixels between glyphs instead of painting a flat rectangle.
    ink=(np.max(np.abs(crop.astype(float)-reference.astype(float)),axis=2)>18).astype('uint8')*255
    ink=cv2.dilate(ink,np.ones((3,3),np.uint8))
    repaired=cv2.inpaint(crop,ink,3,cv2.INPAINT_TELEA).astype(float)
    amplitude=float(np.percentile(np.max(np.abs(ring.astype(float)-median),axis=1),60))
    repaired=np.rint(np.clip(repaired,reference.astype(float)-amplitude,reference.astype(float)+amplitude)).clip(0,255).astype('uint8')
    return np.where(ink[:,:,None]>0,repaired,crop)
