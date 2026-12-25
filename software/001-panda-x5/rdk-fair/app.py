#!/usr/bin/python3
"""Touchscreen exhibition launcher for the X5. No camera content is written to disk."""
from collections import deque
from types import SimpleNamespace as NS
import threading
from pathlib import Path
import names
from controls import GestureGate,destination,PAGES
from metrics import Monitor
import signal
import subprocess
import time
import tkinter as tk
import traceback
import numpy as np
import cv2 as cv
from PIL import ImageTk
import rclpy
from stream import Camera
from engines import Guests
import ui

DEPTH='rdk-stereo-depth.service'
AUTO=(0,1,2,3)
INTERVAL=15
now=time.monotonic

class App:
    def __init__(self,w):
        self.w=w
        w.title('RDK Stereo') # The GT911 driver recognises this X11 window.
        w.geometry('480x320+0+0')
        w.overrideredirect(True)
        w.attributes('-topmost',True)
        w.configure(cursor='none',bg=ui.PAPER)
        self.pad=tk.Label(w,bd=0,highlightthickness=0,bg=ui.PAPER)
        self.pad.pack(fill='both',expand=True)
        self.pic=None
        self.mode=-1
        self.selected=0
        self.view=self.turn=0
        self.auto=False
        self.lasttap=0
        self.press=None
        self.title_taps=deque(maxlen=3)
        self.db=Guests(Path.home())
        threading.Thread(target=names.build_index,daemon=True).start()
        self.job=None
        self.editor=self.recent=self.receipt=None
        self.depth_proc=None
        self.depth_target=False
        self.depth_sent=None
        self.gate=GestureGate()
        self.gestures=True
        self.dashboard=False
        self.feedback=None
        self.measured=None
        self.stats=Monitor()
        self.home()
        self.w.update_idletasks()
        self.cam=Camera()
        self.pad.bind('<ButtonPress-1>',self.tap)
        self.pad.bind('<ButtonRelease-1>',self.release)
        w.bind('<Escape>',lambda event:self.goto(-2 if self.mode==-1 else -1))
        w.protocol('WM_DELETE_WINDOW',w.quit)
        self.w.after(12,self.tick)
        self.started=self.changed=self.stat=now()
        self.count=0

    def show(self,image):
        if self.mode>=-1 and not self.editor:
            full=self.view==8 or (self.mode==0 and self.view in (1,3,4))
            ui.overlay(image,self.mode,full,self.stats,self.gestures,self.feedback,self.selected)
        self.present(image)

    def present(self,image):
        # All views share one 480x320 RGB surface. Replacing it every frame
        # makes Xorg spend progressively longer in FreeColors on the X5.
        if self.pic is None:
            self.pic=ImageTk.PhotoImage(image)
            self.pad.configure(image=self.pic)
        else:
            self.pic.paste(image)

    def home(self,winking=False):
        self.winking=winking
        self.next_wink=now()+(.25 if winking else 5.3)
        self.draw_home()

    def draw_home(self):
        self.show((ui.HOME_WINK if self.winking else ui.HOME).copy())

    def panel(self,opened):
        self.dashboard=opened
        self.gate.cancel(now())
        self.feedback=None
        if opened:
            self.present(ui.dashboard(self.stats,self.gestures))
        elif self.mode==-1:self.draw_home()
        else:
            self.next_page=now()+INTERVAL
            self.laststamp=-1
            self.show(ui.waiting(self.mode,False,self.auto))

    def controls(self,t):
        j=self.job
        if j and self.cam.result:
            stamp,data,_=self.cam.result
            if data is not None and stamp!=self.measured:
                self.measured=stamp
                self.stats.frames+=1
        changed=self.stats.sample(t)
        eligible=self.mode>=-1 and not self.editor and not (j and j.action=='enroll')
        self.cam.navigation(self.gestures and eligible,self.turn)
        if self.dashboard:
            if changed:self.present(ui.dashboard(self.stats,self.gestures))
            return True
        old=self.feedback
        if self.gestures and eligible and self.press is None:
            code=self.gate.feed(self.cam.hand_event,t,home=self.mode==-1)
            self.feedback=self.gate.feedback(t)
            if code:
                dest,self.selected=destination(self.mode,self.selected,code)
                if self.mode==-1 and dest==-1:
                    print('menu selection',self.selected,flush=True)
                    self.draw_home()
                    return True
                if dest!=self.mode:
                    print('gesture navigation',self.mode,'->',dest,flush=True)
                    self.goto(dest)
                    return True
        else:
            self.gate.cancel(t)
            self.feedback=None
        if self.mode==-1 and (old!=self.feedback or changed):self.draw_home()
        return False

    def switch_depth(self):
        if self.depth_proc:
            if self.depth_proc.poll() is None:return
            if self.depth_proc.returncode:print('depth unit command failed',flush=True)
            self.depth_proc=None
        if self.depth_target!=self.depth_sent:
            self.depth_sent=self.depth_target
            self.depth_proc=subprocess.Popen(['systemctl','--user','--no-block',
                                'start' if self.depth_target else 'stop',DEPTH])

    def goto(self,m,auto=False):
        self.cam.select(None)
        self.job=None
        self.dashboard=False
        self.gate.cancel(now())
        self.mode=m
        if m>=0:self.selected=m
        self.view=0
        self.auto=auto
        self.editor=self.recent=self.receipt=None
        self.changed=now()
        self.next_page=now()+INTERVAL
        self.depth_target=m==0
        self.switch_depth()
        print('page',m,'auto',int(auto),flush=True)
        if m==-1:self.home()
        elif m==-2:self.show(ui.leave())
        elif m>=4:self.start_face()
        else:self.begin()

    def start_face(self,name=None,notice='',save=False):
        self.editor=None
        self.receipt=None
        self.recent=None
        self.db.purge()
        action=('enroll' if name is not None
                else 'match' if self.db.entries else 'preview')
        self.begin(action,name,save)
        self.notice=(notice,now()+3)

    def begin(self,action='',name=None,save=False):
        self.changed=self.started=self.stat=now()
        self.paired=self.count=0
        self.laststamp=-1
        self.lastimage=now()
        self.stalled=False
        self.job=NS(mode=self.mode,turn=self.turn,view=self.view,action=action,name=name,save=save,
                    until=now()+(12 if action=='enroll' else 60),samples=deque(maxlen=3))
        self.cam.select(self.job)
        if self.mode>=4:
            self.show(ui.face_view(self.mode,None,None,'请正对镜头','准备中…',
                                   '请单人体验',len(self.db.entries),action=='enroll',save,self.db.unavailable))
        else:self.show(ui.waiting(self.mode,False,self.auto))

    def open_roster(self):
        self.cam.select(None)
        self.job=self.recent=None
        self.editor=names.Roster()
        self.changed=now()
        self.draw_roster()

    def draw_roster(self):
        self.editor.refresh(self.db)
        self.show(ui.roster(self.editor,self.db))

    def roster_tap(self,x,y):
        ed=self.editor
        self.changed=now()
        ed.notice=''
        if y<55 and x<100:return self.start_face()
        if y>=260 and x<210:
            ed.page=max(0,ed.page+(-1 if x<105 else 1))
            ed.confirm=None
        elif y>=260 and x>=265:
            if ed.confirm=='temp':
                self.db.purge(temporary=True)
                ed.confirm=None
                ed.notice='临时访客已清空'
            else:ed.confirm='temp'
        elif 55<=y<259 and x>=345 and (y-55)//51<len(ed.visible):
            k=ed.visible[(y-55)//51]
            if ed.confirm==k:
                ed.notice='已删除' if self.db.remove(k) else '删除失败，请重试'
                ed.confirm=None
            else:ed.confirm=k
        else:ed.confirm=None
        self.draw_roster()

    def edit_name(self):
        self.cam.select(None)
        self.job=None
        self.recent=None
        self.editor=names.Editor(self.db.alias())
        self.changed=now()
        self.show(ui.keyboard(self.editor))

    def edit_tap(self,x,y):
        ed=self.editor
        if isinstance(ed,names.Roster):return self.roster_tap(x,y)
        key=ed.key_at(x,y)
        if not key:return
        self.changed=now()
        if key=='back':return self.start_face()
        if key=='save':
            name=ed.value()
            self.db.purge()
            if ed.save and self.db.unavailable:ed.notice='长期库不可用'
            elif name and self.db.used(name) and not ed.save:ed.notice='名字已用，换一个吧'
            elif name:return self.start_face(name,save=ed.save)
        else:ed.apply(key)
        self.show(ui.keyboard(ed))

    def release(self,e):
        if self.press is not None and now()-self.press>1.15 and self.mode==-1 and e.y<73:
            self.goto(-2)
        self.press=None

    def tap(self,e):
        self.press=None
        t=now()
        if t-self.lasttap<(.08 if self.editor else .14):return
        self.lasttap=t
        self.gate.cancel(t)
        self.feedback=None
        x,y=e.x,e.y
        m=self.mode
        if self.dashboard:
            if y<54 and x<110:self.panel(False)
            elif y<54 and x>=310:
                self.gestures=not self.gestures
                self.panel(True)
            return
        if self.editor:return self.edit_tap(x,y)
        if m==-2:
            if y>231:
                if x>241:self.w.quit()
                else:self.goto(-1)
            return
        if m==-1:
            if y<73:
                if x>=343:self.goto(0,True)
                elif x>=246:self.panel(True)
                else:
                    self.press=now()
                    self.title_taps.append(self.press)
                    if len(self.title_taps)==3 and self.press-self.title_taps[0]<1.6:
                        self.title_taps.clear()
                        self.press=None
                        self.goto(-2)
                return
            self.goto((3+int(x>=240)) if y>=191 else max(0,min(2,(x-7)//156)))
            return
        if m==0 and self.view in (1,3,4):
            if self.view in (3,4) and x>=430:self.view=7-self.view
            else:self.view=self.back
            self.begin()
            return
        if self.view==8:
            self.view=0
            self.begin()
            return
        if y<52:
            if x<104:self.goto(-1)
            elif x>=370:self.goto(-1 if self.auto else (m+1)%PAGES)
            elif x>=195 and not (self.job and self.job.action=='enroll'):self.panel(True)
            return
        if self.auto:
            self.auto=False
            self.next_page=0
        if m==0:
            if y>=261:
                idx=min(3,x//120)
                if idx==3:self.turn=(self.turn+1)%4
                else:
                    self.view=idx
                    self.back=0
            else:
                self.back=self.view
                self.view=1 if self.view==0 and x>=240 else (3 if x<240 else 4)
            self.begin()
        elif m<=3:
            if x<330 or y>=260:self.view=8
            elif y>=198:self.turn=(self.turn+1)%4
            else:return
            self.begin()
        elif self.job and 261<=y<314:
            self.face_tap(x)

    def face_tap(self,x):
        j=self.job
        if 6<=x<131:
            self.turn=(self.turn+1)%4
            self.start_face(j.name,save=j.save)
            # Discard old orientation samples without renewing enrollment.
            if j.action=='enroll':self.job.until=j.until
        elif 137<=x<313:
            if j.action=='enroll':self.start_face()
            else:self.edit_name()
        elif 319<=x<474 and j.action!='enroll':self.open_roster()

    def face_result(self,j,stamp,box,hint,t,samples=None):
        if j.action=='preview':
            return '初次见面','点「姓名入库」',('请单人体验' if hint=='请单人体验' else '可用昵称或访客编号')
        if not box:
            self.recent=None
            return ('正在入库' if j.action=='enroll' else '单人体验',
                    hint or '请正对镜头','请本人操作')
        if samples is None:
            with self.cam.lock:samples=list(j.samples)
        wait=('采集中','请保持正脸',f'稳定画面  {min(3,len(samples))} / 3')
        if len(samples)<3 or samples[-1][0]!=stamp:return wait
        if stamp-samples[0][0]>900000000:return wait
        b=np.array([s[1] for s in samples])
        if np.max(np.ptp(b,axis=0))>.22*b[0,2]:
            self.recent=None
            return wait
        state,key=self.db.match([s[2] for s in samples],j.name,j.save)
        if state in ('added','exists','promoted'):
            # Switch in place. Keep the verified samples in the live queue
            # so the next frame can immediately revalidate the same guest.
            with self.cam.lock:
                j.action='match'
                j.name=None
                j.save=False
                j.until=t+60
            status={'added':'入库成功','exists':'已经入库','promoted':'已长期保存'}[state]
            self.recent=(key,t+3,status)
            self.receipt=(key,t+3)
            self.notice=('',0)
            print('Guest registration',state,'count',len(self.db.entries),flush=True)
        if state in ('known','added','exists','promoted'):
            status='欢迎回来'
            if self.recent and self.recent[0]==key and t<self.recent[1]:status=self.recent[2]
            else:self.recent=None
            entry=self.db.entries[key]
            return status,entry.name,('本机长期保存' if entry.saved else '临时访客 · 10 分钟')
        self.recent=None
        if state=='unknown':return '初次见面','新访客','点「姓名入库」加入'
        problems={'invalid':'姓名已用，请换一个','full':'访客已满，请先管理',
                  'storage':'长期保存失败，请重试','rename':'请用原昵称转为长期'}
        if state in problems:
            self.start_face(notice=problems[state])
            return '未保存','入库未完成',problems[state]
        return '请稍等','请保持正脸','相似度接近' if state=='ambiguous' else '正在核对画面'

    def render_face(self,j,stamp,res,t,samples):
        rgb,box,hint,_=res
        if box and j.action!='enroll':j.until=t+60
        status,headline,detail=self.face_result(j,stamp,box,hint,t,samples)
        if self.notice[0] and t<self.notice[1]:detail=self.notice[0]
        im=ui.face_view(self.mode,rgb,box,status,headline,detail,
                  len(self.db.entries),self.job.action=='enroll',self.job.save,self.db.unavailable)
        # Keep a separate transaction receipt if the person moves away.
        # Never attach an old name to a different face or a group.
        if self.receipt and t<self.receipt[1] and (not self.recent or status=='采集中'):
            ui.pill(im,128,229,'入库完成 · 可查看访客库',ui.NAVY,ui.MINT,14)
        self.show(im)

    def update(self):
        self.switch_depth()
        t=now()
        self.db.purge()
        if self.controls(t):return
        if self.auto and t>=self.next_page:
            self.goto(AUTO[(AUTO.index(self.mode)+1)%len(AUTO)],True)
            return
        j=self.job
        if j is None:
            if self.mode==-1 and t>=self.next_wink:
                self.home(not self.winking)
            if self.editor and t-self.changed>60:self.goto(-1)
            elif isinstance(self.editor,names.Roster) and self.editor.ids!=tuple(reversed(self.db.entries)):
                self.draw_roster()
            return
        if j.mode>=4:
            if t>=j.until:
                if j.action=='enroll':self.start_face(notice='未入库，请重试')
                else:self.goto(-1)
                return
            if j.action=='match' and not self.db.entries:
                self.start_face(notice='访客已到期')
                return
        if j.mode==4:
            # Take the result and its three-frame window under the same lock.
            with self.cam.lock:
                item=self.cam.result
                samples=list(j.samples)
        else:item=self.cam.result
        if not item or item[0]==self.laststamp:
            if t-self.lastimage>(.9 if j.mode>=4 else 3) and not self.stalled:
                self.show(ui.waiting(self.mode,True,self.auto))
                self.stalled=True
            return
        stamp,res,arrival=item
        self.laststamp=stamp
        if res is None:
            if j.mode>=4:self.show(ui.waiting(j.mode,True))
            elif not self.stalled:self.show(ui.waiting(self.mode,True,self.auto))
            self.stalled=True
            return
        self.stalled=False
        self.lastimage=t
        if j.mode==0:
            image=ui.stereo(self.view,self.auto,res)
            if res[1] and self.view in (0,1):self.paired+=1
            if not res[1] and self.view in (0,1) and t-self.started>9:
                ui.pill(image,240,200,'深度未就绪 · 回首页重进')
        elif j.mode<=3:image=ui.live(j.mode,self.view,self.auto,*res)
        else:
            self.render_face(j,stamp,res,t,samples)
            return
        self.show(image)
        self.count+=1
        if t-self.stat>=5:
            ok,miss,age=self.cam.pose_window()
            print(f'live mode={j.mode} view={j.view} fps={self.count/(t-self.stat):.1f} '
                  f'delay_ms={(time.time_ns()-stamp)/1e6:.0f} '
                  f'depth_pairs={self.paired} pose_ok={ok} pose_miss={miss} pose_max_ms={age}',flush=True)
            self.paired=self.count=0
            self.stat=t

    def tick(self):
        try:self.update()
        except Exception:
            traceback.print_exc()
            self.goto(-1)
        self.w.after(10 if self.job else 85,self.tick)

    def close(self):
        self.db.purge(True)
        self.cam.close()
        self.w.destroy()

if __name__=='__main__':
    cv.setNumThreads(1)
    rclpy.init()
    w=tk.Tk()
    app=App(w)
    signal.signal(signal.SIGTERM,lambda *_:w.quit())
    signal.signal(signal.SIGINT,lambda *_:w.quit())
    try:w.mainloop()
    finally:
        app.close()
        rclpy.try_shutdown()
