from pathlib import Path
from functools import lru_cache
from PIL import Image,ImageFont,ImageDraw
import cv2 as cv
import numpy as np
from stream import PALETTE,fit
import glass
from glass import ENABLED as GLASS

ASSETS=Path(__file__).resolve().parent
with Image.open(ASSETS/'icon.png') as art:
    PANDA=art.convert('RGBA').resize((76,72),getattr(Image,'Resampling',Image).LANCZOS)
INK='#553931'; PAPER='#FFF8E9'; NAVY='#182639'; MINT='#73E3CC'
CORAL='#FF886B'; YELLOW='#FFE09B'; DIM='#A7BACE'
TONES=['#D5F4FF','#FFEAB6','#E9E0FF','#D1F4E4','#DAE5FF']
NAMES=['双目深度','目标检测','人体姿态','实例分割','人脸识别']
@lru_cache(24)
def font(n):
    return ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc',n,index=2)
@lru_cache(300)
def glyph(s,n):
    f=font(n)
    a,b,u,v=f.getbbox(s)
    mask=Image.new('L',(u-a+2,v-b+2))
    ImageDraw.Draw(mask).text((1-a,1-b),s,fill=255,font=f)
    return mask
def text(im,x,y,s,n=16,color=INK,align=False,temporary=False):
    g=(glyph.__wrapped__ if temporary else glyph)(str(s),n)
    x=int(x if align else x-g.width/2);y=int(y-g.height/2)
    im.paste(color,(x,y,x+g.width,y+g.height),g)
if GLASS:
    HOME=glass.launcher(PANDA,NAMES,text)
    HOME_WINK=glass.launcher(PANDA,NAMES,text,wink=True)
else:
    HOME=Image.open(ASSETS/'home.png').convert('RGB')
    HOME_WINK=HOME.copy()
    with Image.open(ASSETS/'wink.png') as idle:
        HOME_WINK.paste(idle,(0,0))

def rect(im,x,y,w,h,col,r=12,outline=None):
    ImageDraw.Draw(im).rounded_rectangle((x,y,x+w-1,y+h-1),r,fill=col,outline=outline,width=2)
def button(im,x,y,w,h,color,label,size=16):
    if GLASS:
        selected=color==MINT
        dark=selected or color==INK
        glass.panel(im,x,y,w,h,glass.BLUE if dark else color,16,.85 if dark else .74)
        text(im,x+w/2,y+h/2,label,size,glass.WHITE if dark else glass.INK)
    else:
        rect(im,x,y,w,h,color,14)
        text(im,x+w/2,y+h/2,label,size)
