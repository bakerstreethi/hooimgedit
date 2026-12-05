"""Pixel tools for solid surfaces and observed photo-window masks; no generative calls."""
import cv2,numpy as np,re

def contour_path(mask):
    h,w=mask.shape;contours,_=cv2.findContours(mask,cv2.RETR_CCOMP,cv2.CHAIN_APPROX_SIMPLE);parts=[]
    for c in sorted(contours,key=cv2.contourArea,reverse=True)[:35]:
        if cv2.contourArea(c)<max(12,w*h*.0001):continue
        points=cv2.approxPolyDP(c,max(.6,cv2.arcLength(c,True)*.002),True).reshape(-1,2)
        parts.append('M'+' L'.join('%.2f %.2f'%(x/w*100,y/h*100)for x,y in points)+' Z')
    path=' '.join(parts)
    return path if len(path)<=4000 else None

def solid_surfaces(image,text_regions,with_masks=False):
    h,w=image.shape[:2];small=cv2.resize(image,(max(1,w//4),max(1,h//4)))
    edge=np.concatenate([small[0],small[-1],small[:,0],small[:,-1]])
    bins=(edge//20)*20;colours,counts=np.unique(bins,axis=0,return_counts=True);out=[];masks=[]
    for index in np.argsort(counts)[::-1][:8]:
        group=edge[np.all(bins==colours[index],axis=1)];colour=np.median(group,axis=0)
        if len(group)<len(edge)*.04:continue
        if any(np.max(np.abs(colour-np.array([int(s['fill'][i:i+2],16) for i in (5,3,1)])))<25 for s in out):continue
        mask=(np.max(np.abs(image.astype(float)-colour),axis=2)<18).astype('uint8')*255
        count,labels,stats,_=cv2.connectedComponentsWithStats(mask)
        keep=np.zeros_like(mask)
        for label in range(1,count):
            x,y,bw,bh,area=stats[label]
            if area>w*h*.025 and (x==0 or y==0 or x+bw==w or y+bh==h):keep[labels==label]=255
        if cv2.countNonZero(keep)<w*h*.04:continue
        # Text on a flat surface belongs above it, not a hole in that surface.
        for r in text_regions:
            x,y,bw,bh=(int(r[k])for k in ('x','y','w','h'));roi=keep[y:y+bh,x:x+bw]
            if roi.size and np.mean(roi>0)>.4:keep[y:y+bh,x:x+bw]=255
        path=contour_path(keep)
        if path:masks.append(keep);out.append(dict(id='surface-'+str(len(out)),role='accent' if float(np.max(colour)-np.min(colour))>45 else 'background',fill='#%02x%02x%02x'%tuple(np.rint(colour[::-1]).astype(int)),pathData=path,origin='pixel-edge-connected-flat-surface',confidence='candidate'))
    ranked=sorted(zip(out,masks),key=lambda item:float(np.mean(item[1]>0))+(0.1 if np.mean(item[1][0]>0)>.2 else 0),reverse=True)[:2]
    out=[item[0] for item in ranked];masks=[item[1] for item in ranked]
    for i,item in enumerate(out):item['id']='surface-'+str(i)
    return (out,masks) if with_masks else out

def photo_mask(node,width,height):
    mask=np.full((height,width),255,dtype=np.uint8);kind=node.get('mask','rect')
    if kind=='polygon' and len(node.get('points',[]))>=3:
        mask[:]=0;points=np.array([[p['x']*width/100,p['y']*height/100]for p in node['points']],np.int32);cv2.fillPoly(mask,[points],255)
    elif kind=='path' and re.fullmatch(r'[MLZmlz0-9., +eE\-]+',node.get('pathData','')):
        mask[:]=0
        for part in re.split(r'[Mm]',node['pathData']):
            values=[float(v) for v in re.findall(r'-?\d+(?:\.\d+)?',part)]
            if len(values)<6 or len(values)%2:continue
            points=np.array([[values[i]*width/100,values[i+1]*height/100] for i in range(0,len(values),2)],np.int32);region=np.zeros_like(mask);cv2.fillPoly(region,[points],255);mask=cv2.bitwise_xor(mask,region)
    elif kind=='circle':
        mask[:]=0;cv2.ellipse(mask,(width//2,height//2),(width//2,height//2),0,0,360,255,-1)
    # Inset mask retains original white/hand-drawn window edge when swapping a photo.
    if kind!='rect':mask=cv2.erode(mask,np.ones((3,3),np.uint8))
    return mask

def infer_photo_windows(image,surface_masks,text_regions):
    """Detect a large textured window behind flat surfaces; output remains a pixel candidate."""
    if not surface_masks:return []
    h,w=image.shape[:2];background=np.maximum.reduce(surface_masks)
    if np.mean(background>0)<.15 or np.mean(background[:max(1,h//3)]>0)<.55:return []
    foreground=255-background
    for r in text_regions:
        x,y,bw,bh=(int(r[k])for k in ('x','y','w','h'));foreground[y:y+bh,x:x+bw]=0
    dense=cv2.morphologyEx(foreground,cv2.MORPH_OPEN,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(11,11)));dense=cv2.morphologyEx(dense,cv2.MORPH_CLOSE,np.ones((9,9),np.uint8))
    contours,_=cv2.findContours(dense,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE);out=[]
    for contour in sorted(contours,key=cv2.contourArea,reverse=True)[:4]:
        area=cv2.contourArea(contour)
        if area<w*h*.08 or area>w*h*.88:continue
        x,y,bw,bh=cv2.boundingRect(contour)
        if bw<w*.15 or bh<h*.12:continue
        mask=np.zeros((h,w),np.uint8);cv2.drawContours(mask,[contour],-1,255,-1)
        local=mask[y:y+bh,x:x+bw];path=contour_path(local)
        if path:out.append(dict(x=x,y=y,w=bw,h=bh,pathData=path,mask='path',origin='pixel-flat-surface-complement-photo-candidate',confidence='candidate',_pixelMask=local))
    return out
