"""RDK X5 official TROS body, hand and gesture models on the left stereo stream."""
import os
from pathlib import Path
import signal
import subprocess
import threading
import time

import cv2 as cv
import numpy as np
from controls import candidate, thumb_direction
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

LIB=Path('/opt/tros/humble/lib')
BODY='mono2d_body_detection'
HAND='hand_lmk_detection'
GESTURE='hand_gesture_detection'
# StereoNet plus another TROS graph can take 200–330 ms per result.
# Still only one request in flight. Leave margin for dispatch before the
# independent 400 ms gesture freshness check in GestureGate.
REPLY_TIMEOUT = .35
MODEL='multitask_body_head_face_hand_kps_960x544.hbm'
GESTURES={2:'点赞',3:'胜利 V',4:'嘘',5:'张开手掌',11:'OK',12:'拇指向左',13:'拇指向右',
          14:'666',15:'捏合拖动',16:'逆时针画圈',17:'顺时针画圈'}
BONES=((0,1),(0,2),(1,3),(2,4),(5,6),(5,7),(7,9),(6,8),(8,10),
       (5,11),(6,12),(11,12),(11,13),(13,15),(12,14),(14,16),(9,17),(10,18))
COLORS=((96,244,207),(248,215,82),(255,126,160),(85,199,255),(198,156,252))
DARK=(24,34,54)