def pill(im,x,y,s,bg=INK,fg=PAPER,n=14):
    mask=glyph(s,n)
    w=mask.width+15
    rect(im,x-w//2,y-12,w,25,bg,10)
    text(im,x,y,s,n,fg)
def base(m,auto=False,enrolling=False):
    im=glass.canvas() if GLASS else Image.new('RGB',(480,320),PAPER)
    if not GLASS:rect(im,0,0,480,50,TONES[m],0)
    button(im,6,4,78,42,'#FFFFFF','‹  首页',16)
    title='姿态与手势' if m==2 else NAMES[m]
    if m==4:title='新客入库' if enrolling else '熊猫迎宾'
    text(im,141,25,title,18,glass.WHITE if GLASS else INK)
    button(im,374,4,100,42,INK,'',16)
    action='双目深度' if m==4 else ('停止轮播' if auto else '下一项  ›')
    text(im,424,25,action,16,PAPER)
    return im
@lru_cache(36)
def layout(mode,view,auto):
    im=base(mode,auto)
    if mode==0:
        if view in (1,3,4):
            im.paste(NAVY,(0,0,480,320))
            if view==1:
                text(im,23,25,'近',18,PAPER)
                d=ImageDraw.Draw(im)
                for j,z in enumerate(np.geomspace(100,4000,209).astype(int)):
                    d.line((16,55+j,30,55+j),fill=tuple(PALETTE[z]))
                text(im,23,290,'远',18,PAPER)
            else:
                text(im,23,28,'L' if view==3 else 'R',20,MINT)
                text(im,456,140,'切',16,PAPER);text(im,456,163,'换',16,PAPER)
            for i,c in enumerate('返回'):text(im,456 if view==1 else 23,137+23*i,c,16,PAPER)
            return im
        im.paste(NAVY,(0,50,480,262))
        for i,s in enumerate(['对照','深度','双目','转向 90°']):
            button(im,6+i*118,266,113,49,MINT if i==view else TONES[mode],s,17)
    else:
        rect(im,5,55,320,260,NAVY,12)
        if GLASS:glass.panel(im,333,55,140,148,TONES[mode])
        elif mode==2:rect(im,333,55,140,148,TONES[mode],13)
        if mode!=2:text(im,402,85,('','发现目标','','分割目标')[mode],16)
        button(im,333,208,140,47,TONES[mode],'转向 90°',16)
        button(im,333,264,140,50,YELLOW,'放大画面',17)
    return im
def stereo(view,auto,result):
    im=layout(0,view,auto).copy()
    frames,paired=result
    for i,frame in enumerate(frames):
        h,w=frame.shape[:2]
        x,y=(120+240*i,156) if view in (0,2) else (240,160)
        im.paste(Image.fromarray(frame),(x-w//2,y-h//2))
    if view in (0,2):
        pill(im,40,75,'彩色' if view==0 else '左眼',NAVY,PAPER)
        if paired:
            if view==2:pill(im,280,75,'右眼',NAVY,PAPER)
            else:
                pill(im,369,75,'近',NAVY,PAPER,13)
                pill(im,457,75,'远',NAVY,PAPER,13)
                d=ImageDraw.Draw(im)
                for i,z in enumerate(np.geomspace(100,4000,58).astype(int)):d.line((384+i,71,384+i,80),tuple(PALETTE[z]))
        else:text(im,360,153,'深度启动中…' if not view else '等待右目…',16,PAPER)
    elif view==1 and not paired:pill(im,240,160,'深度启动中…')
    return im
def live(mode,view,auto,rgb,labels=()):
    zoom=view==8
    if zoom:
        im=Image.new('RGB',(480,320),NAVY)
        w,h=fit(rgb.shape,480,320)
        x,y=(480-w)//2,(320-h)//2
    else:
        im=layout(mode,view,auto).copy()
        w,h=fit(rgb.shape,318,258)
        x,y=165-w//2,185-h//2
    im.paste(Image.fromarray(cv.resize(rgb,(w,h),interpolation=cv.INTER_LINEAR)),(x,y))
    if mode==2:
        count,hands,gesture,detail=labels
        if zoom:
            pill(im,52,24,'‹  返回',INK,PAPER,15)
            pill(im,407,24,gesture,NAVY,MINT,16)
            return im
        text(im,403,70,f'{count} 人   ·   {hands} 手',15,NAVY)
        if detail is not None:
            im.paste(Image.fromarray(detail),(337,83))
        else:
            im.paste(PANDA,(365,87),PANDA)
            text(im,403,166,'手掌  /  点赞  /  OK',13,NAVY)
        text(im,403,190,gesture,17,NAVY)
        return im
    sx=w/rgb.shape[1];sy=h/rgb.shape[0]
    used=[]
    for a,b,s,color in labels[:6]:
        # Keep labels inside the displayed frame and avoid overlapping rows.
        tw=glyph(s,13).width+14
        cx=int(np.clip(a*sx+x+tw//2,x+tw//2,x+w-tw//2))
        cy=int(np.clip(b*sy+y-10,y+12,y+h-14))
        while any(abs(cx-u)<76 and abs(cy-v)<23 for u,v in used):cy+=24
        if cy>y+h-13:continue
        pill(im,cx,cy,s,color,NAVY,13)
        used.append((cx,cy))
    if zoom:
        pill(im,52,24,'‹  返回',INK,PAPER,15)
        return im
    text(im,402,130,str(len(labels)) if len(labels)<10 else '10+',42)
    if labels:
        label=labels[0][2]
        pill(im,402,175,label,INK,PAPER,14)
    else:text(im,402,175,'试试杯子',14)
    return im

def keyboard(editor):
    im=glass.canvas() if GLASS else Image.new('RGB',(480,320),'#E7ECFA')
    if GLASS:glass.panel(im,2,1,476,316,'#E8F2FF',18,.63)
    rect(im,82,4,171,45,'#FFFFFF')
    if editor.notice:
        text(im,167,26,editor.notice,15,'#B33156',temporary=True)
    else:
        value=(editor.name+'  '+editor.code).strip() or '默认 '+editor.default
        text(im,167,19,value,15 if len(value)>7 else 17,NAVY,temporary=True)
        text(im,167,38,'本机保存至删除' if editor.save else '临时  ·  10 分钟',11,'#575076')
    if editor.code and not editor.choices():
        text(im,240,77,'输入一个完整拼音，再点选汉字',15,NAVY)
    for x,y,w,h,label,key in editor.keys():
        if key=='persist':
            rect(im,x,y,w,h,YELLOW if editor.save else '#F9FAFF',11,'#D29032' if editor.save else '#A1AED3')
            rect(im,x+9,y+14,18,18,NAVY if editor.save else '#FFFFFF',5,NAVY)
            if editor.save:
                ImageDraw.Draw(im).line([(x+12,y+23),(x+17,y+27),(x+23,y+19)],fill=MINT,width=3)
            text(im,x+67,y+23,label,16,NAVY)
            continue
        color=('#31C8A6' if key=='save' else '#FFDFE9' if key in ('退格','清空')
               else '#A2EEDB' if key==editor.mode else '#FFE3A1' if key.startswith('pick:')
               else '#C9D7FB' if y>=262 or key=='back' else '#FFFFFF')
        if GLASS:glass.panel(im,x,y,w,h,color,11,.86)
        else:rect(im,x,y,w,h,color,11)
        text(im,x+w//2,y+h//2,label,16 if len(label)>2 else 19,NAVY)
    return im

def roster(ed,db):
    im=glass.canvas() if GLASS else Image.new('RGB',(480,320),'#E7ECFA')
    if GLASS:glass.panel(im,2,1,476,316,'#E8F2FF',18,.63)
    button(im,6,5,91,44,'#FFFFFF','‹  返回',17)
    text(im,187,27,'访客库   '+str(len(ed.ids))+' / 12',18,NAVY)
    text(im,371,27,ed.notice or ('长期库不可用' if db.unavailable else '仅此设备 · 无照片'),14,'#584875')
    for i,k in enumerate(ed.visible):
        r=db.entries[k]
        y=55+i*51
        if GLASS:glass.panel(im,7,y,466,47)
        else:rect(im,7,y,466,47,'white',13)
        text(im,95,y+23,r.name,19,NAVY,temporary=True)
        rect(im,195,y+7,112,33,YELLOW if r.saved else '#C8F8EA',11)
        text(im,251,y+23,'长期保存' if r.saved else '临时访客',15,NAVY)
        button(im,347,y+3,122,41,'#FF9AAE' if ed.confirm==k else '#FFE1EA',
               '确认删除' if ed.confirm==k else '删除',16)
    if not ed.ids:
        im.paste(PANDA,(202,83),PANDA)
        text(im,240,184,'还没有访客',20,NAVY)
        text(im,240,218,'返回后点「姓名入库」添加',15,NAVY)
    for x,label in [(6,'上一页'),(108,'下一页')]:
        button(im,x,263,96,51,'white',label,16)
    text(im,235,288,f'{ed.page+1}/{max(1,(len(ed.ids)+3)//4)}',15,NAVY)
    button(im,266,263,207,51,'#FFC6D3' if ed.confirm=='temp' else '#FFDDE6',
           '确认清空临时访客' if ed.confirm=='temp' else '清空临时访客',16)
    return im

@lru_cache(4)
def face_base(mode,enrolling):
    im=base(mode,enrolling=enrolling)
    rect(im,6,55,244,198,NAVY,12)
    if GLASS:glass.panel(im,256,55,218,198,TONES[mode],16,.86)
    else:rect(im,256,55,218,198,TONES[mode],16)
    im.paste(PANDA,(327,61),PANDA)
    button(im,6,261,125,53,TONES[mode],'转向 90°',17)
    button(im,137,261,176,53,MINT,'取消入库' if enrolling else '姓名入库  +',18)
    if not enrolling:button(im,319,261,155,53,YELLOW,'访客库  ›',17)
    elif GLASS:glass.panel(im,319,261,155,53,NAVY,16,.88)
    return im

def face_view(mode,rgb,box,status,headline,detail,count,enrolling=False,saving=False,unavailable=False):
    im=face_base(mode,enrolling).copy()
    if rgb is not None:
        w,h=fit(rgb.shape,240,194)
        x,y=128-w//2,154-h//2
        im.paste(Image.fromarray(cv.resize(rgb,(w,h),interpolation=cv.INTER_LINEAR)),(x,y))
        if box:
            a,b,d,e=box
            sx=w/rgb.shape[1];sy=h/rgb.shape[0]
            ImageDraw.Draw(im).rounded_rectangle((x+a*sx,y+b*sy,x+(a+d)*sx,y+(b+e)*sy),
                                                 10,outline=MINT,width=3)
    pill(im,64,77,f'访客  {count} / 12',NAVY,PAPER,13)
    text(im,365,147,status,16,'#59466F',temporary=True)
    text(im,365,181,headline,25 if len(headline)<=7 else 19,NAVY,temporary=True)
    text(im,365,213,detail,14,NAVY,temporary=True)
    text(im,365,237,'长期库不可用' if unavailable else '本机比对  ·  不存照片',13,'#624969')
    if enrolling:text(im,397,287,'本机长期保存' if saving else '临时 10 分钟',16,glass.WHITE if GLASS else NAVY)
    return im

def waiting(mode,error=False,auto=False):
    im=base(mode,auto)
    if GLASS:glass.panel(im,12,66,456,237,TONES[mode],22)
    else:rect(im,12,66,456,237,TONES[mode],22)
    im.paste(PANDA,(202,98),PANDA)
    text(im,240,202,'加载异常，请点首页重试' if error else '团子正在准备画面…',19)
    text(im,240,252,'相机暂时没有可用图像' if error else 'RDK  X5',14)
    return im
def leave():
    im=glass.canvas() if GLASS else Image.new('RGB',(480,320),PAPER)
    if GLASS:glass.panel(im,10,12,460,209,glass.WHITE,24)
    im.paste(PANDA,(202,34),PANDA)
    text(im,240,140,'退出团子相机？',25)
    text(im,240,185,'清空临时访客，长期记录保留',16)
    button(im,15,237,217,62,MINT,'继续展示',18)
    button(im,247,237,218,62,'#FFB498','退出到桌面',18)
    return im

def number(value,unit='',precision=0):
    return '—' if value is None else f'{value:.{precision}f}'+unit

@lru_cache(30)
def meter_strip(bpu,cpu,temp,ddr,enabled):
    im=glass.inset(197,3,172,44,NAVY,13,.91) if GLASS else Image.new('RGB',(172,44),NAVY)
    for x,title,val,color in [(22,'BPU',bpu,MINT),(65,'CPU',cpu,YELLOW),
                              (108,'CPU温',temp,'#FFBAA8'),(151,'DDR',ddr,'#CDBBFF')]:
        text(im,x,11,title,11,color)
        text(im,x,31,val,14,'#FFFFFF')
    for x in (43,86,129):rect(im,x,9,1,26,'#40526C',0)
    if enabled:rect(im,6,5,4,4,MINT,2)
    return im

def focus_card(im,selected,feedback):
    x,y,w=(11+selected*156,76,146) if selected<3 else (11+(selected-3)*234,195,224)
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((x-5,y-4,x+w+4,y+113),27,outline='#62EFFF' if GLASS else '#FFCA38',width=4)
    d.rounded_rectangle((x-1,y,x+w,y+108),23,outline='white' if GLASS else '#FFF7AF',width=2)
    x+=w-146
    d.ellipse((x+112,y+4,x+140,y+32),fill=glass.BLUE if GLASS else '#EB356F',outline='white',width=2)
    d.line([(x+119,y+18),(x+124,y+23),(x+133,y+13)],fill='white',width=3,joint='curve')
    if GLASS:glass.panel(im,78,42,166,26,NAVY,12,.75)
    else:rect(im,89,43,155,26,'#3B3B50',12)
    if feedback:
        label,ratio=feedback
        if label=='进入应用':label='进入 '+NAMES[selected]
        if label=='请放下手再操作':label='放下手，再比 V'
        text(im,166,53,label,14,'#FFF4BA')
        rect(im,101,63,131,4,'#59627B',2)
        if ratio>0:rect(im,101,63,max(3,int(131*ratio)),4,MINT,2)
    else:
        text(im,161 if GLASS else 166,56,'拇指选  ·  单手 V 进入',14,'white' if GLASS else '#FFEB9E')

def overlay(im,m,full,stats,enabled,feedback,selected=0):
    if m==-1:
        if enabled:focus_card(im,selected,feedback)
        if GLASS:glass.panel(im,249,4,92,64,'#0B1D44',16,.8)
        else:rect(im,249,4,92,64,'#35384E',16,'#555F7A')
        rect(im,259,12,8,8,MINT if enabled else DIM,4)
        text(im,300,16,'状态  ›',14,'white')
        text(im,295,35,'BPU '+number(stats.bpu.load,'%'),13,MINT)
        text(im,295,53,'CPU '+number(stats.cpu_info.load,'%'),13,YELLOW)
    elif not full:
        tile=meter_strip(number(stats.bpu.load,'%'),number(stats.cpu_info.load,'%'),number(stats.cpu_info.temp,'°'),
                         number(stats.ddr.load,'%'),enabled)
        im.paste(tile,(197,3))
    if feedback and m!=-1:
        label,ratio=feedback
        y=209
        if GLASS:glass.panel(im,102,y,254,44,NAVY,14,.90)
        else:rect(im,102,y,254,44,NAVY,14,MINT)
        text(im,229,y+17,label,17,'white')
        rect(im,119,y+31,220,5,'#506480',2)
        if ratio>0:rect(im,119,y+31,max(3,int(220*ratio)),5,MINT,2)
    return im

def dashboard(stats,enabled):
    im=glass.canvas() if GLASS else Image.new('RGB',(480,320),'#192238')
    if GLASS:glass.panel(im,3,53,474,264,'#0B173D',19,.78)
    button(im,7,6,83,42,'#FFFFFF','‹  返回',16)
    text(im,202,27,'X5  运行状态',20,'#FFFFFF')
    button(im,320,6,153,42,MINT if enabled else DIM,
           '手势切页  ·  '+('开' if enabled else '关'),16)
    for x,label in [(49,'资源'),(167,'占用'),(298,'温度'),(410,'频率')]:
        text(im,x,67,label,14,DIM)
    for i,(key,v,color) in enumerate([('BPU',stats.bpu,MINT),('CPU',stats.cpu_info,YELLOW),
                                      ('DDR',stats.ddr,'#C6B8FF')]):
        y=82+i*51
        if GLASS:glass.panel(im,8,y,464,46,'#142750',12,.87)
        else:rect(im,8,y,464,46,'#283650',12)
        text(im,48,y+23,key,19,color)
        rect(im,93,y+20,83,7,'#45546E',3)
        if v.load and v.load>0:
            rect(im,93,y+20,max(3,round(.83*min(v.load,100))),7,color,3)
        text(im,209,y+23,number(v.load,'%'),17,'white')
        text(im,298,y+23,number(v.temp,' °C',1),17,'white')
        text(im,410,y+23,number(v.freq,' MHz'),16,'white')
    ram='DDR 已用 '+number(stats.used,'',2)+' / '+number(stats.total,' GiB',2)
    text(im,143,254,ram,16,'#FFFFFF')
    text(im,380,254,'输出  '+number(stats.fps,' fps',1),16,MINT)
    if GLASS:glass.panel(im,9,274,462,38,'#172146',12,.88)
    else:rect(im,9,274,462,38,'#34435F',12)
    text(im,240,293,'拇指左右选或切换   ·   主页比 V 进入   ·   张掌返回' if enabled
         else '手势切页已关闭  ·  仍可触屏操作',15,'#E2EAFF')
    return im
