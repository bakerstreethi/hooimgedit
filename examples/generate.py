"""Create two original demonstration posters. No third-party photos or templates.

Geometry here draws source posters. It is never passed to the recognition tool.
Fonts are installed locally; no font binaries are copied or distributed.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import math
ROOT=Path(__file__).resolve().parent
def font(size):
    for path in ('/System/Library/Fonts/Supplemental/Arial Bold.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf','C:/Windows/Fonts/arialbd.ttf'):
        if Path(path).exists():return ImageFont.truetype(path,size)
    raise RuntimeError('Install Arial or DejaVu Sans to generate examples')

def landscape():
    image=Image.new('RGB',(720,540))
    p=image.load()
    for y in range(540):
        for x in range(720):p[x,y]=(int(90+120*y/540),int(155+38*y/540),int(183+12*y/540))
    d=ImageDraw.Draw(image)
    d.ellipse((480,50,600,170),fill='#f9db8c')
    d.polygon([(0,440),(180,130),(370,440)],fill='#8babad')
    d.polygon([(130,540),(430,180),(720,500),(720,540)],fill='#537d83')
    d.polygon([(0,480),(350,330),(570,540),(0,540)],fill='#254e5c')
    d.rectangle((0,490,720,540),fill='#1d646c')
    return image

def main():
    art=landscape();art.save(ROOT/'replacement.png')
    p=Image.new('RGB',(720,960),'#f5f0e5');d=ImageDraw.Draw(p)
    d.text((48,36),'HOO / OPEN STUDIO',font=font(18),fill='#21483f')
    d.text((48,102),'MAKE ROOM',font=font(68),fill='#21483f')
    d.text((48,184),'FOR SLOW DAYS',font=font(58),fill='#b74b2a')
    d.text((48,286),'A SMALL GUIDE TO QUIETER WEEKENDS',font=font(19),fill='#21483f')
    p.paste(art.resize((624,440)),(48,350))
    d.text((48,826),'WALK / REST / BEGIN AGAIN',font=font(24),fill='#21483f')
    d.text((48,902),'ORIGINAL DEMO ART / CC0',font=font(14),fill='#21483f')
    p.save(ROOT/'slow-days.png')
    p=Image.new('RGB',(720,960),'#f5f0e5');d=ImageDraw.Draw(p)
    d.rectangle((0,0,720,38),fill='#21483f');d.rectangle((0,0,30,960),fill='#21483f')
    d.text((64,80),'TAKE THE',font=font(66),fill='#b74b2a')
    d.text((64,162),'SCENIC ROUTE',font=font(58),fill='#21483f')
    d.text((64,262),'LESS RUSH. MORE ROOM.',font=font(25),fill='#21483f')
    scene=art.resize((720,510));mask=Image.new('L',scene.size);md=ImageDraw.Draw(mask)
    top=[(x,int(74+45*math.sin(x/150)+9*math.sin(x/13))) for x in range(0,720,3)]
    md.polygon(top+[(719,510),(0,510)],fill=255);p.paste(scene,(0,450),mask)
    d=ImageDraw.Draw(p);d.line([(x,y+450)for x,y in top],fill='white',width=6)
    d.arc((580,300,660,440),230,510,fill='#b74b2a',width=4)
    d.text((66,350),'ORIGINAL DEMO / CC0',font=font(16),fill='#21483f')
    p.save(ROOT/'scenic-route.png')

if __name__=='__main__':main()
