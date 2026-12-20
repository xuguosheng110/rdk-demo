"""Build the 480x320 exhibition UI at high resolution, including a tiny idle animation."""
from functools import lru_cache
from pathlib import Path
from math import pi, cos, sin
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps

OUT = Path(__file__).resolve().parent
S = 5
W, H = 480, 320
MILK = '#FFFDFA'
INK = '#232333'
BLUSH = '#FF5688'
SUN = '#FFC955'
WHITE = '#FFFFFF'
BLACK = '#191C29'
AQUA = '#66DAC9'


def p(*args):
    return tuple(round(a*S) for a in args)


def mix(a,b,q):
    return '#' + ''.join(f'{round((1-q)*int(a[i:i+2],16)+q*int(b[i:i+2],16)):02x}'
                        for i in (1,3,5))


class Paint:
    def __init__(self, w=480, h=320, background=None, scale=1, x=0, y=0, target=None):
        self.im = Image.new('RGBA', p(w,h), background) if target is None else target
        self.d = ImageDraw.Draw(self.im)
        self.s, self.x, self.y = scale, x, y

    def at(self,x,y,scale=1):
        return Paint(target=self.im,scale=self.s*scale,x=self.x+x*self.s,y=self.y+y*self.s)

    def xy(self,x,y):
        return p(self.x+x*self.s,self.y+y*self.s)

    def rect(self,x,y,w,h,r,c,k=None,t=2):
        self.d.rounded_rectangle(self.xy(x,y)+self.xy(x+w,y+h),round(S*r*self.s),
                                 fill=c,outline=k,width=max(1,round(S*t*self.s)))

    def oval(self,x,y,w,h,c,k=None,t=2):
        self.d.ellipse(self.xy(x-w,y-h)+self.xy(x+w,y+h),fill=c,outline=k,
                       width=max(1,round(S*t*self.s)))

    def line(self,path,c=INK,t=2):
        self.d.line([self.xy(*v) for v in path],fill=c,width=max(1,round(S*t*self.s)),joint='curve')
        for x,y in (path[0],path[-1]):
            self.oval(x,y,t/2,t/2,c)

    def poly(self,path,c,k=None,t=2):
        self.d.polygon([self.xy(*v) for v in path],fill=c)
        if k:self.line(path+path[:1],k,t)

    def arc(self,x,y,w,h,a,b,k=INK,t=2):
        pts=[(x+w*cos(v*pi/180),y+h*sin(v*pi/180)) for v in
             (a+(b-a)*i/24 for i in range(25))]
        self.line(pts,k,t)

    def spark(self,x,y,r,c=SUN,k=None):
        self.poly([(x+sin(q*pi/4)*r*(.32 if q%2 else .92),
                    y+cos(q*pi/4)*r*(.32 if q%2 else 1)) for q in range(8)],c,k,1)

    def heart(self,x,y,r,c):
        self.oval(x-.41*r,y-.25*r,.54*r,.56*r,c)
        self.oval(x+.41*r,y-.25*r,.54*r,.56*r,c)
        self.poly([(x-.91*r,y),(x+.91*r,y),(x,y+.94*r)],c)

    def label(self,x,y,s,n,c=INK,bold=.05,outline=0,edge=WHITE):
        f=font(n)
        a,b,u,v=self.d.textbbox((0,0),s,font=f)
        X,Y=self.xy(x,y)
        pos=(round(X-(a+u)*.5),round(Y-(b+v)*.5))
        for col,size in ([(edge,outline)] if outline else [])+[(c,bold)]:
            self.d.text(pos,s,font=f,fill=col,stroke_width=round(S*size),stroke_fill=col)

    def sticker(self,art,x,y,w=2.6,shadow='#D9B69F'):
        a=art.im.getchannel('A')
        mask=a.filter(ImageFilter.MaxFilter(2*round(S*w)+1))
        X,Y=self.xy(x,y)
        sx,sy=round(X-art.im.width/2),round(Y-art.im.height/2)
        if shadow:self.im.paste(shadow,(sx,sy+round(S*1.55)),mask)
        self.im.paste(WHITE,(sx,sy),mask)
        self.im.alpha_composite(art.im,(sx,sy))

    def gradient(self,x,y,w,h,r,top,bottom):
        G=ImageOps.colorize(Image.linear_gradient('L'),top,bottom).resize(p(w,h))
        mask=Image.new('L',G.size)
        ImageDraw.Draw(mask).rounded_rectangle((0,0,G.width-1,G.height-1),round(r*S),255)
        self.im.paste(G,self.xy(x,y),mask)

    def export(self,size):
        return self.im.resize(size,getattr(Image,'Resampling',Image).LANCZOS)


