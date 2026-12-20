#!/usr/bin/python3
"""Local SC132GS colour and time-matched StereoNet depth preview."""
import collections
import signal
import time
import tkinter as tk

import cv2
import numpy as np
from PIL import Image, ImageTk
import rclpy
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Image as RosImage
from depth_filter import DepthStabilizer


# The X5 ISP delivers full-range Y. Fit it to the video range expected by
# cvtColorTwoPlane, with a mild lift below mid-grey for the small LCD.
_Y = np.linspace(0., 1., 256)
LCD_Y = np.rint(16 + 219 * (_Y + .24 * _Y * (1-_Y)**2)).astype(np.uint8)


def nv12_rgb(msg, w, h):
    """Scale Y and interleaved U/V separately, preserving chroma and row padding."""
    rows = msg.height * 3 // 2
    raw = np.frombuffer(msg.data, np.uint8, count=rows * msg.step).reshape(rows, msg.step)
    y = raw[:msg.height, :msg.width]
    uv = raw[msg.height:, :msg.width].reshape(msg.height//2, msg.width//2, 2)
    y = cv2.resize(y, (w, h), interpolation=cv2.INTER_AREA)
    uv = cv2.resize(uv, (w//2, h//2), interpolation=cv2.INTER_AREA)
    return cv2.cvtColorTwoPlane(cv2.LUT(y, LCD_Y), uv, cv2.COLOR_YUV2RGB_NV12)


# Stable pseudo-colour map on a logarithmic scale. The scale is deliberately
# qualitative until the physical baseline is independently confirmed.
def make_palette():
    indices = np.arange(65536, dtype=np.float32)
    ratio = np.log(np.clip(indices, 100, 4000)/100) / np.log(40.)
    shades = np.rint(235 - 213*ratio).astype(np.uint8)
    colors = cv2.applyColorMap(shades.reshape(256,256), cv2.COLORMAP_TURBO)
    colors = cv2.cvtColor(colors, cv2.COLOR_BGR2RGB).reshape(-1,3)
    colors[0] = colors[-1] = (8, 19, 29)
    return colors


PALETTE = make_palette()
COMPARE, DEPTH, STEREO, LEFT, RIGHT = range(5)


def depth_rgb(msg, w, h, guide, stabilizer, stamp):
    dtype = '>u2' if msg.is_bigendian else '<u2'
    z = np.ndarray((msg.height, msg.width), dtype=dtype, buffer=msg.data,
                   strides=(msg.step, 2))
    z = cv2.resize(z.astype(np.uint16, copy=False), (w,h), interpolation=cv2.INTER_NEAREST_EXACT)
    y = None
    if guide is not None:
        luma = np.ndarray((guide.height,guide.width), dtype=np.uint8,
                          buffer=guide.data, strides=(guide.step,1))
        y = cv2.resize(luma, (w,h), interpolation=cv2.INTER_AREA)
    return PALETTE[stabilizer.apply(z,y,stamp)]


class Viewer:
    def __init__(self):
        self.win = tk.Tk()
        self.win.title('RDK Stereo')
        self.win.geometry('480x320+0+0')
        self.win.overrideredirect(True)
        self.win.attributes('-topmost', True)
        self.win.configure(cursor='none', bg='#07141d')
        self.win.bind('<Escape>', lambda e: self.win.quit())
        self.win.protocol('WM_DELETE_WINDOW', self.win.quit)
        self.canvas = tk.Canvas(self.win, width=480, height=320, bg='#07141d',
                                highlightthickness=0, bd=0)
        self.canvas.pack()
        self.canvas.bind('<ButtonPress-1>', self.tap)
        self.mode = COMPARE
        self.turn = 0
        self.ask_exit = 0
        self.photo = None
        self.node = rclpy.create_node('rdk_spi_preview')
        self.queues = [collections.deque(maxlen=8) for _ in range(3)]
        self.stabilizer = DepthStabilizer()
        self.last_stamp = -1
        self.last = self.stats = time.monotonic()
        self.frames = self.seen = self.depths = 0
        self.latencies = []
        self.gap = 0
        # Build the text, gradients and buttons once. Switching to a prepared
        # scene costs a single Tk tag update, even on the small Cortex-A55.
        self.scenes = {}
        self.visible = None
        for mode in (COMPARE, DEPTH, STEREO, LEFT, RIGHT):
            self.mode = mode
            self.status = None
            old = set(self.canvas.find_all())
            self.build_scene()
            tag = f'scene{mode}'
            for item in set(self.canvas.find_all())-old:
                self.canvas.addtag_withtag(tag, item)
            self.canvas.itemconfigure(tag, state='hidden')
            self.scenes[mode] = (tag, self.view, self.notice, self.status)
        self.mode = COMPARE
        self.ui()
        qos = QoSProfile(depth=2, reliability=ReliabilityPolicy.BEST_EFFORT)
        topics = ['/image_left_raw', '/image_right_raw', '/StereoNetNode/stereonet_depth']
        for i, topic in enumerate(topics):
            self.node.create_subscription(RosImage, topic, lambda msg,i=i: self.accept(i,msg), qos)
        self.win.after(10, self.poll)

    def label(self, x, y, value, size=15, color='#e2eef4', bold=False):
        return self.canvas.create_text(x, y, text=value, fill=color,
            font=('Noto Sans CJK SC', -size, 'bold' if bold else 'normal'))

    def ui(self):
        c = self.canvas
        if self.visible is not None:
            c.itemconfigure(self.visible, state='hidden')
            c.itemconfigure(self.view, image='')
        self.visible, self.view, self.notice, self.status = self.scenes[self.mode]
        c.itemconfigure(self.visible, state='normal')
        c.itemconfigure(self.notice, text='')
        self.last_stamp = -1
        self.last = time.monotonic()
        current = self.latest()
        if current:
            self.draw(*current)
        else:
            c.itemconfigure(self.notice, text='正在同步…')

    def build_scene(self):
        c = self.canvas
        if self.mode==DEPTH:
            self.view = c.create_image(240,160,anchor='center')
            self.label(22,29,'近',17)
            for j,z in enumerate(np.geomspace(100,4000,104).astype(int)):
                color = '#%02x%02x%02x' % tuple(PALETTE[z])
                c.create_rectangle(16,56+2*j,29,58+2*j,fill=color,outline='')
            self.label(22,291,'远',17)
            self.label(458,158,'返\n回',17)
            self.notice=self.label(240,160,'深度同步中…',17)
            return
        if self.mode in (LEFT,RIGHT):
            self.view = c.create_image(240, 160, anchor='center')
            self.label(21, 26, 'L' if self.mode==LEFT else 'R', 20, '#70e5cc', True)
            self.label(21, 154, '返\n回', 17)
            self.label(459, 154, '切\n换', 17)
            self.notice = self.label(240, 160, '等待同步帧…', 17)
            return
        self.label(56, 24, ['彩色对照', '深度图', '双目彩色'][self.mode], 18, bold=True)
        self.status = self.label(172, 24, '等待相机', 14, '#70e5cc')
        if self.mode != STEREO:
            self.label(258, 24, '近', 15)
            for j,z in enumerate(np.geomspace(100,4000,60).astype(int)):
                color = '#%02x%02x%02x' % tuple(PALETTE[z])
                c.create_rectangle(276+2*j,19,278+2*j,30,fill=color,outline='')
            self.label(411, 24, '远', 15)
        else:
            self.label(329, 24, '左眼    /    右眼', 15)
        self.label(455, 22, '×', 29)
        self.view = c.create_image(240, 153, anchor='center')
        if self.mode != DEPTH:
            for x,tag in [(4,'彩色' if self.mode==COMPARE else 'L'),
                          (244,'深度' if self.mode==COMPARE else 'R')]:
                c.create_rectangle(x,56,x+44,80,fill='#091924',outline='')
                self.label(x+22,68,tag,14,'#ffffff',True)
        self.notice = self.label(240, 153, '正在同步…', 16)
        for i,title in enumerate(('对照','深度','双目','转向 90°')):
            x = 5 + i*118
            active = i == self.mode
            c.create_rectangle(x,264,x+113,314,fill='#5ce1c5' if active else '#193545',outline='')
            self.label(x+56,289,title,17,'#07242b' if active else '#e5f3f8',True)

    def tap(self, e):
        before = time.monotonic()
        if self.mode==DEPTH:
            self.mode=COMPARE
        elif self.mode in (LEFT,RIGHT):
            self.mode = (RIGHT if self.mode==LEFT else LEFT) if e.x>=435 else self.back
        elif e.y<50 and e.x>=426:
            if before < self.ask_exit:
                self.win.quit()
            else:
                self.ask_exit = before + 3
                self.canvas.itemconfigure(self.status, text='再按 × 关闭')
            return
        elif e.y>=258:
            index = min(3,max(0,(e.x-3)//118))
            if index==3:
                self.turn=(self.turn+1)%4
            else:
                self.mode=index
        elif e.y>=50:
            if self.mode==COMPARE and e.x>=240:
                self.mode=DEPTH
            else:
                self.back=self.mode
                self.mode=LEFT if e.x<240 else RIGHT
        else:
            return
        self.ask_exit=0
        self.ui()
        self.canvas.update_idletasks()
        print(f'touch mode={self.mode} rotation={self.turn*90} ui_ms={(time.monotonic()-before)*1000:.1f}',flush=True)

    def accept(self,i,msg):
        if (i==2 and msg.encoding not in ('mono16','16UC1')) or (i<2 and msg.encoding.lower()!='nv12'):
            return
        t=msg.header.stamp
        stamp=t.sec*1000000000+t.nanosec
        self.queues[i].append((stamp,msg,time.monotonic()))
        if i==0:
            self.seen+=1
        if i==2:
            self.depths+=1

    def latest(self):
        # Match the newest complete set only. Never wait on a stale image.
        sources = ((0,2),(2,),(0,1),(0,),(1,))[self.mode]
        ref=self.queues[sources[-1]]
        for stamp,msg,arrival in reversed(ref):
            if stamp<=self.last_stamp or time.monotonic()-arrival>.45:
                break
            if len(sources)==1:
                return stamp,[msg]
            other=self.queues[sources[0]]
            if not other:
                return
            ts,peer,_=min(other,key=lambda p:abs(p[0]-stamp))
            if abs(stamp-ts)<4000000:
                self.gap=abs(ts-stamp)/1e6
                return stamp,[peer,msg]

    def draw(self, stamp, messages):
        pair=len(messages)==2
        if pair:
            w,h=(238,196) if self.turn%2==0 else (208,172)
        else:
            w,h=(388,320) if self.turn%2==0 else (320,264)
        frames=[]
        for m in messages:
            if m.encoding.lower()=='nv12':
                rgb=nv12_rgb(m,w,h)
            else:
                # Depth-only view can still use the synchronized left eye
                # for motion detection, without waiting on a missing image.
                guide=next((item for ts,item,_ in reversed(self.queues[0])
                            if abs(ts-stamp)<4000000),None)
                rgb=depth_rgb(m,w,h,guide,self.stabilizer,stamp)
            if self.turn:
                rgb=cv2.rotate(rgb,(None,cv2.ROTATE_90_CLOCKWISE,cv2.ROTATE_180,
                                    cv2.ROTATE_90_COUNTERCLOCKWISE)[self.turn])
            frames.append(rgb)
        if pair:
            fw=frames[0].shape[1]
            frame=np.full((frames[0].shape[0],480,3),(7,20,29),np.uint8)
            margin=(240-fw)//2
            frame[:,margin:margin+fw]=frames[0]
            frame[:,240+margin:240+margin+fw]=frames[1]
        else:
            frame=frames[0]
        photo=ImageTk.PhotoImage(Image.fromarray(frame))
        self.canvas.itemconfigure(self.view,image=photo)
        self.photo=photo
        self.canvas.itemconfigure(self.notice,text='')
        self.last_stamp=stamp
        self.last=time.monotonic()
        self.frames+=1
        self.latencies.append((time.time_ns()-stamp)/1e6)

    def poll(self):
        if not rclpy.ok():
            self.win.quit()
            return
        for _ in range(7):
            rclpy.spin_once(self.node,timeout_sec=0)
        current=self.latest()
        if current:
            self.draw(*current)
        now=time.monotonic()
        if now-self.last>1.2 and self.canvas.itemcget(self.view,'image'):
            self.canvas.itemconfigure(self.view,image='')
        if now-self.last>1.2:
            text='深度同步中 · 可点双目' if self.mode==COMPARE else '等待图像'
            if self.canvas.itemcget(self.notice,'text')!=text:
                self.canvas.itemconfigure(self.notice,text=text)
        if now-self.stats>=5:
            dt=now-self.stats
            lag=np.median(self.latencies) if self.latencies else 0
            print(f'camera={self.seen/dt:.1f} depth={self.depths/dt:.1f} draw={self.frames/dt:.1f} '
                  f'view_ms={lag:.1f} gap_ms={self.gap:.3f} mode={self.mode}',flush=True)
            self.frames=self.seen=self.depths=0
            self.latencies.clear()
            self.stats=now
        if self.mode in (COMPARE,STEREO) and now>=self.ask_exit:
            text='●  实时' if self.last_stamp>0 and now-self.last<1.2 else '等待相机'
            if self.canvas.itemcget(self.status,'text')!=text:
                self.canvas.itemconfigure(self.status,text=text)
        self.win.after(7,self.poll)


if __name__ == '__main__':
    cv2.setNumThreads(1)
    rclpy.init()
    app = Viewer()
    signal.signal(signal.SIGTERM, lambda *_: app.win.quit())
    try:
        app.win.mainloop()
    finally:
        app.win.destroy()
        app.node.destroy_node()
        rclpy.try_shutdown()