def encode(nv,stamp,seq,turn):
    """Copy both NV12 planes without stretching the X5's rectified left image."""
    h,w=nv.shape[0]*2//3,nv.shape[1]
    luma=nv[:h]
    uv=nv[h:].reshape(h//2,w//2,2)
    if turn:
        direction=(None,cv.ROTATE_90_CLOCKWISE,cv.ROTATE_180,cv.ROTATE_90_COUNTERCLOCKWISE)[turn]
        luma=cv.rotate(luma,direction)
        uv=cv.rotate(uv,direction)
        h,w=luma.shape
    if w>960 or h>544:raise ValueError('pose expects the rectified X5 stream')
    x,y=((960-w)//4)*2,((544-h)//4)*2
    buf=np.empty((816,960),np.uint8)
    buf[:544].fill(16)
    buf[544:].fill(128)
    buf[y:y+h,x:x+w]=luma
    buf[544+y//2:544+(y+h)//2,x:x+w]=uv.reshape(h//2,w)
    msg=Image(width=960,height=544,step=960,encoding='nv12',data=buf.tobytes())
    msg.header.stamp.sec,msg.header.stamp.nanosec=divmod(int(stamp),10**9)
    msg.header.frame_id=str(seq)
    return msg,(x,y)

def display(nv,turn):
    rgb=cv.cvtColor(nv,cv.COLOR_YUV2RGB_NV12)
    if turn:rgb=cv.rotate(rgb,(None,cv.ROTATE_90_CLOCKWISE,cv.ROTATE_180,cv.ROTATE_90_COUNTERCLOCKWISE)[turn])
    return rgb

def hand_lines(rgb,points,large=False):
    thickness=3 if large else 2
    style=cv.LINE_AA if large else cv.LINE_8
    lines=[]
    for finger,color in enumerate(COLORS):
        start=1+4*finger
        ids=[0,start,start+1,start+2,start+3]
        lines.append((points[ids],color))
    for line,color in lines:
        cv.polylines(rgb,[line],False,DARK,thickness+2,style)
    for line,color in lines:
        cv.polylines(rgb,[line],False,color,thickness,style)
    for i,p in enumerate(points):
        cv.circle(rgb,tuple(p),3 if large or not i%4 else 2,(253,253,235),-1,style)

def hand_panel(points):
    panel=np.full((94,132,3),DARK,np.uint8)
    lo=np.min(points,axis=0)
    span=np.ptp(points,axis=0)
    scale=min(114/max(span[0],1),78/max(span[1],1))
    p=np.rint((points-lo-span/2)*scale+[66,47]).astype(np.int32)
    hand_lines(panel,p,True)
    return panel

def body_lines(rgb,xy,valid):
    links=[(a,b) for a,b in BONES if valid[a] and valid[b]]
    for width in (7,4):
        for a,b in links:
            c=COLORS[0 if b<7 or b in (11,12) else 1+(b%2)]
            cv.line(rgb,tuple(xy[a]),tuple(xy[b]),DARK if width==7 else c,width,cv.LINE_8)
    for i,p in enumerate(xy):
        if valid[i]:
            radius=3 if i<5 else 5
            cv.circle(rgb,tuple(p),radius+1,DARK,-1,cv.LINE_8)
            cv.circle(rgb,tuple(p),radius,(255,250,224),-1,cv.LINE_8)

def gestures(msg):
    if msg is None:return {}
    return {t.track_id:int(a.value) for t in msg.targets for a in t.attributes
            if a.type=='gesture' and (a.value in GESTURES or a.value==0)}

class Skeleton:
    def __init__(self):
        self.old={}
        self.codes={}
        self.thumbs={}
        self.motion={}

    def draw(self,rgb,transform,stamp,static,dynamic):
        x,y=transform
        h,w=rgb.shape[:2]
        labels=gestures(static)
        movement=gestures(dynamic)
        trajectories={}
        bodies=0
        hands=[]
        fresh={}
        codes={}
        thumbs={}
        for target in static.targets:
            for p in target.points:
                is_body=p.type=='body_kps'
                if not is_body and p.type!='hand_kps':continue
                if len(p.point)!=(19 if is_body else 21):continue
                xy=np.array([(v.x-x,v.y-y) for v in p.point],np.float32)
                valid=((xy>=0)&(xy<[w,h])).all(axis=1)
                if len(p.confidence)==len(xy):
                    valid &= np.asarray(p.confidence)>.46
                key=(p.type,target.track_id)
                old=self.old.get(key)
                if old and 0<stamp-old[0]<180000000:
                    # Dampen small jitter only. Large displacements follow the live frame.
                    diff=np.linalg.norm(xy-old[1],axis=1)
                    keep=valid & old[2] & (diff<24)
                    gain=np.clip(.38+diff[keep]/30,.38,1)[:,None]
                    xy[keep]=old[1][keep]+gain*(xy[keep]-old[1][keep])
                fresh[key]=(stamp,xy,valid)
                points=np.rint(xy).astype(np.int32)
                if is_body:
                    if valid.sum()<3:continue
                    bodies+=1
                    body_lines(rgb,points,valid)
                elif valid.all():
                    code=labels.get(target.track_id)
                    # Suppress one-frame side labels in the detail panel as
                    # well. Never use the smoothed drawing for navigation.
                    if code in (0,12,13):
                        code=thumb_direction(xy[:,0],xy[:,1],np.ptp(xy,axis=0).max(),code)
                        if code:
                            prev,side,n=self.thumbs.get(key,(0,None,0))
                            n=n+1 if side==code and 0<stamp-prev<230000000 else 1
                            thumbs[key]=(stamp,code,n)
                            if n<3:code=None
                    # Require real movement before accepting a dynamic class.
                    trace=[v for v in self.motion.get(key,()) if 0<stamp-v[0]<650000000]
                    trace.append((stamp,xy[[0,4,8,12]].copy()))
                    trajectories[key]=trace
                    dyn=movement.get(target.track_id)
                    if dyn in (15,16,17) and len(trace)>=4:
                        span=np.ptp(xy,axis=0).max()
                        if np.ptp([t[1] for t in trace],axis=0).max()>max(12,.15*span):
                            code=dyn
                    if code:codes[key]=(stamp,code)
                    elif key in self.codes and 0<stamp-self.codes[key][0]<230000000:
                        codes[key]=self.codes[key]
                        code=codes[key][1]
                    size=int(np.prod(np.ptp(points,axis=0)))
                    hands.append((code,size,points))
        self.motion=trajectories
        self.old=fresh
        self.codes=codes
        self.thumbs=thumbs
        for _,_,pts in hands:hand_lines(rgb,pts)
        best=max(hands,key=lambda row:(bool(row[0]),row[1]),default=None)
        label=GESTURES.get(best[0],'试试比 V') if best else ('举手比 V' if bodies else '请站入画面')
        return rgb,(bodies,len(hands),label,hand_panel(best[2]) if best else None)

class Pose:
    """Worker-owned inference nodes. No camera driver, image dumps, or web server."""
    def __init__(self,node,*,companion=False):
        from ai_msgs.msg import PerceptionTargets
        from depth_budget import reserve_pose
        # Camera already budgets for its own shared navigation/pose graph.
        self.lease=None if companion else reserve_pose()
        self.ns='/fair_pose_'+str(os.getpid())
        self.node=node
        self.cv=threading.Condition()
        self.wanted=None
        self.output={}
        self.procs=[]
        self.exiting=[]
        self.ready=self.fresh=False
        self.retry=0
        self.seq=0
        self.skeleton=Skeleton()
        self.pub=node.create_publisher(Image,self.ns+'/image',2)
        for key in ('static','dynamic'):
            node.create_subscription(PerceptionTargets,self.ns+'/'+key,
                lambda msg,k=key:self.receive(k,msg),qos_profile_sensor_data)

    def receive(self,key,msg):
        stamp=msg.header.stamp
        with self.cv:
            if self.wanted!=(stamp.sec*10**9+stamp.nanosec,msg.header.frame_id):return
            self.output[key]=msg
            self.cv.notify_all()

    def spawn(self,pkg,suffix,source,params):
        args=['./'+pkg,'--ros-args','--log-level','error','-r','__node:=fair_'+suffix]
        if pkg!=GESTURE:
            args+=['-r','/image_raw:='+self.ns+'/image','-p','is_shared_mem_sub:=0']
        if source:args+=['-p','ai_msg_sub_topic_name:='+self.ns+'/'+source]
        args+=['-p','ai_msg_pub_topic_name:='+self.ns+'/'+suffix]
        for p in params:args+=['-p',p]
        self.procs.append(subprocess.Popen(args,cwd=LIB/pkg,stdin=subprocess.DEVNULL))

    def start(self):
        try:
            self.spawn(BODY,'body',None,['model_type:=0','model_file_name:=config/'+MODEL])
            self.spawn(HAND,'hand','body',[])
            self.spawn(GESTURE,'static','hand',['is_dynamic_gesture:=false','time_interval_sec:=0.2'])
            self.last_ok=time.monotonic()
            self.ready=False
        except Exception:
            self.stop()
            self.retry=time.monotonic()+3
            raise

    def reap(self):
        live=[]
        for p,until in self.exiting:
            if p.poll() is None:
                if time.monotonic()>=until:p.kill()
                live.append((p,until))
        self.exiting=live

    def stop(self):
        self.ready=self.fresh=False
        self.intent=False
        with self.cv:
            self.wanted=None
            self.output.clear()
        for p in self.procs:
            if p.poll() is None:
                p.send_signal(signal.SIGINT)
                self.exiting.append((p,time.monotonic()+1))
        self.procs=[]
        self.skeleton=Skeleton()

    def close(self):
        self.stop()
        for p,_ in self.exiting:
            try:p.wait(timeout=.3)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait()
        self.exiting=[]
        if self.lease is not None:self.lease.close()

    def run(self,nv,stamp,turn=0,render=True):
        self.fresh=False
        self.intent=False
        result=self.infer(nv,stamp,turn,render)
        if isinstance(result,str):
            return (display(nv,turn),(0,0,result,None)) if render else None
        static,dynamic,transform=result
        self.fresh=True
        h,w=nv.shape[0]*2//3,nv.shape[1]
        if turn%2:h,w=w,h
        self.intent=candidate(static,transform,w,h)
        if render:return self.skeleton.draw(display(nv,turn),transform,stamp,static,dynamic)

    def infer(self,nv,stamp,turn,render):
        t=time.monotonic()
        self.reap()
        if self.procs and (any(p.poll() is not None for p in self.procs) or t-self.last_ok>5):
            print('pose pipeline lost, restarting',flush=True)
            self.stop()
            self.retry=t+1
        if not self.procs:
            if t<self.retry:return '正在重试'
            if self.exiting:return '模型切换中'
            self.start()
        if render and len(self.procs)==3 and not self.exiting:
            self.spawn(GESTURE,'dynamic','hand',['is_dynamic_gesture:=true','time_interval_sec:=0.2'])
        if not render and len(self.procs)==4:
            p=self.procs.pop()
            p.send_signal(signal.SIGINT)
            self.exiting.append((p,t+1))
            self.skeleton=Skeleton()
        if self.pub.get_subscription_count()<2:return '模型启动中'
        self.seq+=1
        msg,transform=encode(nv,stamp,self.seq,turn)
        with self.cv:
            self.wanted=(stamp,msg.header.frame_id)
            self.output.clear()
        self.pub.publish(msg)
        with self.cv:
            # One outstanding frame. Under StereoNet, waiting applies back
            # pressure. The UI still rejects commands older than 400 ms.
            self.cv.wait_for(lambda:'static' in self.output,timeout=REPLY_TIMEOUT)
            if render and len(self.procs)==4 and 'static' in self.output:
                self.cv.wait_for(lambda:'dynamic' in self.output,timeout=.008)
            static=self.output.get('static')
            dynamic=self.output.get('dynamic')
            self.wanted=None
            self.output.clear()
        if static is None:
            return '等待同步' if self.ready else '模型启动中'
        self.last_ok=time.monotonic()
        if not self.ready:print('pose: first synchronized TROS result',flush=True)
        self.ready=True
        return static,dynamic,transform