@lru_cache(24)
def font(n):
    if os.name=='nt':return ImageFont.truetype('C:/Windows/Fonts/msyhbd.ttc',round(n*S))
    return ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',round(n*S),index=2)



def patch(b,x,y,w,h,tilt,color=BLACK):
    """Rotated ellipse. The panda's eye patches slope toward its pink cheeks."""
    a=tilt*pi/180
    pts=[]
    for j in range(60):
        v=2*pi*j/60
        X=w*cos(v)
        Y=h*sin(v)
        pts.append((x+cos(a)*X-sin(a)*Y,y+sin(a)*X+cos(a)*Y))
    b.poly(pts,color)


def lens(b,x,y,r,blink=False,tint='#7CC6EB'):
    if blink:
        b.arc(x,y+r*.43,r*.7,r*.66,201,339,WHITE,r*.3)
        return
    b.oval(x,y,r,r,BLACK,INK,.8)
    b.arc(x,y,r*.8,r*.8,36,133,tint,r*.16)
    b.oval(x-r*.27,y-r*.28,r*.31,r*.31,WHITE)
    b.oval(x+r*.33,y+r*.15,r*.145,r*.145,WHITE)


def head(b,wink=0,happy=False):
    for k in (-1,1):
        b.oval(17*k,-11,6.9,6.7,BLACK)
        b.arc(17*k,-11,4.7,4.4,211,300,'#525060',1.45)
    b.oval(0,1,23.3,17.6,INK)
    b.oval(0,1.1,21.3,15.65,'#EDE8EB')
    b.oval(0,.15,21.1,14.2,MILK)
    for k in (-1,1):
        patch(b,8.5*k,.4,8,6.6,k*35)
        lens(b,7.65*k,-.25,4.65,(k==1 and wink) or wink==2,'#A4C1E8')
        b.oval(15.3*k,6.3,3.85,1.98,BLUSH)
        b.line([(k*15,5.8),(k*16,5.8)],'#FFB3CC',.76)
    b.oval(0,4,2.3,1.45,BLACK)
    b.line([(0,4),(0,6.2)],BLACK,1.42)
    if happy:b.oval(0,7.7,2.65,2.54,'#FF7D94',BLACK,1.3)
    for k in (-1,1):b.arc(1.8*k,5.6,1.95,1.65,11,169,BLACK,1.36)


def paw(b,x,y,r=1,tilt=0):
    a=b.at(x,y,r)
    patch(a,0,0,7.4,6.65,tilt)
    a.oval(0,1.55,3,2.22,BLUSH)
    for dx in (-3.2,0,3.2):
        a.oval(dx,-2.1-(dx==0),1.17,1.4,BLUSH)


def mascot(b,wink=False):
    # Twin lens eyes and the dark paws gripping a screen mirror the physical case.
    for k in (-1,1):b.oval(18*k,-21,7.9,7.9,BLACK)
    b.rect(-26,-28,52,54,24,MILK,INK,1.7)
    b.rect(-26,0,52,26,11,'#E0DFEC',INK,1.7)
    b.rect(-24.3,-4,48.6,26,11,MILK)
    b.rect(-23.6,-6,47.2,17,8,MILK)
    for k in (-1,1):
        patch(b,8.7*k,-14,7.95,6.45,k*37)
        lens(b,7.85*k,-14.6,5.65,wink and k==1)
        b.oval(k*17,-8.8,3,1.6,BLUSH)
    b.oval(0,-10.2,1.85,1.23,INK)
    b.line([(0,-9.8),(0,-8.7)],INK,1.16)
    for k in (-1,1):
        b.arc(k*1.6,-8.7,1.64,1.5,5,175,INK,1.3)
    b.rect(-17.7,-4,35.4,24.5,4,BLACK)
    b.rect(-15.1,-1.5,30.2,19.3,2.4,'#F9C9DB')
    b.heart(0,7.5,6.2 if wink else 5.2,'#F33C79')
    b.oval(-2,5.5,1.15,.7,'#FFD4E2')
    for k in (-1,1):
        patch(b,21.8*k,5.9,6.5,10.1,-k*15)
        paw(b,k*13,23.4,.98,-12*k)


