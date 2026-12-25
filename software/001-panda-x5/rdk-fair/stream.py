"""Single camera stream for all exhibit modes. No frame or feature logging."""
from collections import deque
from pathlib import Path
import os, sys, threading, time
import cv2 as cv
import numpy as np
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image as ROSImage
from engines import Face,Yolo
from depth_budget import DepthFeed
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'rdk-stereo'))
from preview import depth_rgb, nv12_rgb, PALETTE
from depth_filter import DepthStabilizer

def rotate(a,turn):
    if not turn:return a
    return cv.rotate(a,(None,cv.ROTATE_90_CLOCKWISE,cv.ROTATE_180,cv.ROTATE_90_COUNTERCLOCKWISE)[turn])

def fit(shape,w,h):
    a,b=shape[:2]
    s=min(w/b,h/a)
    return max(2,int(b*s)//2*2),max(2,int(a*s)//2*2)

class Camera:
    def __init__(self):
        self.node=rclpy.create_node('tuanzi_camera')
        self.data=[deque(maxlen=7) for i in range(3)]
        self.end=threading.Event()
        self.updated=threading.Event()
        self.lock=threading.Lock()
        self.job=None
        self.result=None
        self.nets={}
        self.hands=threading.Event()
        self.hand_frame=self.hand_event=None
        # Only count responses for the current job, never retry placeholders.
        self.pose_ok=self.pose_miss=self.pose_max_ms=0
        self.nav=True
        self.turn=0
        self.face=None
        self.stable=DepthStabilizer()
        topics=['/image_left_raw','/image_right_raw','/StereoNetNode/stereonet_depth']
        for i,t in enumerate(topics):
            self.node.create_subscription(ROSImage,t,lambda m,i=i:self.accept(i,m),qos_profile_sensor_data)
        self.feed=DepthFeed(self.node,ROSImage)
        self.threads=[threading.Thread(target=f,daemon=True) for f in (self.spin,self.work,self.hand_loop)]
        for t in self.threads:t.start()

    def spin(self):
        while not self.end.is_set() and rclpy.ok():
            rclpy.spin_once(self.node,timeout_sec=.1)

    def accept(self,i,m):
        job=self.job
        if not job and (i or not self.nav):return
        if i==1 and not (job.mode==0 and job.view in (2,4)):return
        if i==2 and not (job.mode==0 and job.view in (0,1)):return
        if i<2 and m.encoding.lower()!='nv12':return
        if i==2 and m.encoding not in ('mono16','16UC1'):return
        t=m.header.stamp
        stamp=t.sec*10**9+t.nanosec
        with self.lock:
            if self.job is not job:return
            arrival=time.monotonic()
            if i==0 and (self.nav or (job and job.mode==2)):
                self.hand_frame=(stamp,m,arrival)
                self.hands.set()
            if not job or job.mode==2:return
            self.data[i].append((stamp,m,arrival))
        self.updated.set()

    def select(self,job):
        with self.lock:
            self.result=None
            self.job=job
            self.pose_ok=self.pose_miss=self.pose_max_ms=0
            self.hand_frame=self.hand_event=None
            self.hands.set()
            for q in self.data:q.clear()
        self.updated.set()

    def get(self,job):
        with self.lock:
            if job is not self.job or not self.data[0]:return
            if job.mode==0 and job.view in (0,1,2):
                i=1 if job.view==2 else 2
                for ts,peer,arrival in reversed(self.data[i]):
                    if time.monotonic()-arrival>.42:break
                    a,left,_=min(self.data[0],key=lambda r:abs(r[0]-ts))
                    if abs(ts-a)<4000000:return ts,left,peer
                # The current left stream stays visible while StereoNet is starting.
                if self.data[i] and time.monotonic()-self.data[i][-1][2]<.42:return
            j=1 if job.mode==0 and job.view==4 else 0
            if not self.data[j]:return
            ts,left,arrival=self.data[j][-1]
            if time.monotonic()-arrival<.4:return ts,left,None

    def stereo(self,j,ts,left,peer):
        frames=[]
        w,h=((238,196) if j.turn%2==0 else (208,172)) if j.view in (0,2) else (
              (388,320) if j.turn%2==0 else (320,264))
        if j.view!=1 or peer is None:
            frames.append(rotate(nv12_rgb(left,w,h),j.turn))
        if peer is not None:
            if j.view==2:rgb=nv12_rgb(peer,w,h)
            else:rgb=depth_rgb(peer,w,h,left,self.stable,ts)
            frames.append(rotate(rgb,j.turn))
        return frames,peer is not None

    def run(self,j,ts,left,peer):
        if j.mode==0:return self.stereo(j,ts,left,peer)
        rows=left.height*3//2
        nv=np.ndarray((rows,left.width),np.uint8,buffer=left.data,strides=(left.step,1))
        bgr=rotate(cv.cvtColor(nv,cv.COLOR_YUV2BGR_NV12),j.turn)
        if j.mode<=3:
            if j.mode not in self.nets:self.nets[j.mode]=Yolo(j.mode)
            return self.nets[j.mode].run(bgr)
        rgb=cv.cvtColor(bgr,cv.COLOR_BGR2RGB)
        if time.monotonic()>=j.until or self.job is not j:return rgb,None,'',None
        if self.face is None:self.face=Face()
        row,msg=self.face.find(bgr,matching=j.action=='match')
        if row is None or self.job is not j:return rgb,None,msg,None
        result=None if j.action=='preview' else self.face.infer(bgr,row)
        return rgb,tuple(map(int,row[:4])),'',result

    def navigation(self,enabled,turn):
        with self.lock:
            if (enabled,turn)==(self.nav,self.turn):return
            self.nav,self.turn=enabled,turn
            self.hand_frame=self.hand_event=None
        self.hands.set()

    def hand_loop(self):
        # One shared pipeline. A separate, latest-frame-only consumer keeps
        # gesture inference off the time-critical depth / YOLO / face path.
        pose=None
        last=-1
        sampled=0
        failed=False
        try:
            while not self.end.is_set():
                self.hands.wait(.2)
                self.hands.clear()
                with self.lock:
                    j=self.job
                    active,turn=self.nav,self.turn
                    frame=self.hand_frame
                    self.hand_frame=None
                render=j is not None and j.mode==2
                if pose:pose.reap()
                if not active and not render:
                    if pose and pose.procs:pose.stop()
                    continue
                if frame is None:continue
                ts,m,arrival=frame
                # StereoNet keeps the BPU busy. Limit its companion detector
                # to about five Hz before submitting work, not after timeout.
                interval=.18 if j and j.mode==0 else .105
                if ts<=last or (not render and arrival-sampled<interval):continue
                sampled=arrival
                last=ts
                try:
                    if pose is None:
                        from tros_pose import Pose
                        pose=Pose(self.node,companion=True)
                    if render:turn=j.turn
                    nv=np.ndarray((m.height*3//2,m.width),np.uint8,buffer=m.data,strides=(m.step,1))
                    out=pose.run(nv,ts,turn,render=render)
                    intent=pose.intent
                    fresh=pose.fresh
                    failed=False
                    del nv
                except Exception as exc:
                    if not failed:print('gesture error',type(exc).__name__,str(exc)[:120],flush=True)
                    failed=True
                    out,intent,fresh=None,False,False
                    self.end.wait(.35)
                with self.lock:
                    if self.job is j and self.turn==turn and active==self.nav:
                        age=time.monotonic()-arrival
                        if fresh and 0<=age<=.4:
                            self.pose_ok+=1
                            self.pose_max_ms=max(self.pose_max_ms,round(age*1000))
                        else:
                            self.pose_miss+=1
                        if active:self.hand_event=(arrival,intent if fresh else False)
                        if render:self.result=(ts,out,time.monotonic())
                del frame,m,out
        finally:
            if pose:pose.close()

    def pose_window(self):
        with self.lock:
            result=self.pose_ok,self.pose_miss,self.pose_max_ms
            self.pose_ok=self.pose_miss=self.pose_max_ms=0
            return result

    def work(self):
        old=None
        last=-1
        failed=0
        try:
            while not self.end.is_set():
                self.updated.wait(.15)
                self.updated.clear()
                j=self.job
                if j is not old:
                    old=j
                    last=-1
                    self.stable=DepthStabilizer()
                    failed=0
                if not j or j.mode==2:continue
                item=self.get(j)
                if not item:continue
                ts,left,peer=item
                if ts<=last:
                    del item,left,peer
                    continue
                last=ts
                try:
                    out=self.run(j,ts,left,peer)
                    failed=0
                except Exception as e:
                    if not failed:print('mode error',j.mode,type(e).__name__,str(e)[:140],flush=True)
                    failed+=1
                    out=None
                    self.end.wait(.3)
                with self.lock:
                    if self.job is j:
                        self.result=(ts,out,time.monotonic())
                        if j.mode>=4:
                            if out is None or out[-1] is None:j.samples.clear()
                            else:j.samples.append((ts,out[1],out[-1]))
                # The GUI owns the latest result. Do not retain the last
                # camera frame or template in the idle worker after leaving.
                del out, item, left, peer
        finally:
            if self.face:self.face.close()

    def close(self):
        self.select(None)
        self.end.set()
        self.hands.set()
        self.updated.set()
        for t in self.threads:t.join(2)
        if not self.threads[0].is_alive():
            self.node.destroy_node()
            self.feed.close()
