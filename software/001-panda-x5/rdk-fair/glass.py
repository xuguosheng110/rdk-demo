"""Static material for the 480x320 screen. Never feed camera pixels to this module."""
import os
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFilter

ENABLED = os.environ.get('RDK_FAIR_GLASS', '1').lower() not in ('0', 'off', 'false')
WHITE = '#F8FCFF'
INK = '#102443'
BLUE = '#2164D8'
RESAMPLE = getattr(Image, 'Resampling', Image)
LANCZOS = RESAMPLE.LANCZOS


@lru_cache(1)
def _wall():
    # Small, fixed artwork. One blur for the wallpaper and one for the
    # refracted layer used inside every card, never for a video frame.
    im = Image.new('RGB', (120, 80), '#20265D')
    d = ImageDraw.Draw(im)
    d.ellipse((-58, 15, 89, 125), fill='#007BB0')
    d.ellipse((68, -42, 178, 64), fill='#8758D3')
    d.ellipse((95, -30, 158, 35), fill='#E684BB')
    d.ellipse((4, 41, 126, 161), fill='#456AE2')
    d.ellipse((53, 57, 147, 135), fill='#33B8CB')
    d.arc((-47, -128, 94, 55), 26, 124, fill='#6CE0F1', width=3)
    d.arc((43, 18, 205, 116), 184, 281, fill='#FFCEDD', width=3)
    return tuple(im.filter(ImageFilter.GaussianBlur(radius)).resize((480, 320),
                 RESAMPLE.BICUBIC) for radius in (1.8, 6))


def canvas():
    return _wall()[0].copy()


@lru_cache(48)
def _shape(w, h, r):
    size = (w*2, h*2)
    mask = Image.new('L', size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0]-1, size[1]-1), r*2, fill=255)
    rim = Image.new('L', size)
    ImageDraw.Draw(rim).rounded_rectangle((1, 1, size[0]-2, size[1]-2), r*2,
                                          outline=255, width=2)
    return mask.resize((w,h), LANCZOS), rim.resize((w,h), LANCZOS)


@lru_cache(64)
def _material(x, y, w, h, r, tint, opacity):
    mask, rim = _shape(w, h, r)
    tile = _wall()[1].crop((x, y, x+w, y+h))
    tile = Image.blend(tile, Image.new('RGB', tile.size, tint), opacity)
    light = Image.linear_gradient('L').rotate(180).resize((w, h))
    tile.paste('white', (0,0,w,h), light.point(lambda i: i*.16))
    tile.paste('white', (0,0,w,h), rim.point(lambda i: i*.46))
    ImageDraw.Draw(tile).line((r,0,w-r-1,0), fill='#EFFAFF')
    return tile, mask


def inset(x, y, w, h, tint, r, opacity):
    tile, mask = _material(x, y, w, h, r, tint, opacity)
    im = _wall()[0].crop((x,y,x+w,y+h))
    im.paste(tile, (0,0), mask)
    return im


def panel(im, x, y, w, h, tint=WHITE, r=15, opacity=.69):
    tile, mask = _material(x, y, w, h, r, tint, opacity)
    im.paste('#182859', (x,y+2,x+w,y+h+2), mask)
    im.paste(tile, (x,y), mask)


@lru_cache(5)
def symbol(i):
    # Compact outline symbols at 3x, rasterized once.
    im = Image.new('RGBA', (144,144))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0,0,143,143), 42,
                        fill=('#0968DA','#CF6018','#7841CF','#037D79','#C33878')[i])
    def line(*p):
        d.line([(x*3,y*3) for x,y in p], fill='white', width=8, joint='curve')
    def ring(x,y,r):
        d.ellipse(((x-r)*3,(y-r)*3,(x+r)*3,(y+r)*3),outline='white',width=7)
    if i == 0:
        d.rounded_rectangle((19,42,125,102),22,outline='white',width=7)
        ring(16,24,5)
        ring(32,24,5)
    elif i == 1:
        for x,y,a,b in [(10,10,1,1),(38,10,-1,1),(10,38,1,-1),(38,38,-1,-1)]:
            line((x+8*a,y),(x,y),(x,y+8*b))
        ring(24,24,7)
    elif i == 2:
        ring(25,12,4)
        line((10,16),(23,21),(38,15))
        line((23,21),(22,28),(14,39))
        line((22,28),(33,38))
    elif i == 3:
        line((24,9),(39,17),(24,25),(9,17),(24,9))
        for y in (24,31):
            line((9,y),(24,y+8),(39,y))
    else:
        ring(24,24,15)
        for x in (19,29):
            line((x,18),(x,22))
        d.arc((48,60,96,95), 20,160,fill='white',width=7)
    return im.resize((48,48), LANCZOS)


def launcher(panda, labels, text, wink=False):
    im = canvas()
    badge = panda.resize((56, 53), LANCZOS)
    if wink:
        badge = badge.rotate(-10, resample=RESAMPLE.BICUBIC)
    im.paste(badge, (13,9), badge)
    text(im,151,24,'团子相机',24,WHITE)
    panel(im,348,9,122,52,BLUE,24,.78)
    ImageDraw.Draw(im).polygon([(367,26),(367,44),(381,35)], fill=WHITE)
    text(im,420,35,'轮播',18,WHITE)
    for i,label in enumerate(labels):
        top = i < 3
        x,y,w = (11+i*156,76,146) if top else (11+(i-3)*234,195,224)
        panel(im,x,y,w,109,WHITE,22,.66)
        tile = symbol(i)
        im.paste(tile, (x+(49 if top else 18),y+(13 if top else 30)), tile)
        if top:
            text(im,x+73,y+83,label,19,INK)
        else:
            text(im,x+139,y+42,label,20,INK)
            text(im,x+139,y+72,'轮廓上色' if i==3 else '熊猫迎宾',14,'#2B496F')
    return im