def depth(b):
    # Panda behind a stereo camera.
    head(b.at(0,-10,.91))
    b.rect(-14,1,15,8,2,'#84C8FB',INK,2)
    b.rect(-26,4,52,22,6,'#56B9F4',INK,2.2)
    b.rect(-23.5,6.5,47,6.5,2.5,'#B6ECFF')
    for k in (-1,1):
        patch(b,23.8*k,15.4,5.8,7.4,-k*24)
        b.oval(10*k,15,9.7,9.5,INK)
        b.oval(10*k,15,7.8,7.8,'#4994C8')
        lens(b,10*k,15,6.55,False,'#74F9F2')
    b.oval(0,9.5,1.4,1.4,'#EC4853')


def detection(b):
    for k in (-1,1):
        for j in (-1,1):
            if k==1 and j==1:continue
            b.line([(k*29,j*11),(k*29,j*21),(k*20,j*21)],'#9E5F22',3.5)
    head(b.at(-3,.5,.93))
    b.line([(17,10),(28,22)],INK,9.1)
    b.line([(17,10),(28,22)],'#FF8B56',4.65)
    b.oval(10.4,3.3,13.3,13.3,INK)
    b.oval(10.4,3.3,10.6,10.6,'#9EE5FF')
    b.oval(10,3.1,7.75,7.8,'#387D93')
    lens(b,10,3.1,6.9,False,'#73E4EE')
    b.arc(10.4,3.3,9.2,9.2,210,266,WHITE,1.5)
    patch(b,20.8,17.5,4.9,5.45,20)


def pose(b):
    for k in (-1,1):
        b.line([(k*8,6),(k*19,5),(k*28,-6 if k==1 else -2)],INK,8.7)
        b.line([(k*4,15),(k*11,21),(k*19,20 if k==1 else 15)],INK,9.6)
    b.oval(0,9,12.9,12.9,WHITE,INK,2.2)
    head(b.at(0,-12,.80),1,True)
    for k in (-1,1):
        x,y=k*28,-6 if k==1 else -2
        paw(b,x,y,.79,k*20)
        foot=k*19,20 if k==1 else 15
        b.line([(k*7,5),(k*19,5),(x,y+2)],'#85F0DC',1.7)
        b.line([(k*4,15),(k*11,21),foot],'#FFC352',1.7)
        b.oval(k*19,5,2.3,2.3,WHITE)
        b.oval(k*11,21,2.4,2.4,WHITE)
    b.heart(0,11.6,3.9,'#F76696')


def segment(b):
    # Three matching contours in different fills, like stacked silhouette masks.
    for dx,dy,c in [(10,-7,'#FF7898'),(1,0,'#FFD560'),(-8,7,'#52D2B9')]:
        for k in (-1,1):
            b.oval(dx+k*16,dy-10,6.2,6.2,c,INK,2)
        b.oval(dx,dy+1,22,16.2,c,INK,2)
    head(b.at(-8,7,.86),2,True)
    b.spark(23,14,6.5,SUN,INK)
    b.spark(31,6,3.8,'#FF7F89')


def badge(b):
    b.rect(-27,-17,54,38,7,'#899FED',INK,2.2)
    b.rect(-24.5,-6,49,24.4,4.2,WHITE)
    b.rect(-7.5,-24.5,15,13,4,'#FFC658',INK,2.15)
    b.line([(-3,-18.3),(3,-18.3)],INK,2)
    head(b.at(-10,6,.54))
    for y in (-.5,5.6):b.line([(6,y),(17,y)],'#839CED',2.8)
    b.oval(21,14,11.8,11.8,'#40C699',INK,2.1)
    b.line([(16,14),(20,18),(26,10)],WHITE,3)

# UI bounds mirror the tap regions in app.py.
TILES=[
    ('双目深度',depth,     '#CEF3FF','#92D7FA','#368BC5'),
    ('目标检测',detection, '#FFE8AA','#FFCD74','#D58B34'),
    ('人体姿态',pose,      '#E6D9FF','#C6B4F8','#9172D3'),
    ('实例分割',segment,   '#C8F8DE','#88E5C6','#46AF9A'),
    ('人脸识别',badge,     '#DFE7FF','#A8C7FF','#668ED8')]


def card(b,x,y,label,draw,top,bottom,rim):
    if y==195:
        b.rect(x,y+4,224,106,23,rim)
        b.gradient(x,y,224,106,23,top,bottom)
        b.rect(x+1.2,y+1.2,221.6,102.5,22,None,mix(top,WHITE,.58),1.75)
        b.arc(x+20,y+20,13.8,13.8,194,250,WHITE,2.9)
        b.oval(x+24,y+6.6,2.25,1.55,WHITE)
        b.spark(x+88,y+22,5.5,WHITE)
        b.spark(x+20,y+74,4,WHITE)
        b.oval(x+54,y+86,31,3.5,mix(bottom,rim,.29))
        art=Paint(95,80)
        draw(art.at(47,40,1.18))
        b.sticker(art,x+54,y+52,2.2,mix(rim,bottom,.43))
        b.label(x+153,y+43,label,21,INK,.20)
        b.rect(x+111,y+61,84,24,12,mix(top,WHITE,.60))
        b.label(x+153,y+73,'轮廓上色' if draw==segment else '昵称迎宾',13,INK,.12)
        return
    b.rect(x,y+4,146,106,23,rim)
    b.gradient(x,y,146,106,23,top,bottom)
    b.rect(x+1.2,y+1.2,143.6,102.5,22,None,mix(top,WHITE,.58),1.75)
    b.arc(x+20,y+20,13.8,13.8,194,250,WHITE,2.9)
    b.oval(x+24,y+6.6,2.25,1.55,WHITE)
    b.spark(x+114,y+22,6.8,WHITE)
    b.spark(x+124,y+31,3.4,WHITE)
    b.oval(x+27,y+44,2,2,WHITE)
    b.spark(x+31,y+51,4.35,mix(WHITE,top,.16))
    b.oval(x+73,y+64,27,3,mix(bottom,rim,.29))
    art=Paint(90,74)
    draw(art.at(45,37,1.01))
    b.sticker(art,x+73,y+35.6,2.15,mix(rim,bottom,.43))
    b.label(x+73,y+84.7,label,20,INK,.17)


def build():
    b=Paint(background='#24242F')
    b.gradient(0,0,W,H,0,'#30303E','#1E1D2A')
    for i in range(0,W,13):
        for j in range(0,H,13):
            b.oval(i,j,.62,.62,'#443D4C')
    for idx,entry in enumerate(TILES):
        card(b,11+(idx%3)*(156 if idx<3 else 234),76+(idx//3)*119,*entry)
    # Large character logo, pink paw print and playback switch.
    b.label(164,27,'团子相机',30,WHITE,.64)
    b.label(163,56,'R D K   X 5   ·   熊 猫 乐 园',11.5,'#FFC0D5',.18)
    paw(b,250,27,1.36)
    b.spark(267,14,4.5,SUN)
    b.spark(285,44,5.7,'#9CEAD0')
    b.spark(327,27,4.8,'#FFDDF2')
    b.heart(303,19,3.8,'#FB739F')
    b.rect(349,18,120,45,23,'#C34070')
    b.gradient(349,14,120,45,23,'#FFA9C6','#FF6497')
    b.rect(350,15,118,43,22,None,'#FFDBE5',1.4)
    b.arc(371,36,17,17,204,263,WHITE,2.4)
    b.oval(375,36.5,12.6,12.6,WHITE)
    b.poly([(372,30.5),(372,42.5),(381.5,36.5)],'#F74E87','#F74E87',.85)
    b.label(424.7,36.5,'轮播',20,INK,.28)
    for wink in (False,True):
        title=Paint(target=b.im.copy())
        panda=Paint(76,72)
        mascot(panda.at(38,35),wink)
        title.sticker(panda,47,35.5,1.7,'#171723')
        title.spark(12,21,4.9,'#FFDD77')
        title.heart(79 if not wink else 80,16 if not wink else 10,4 if not wink else 6,BLUSH)
        sheet=title.export((W,H)).convert('RGB')
        if not wink:
            sheet.save(OUT/'home.png')
            panda.export((152,144)).save(OUT/'icon.png')
        else:
            sheet.crop((0,0,90,73)).save(OUT/'wink.png')


if __name__=='__main__':
    build()
