"""Offline exhibition models and opt-in local guest storage."""
import ctypes as ct
import json,os,tempfile
import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
import time
import cv2 as cv
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = Path('/app/pydev_demo')
sys.path.insert(0,str(ROOT))
COCO = """人 自行车 汽车 摩托车 飞机 公交车 火车 卡车 船 红绿灯 消防栓 停车牌 计时器 长椅 鸟 猫 狗 马 羊 牛 大象 熊 斑马 长颈鹿 背包 伞 手提包 领带 行李箱 飞盘 滑雪板 单板 球 风筝 棒球棍 手套 滑板 冲浪板 网球拍 瓶子 酒杯 杯子 叉子 刀 勺子 碗 香蕉 苹果 三明治 橙子 西兰花 胡萝卜 热狗 披萨 甜甜圈 蛋糕 椅子 沙发 盆栽 床 餐桌 马桶 电视 笔记本 鼠标 遥控器 键盘 手机 微波炉 烤箱 烤面包机 水槽 冰箱 书 时钟 花瓶 剪刀 玩具熊 吹风机 牙刷""".split()
assert len(COCO)==80
COLORS=[(84,245,197),(255,199,76),(255,119,149),(116,193,255),(203,158,255),(252,244,107)]
WEIGHTS={1:('02_detection_sample/02_ultralytics_yolo11','YoloV11','detect'),
         3:('03_instance_segmentation_sample/02_ultralytics_yolo11_seg','YoloV11_Seg','seg')}

class Yolo:
    def __init__(self,mode):
        directory,name,task=WEIGHTS[mode]
        root=ROOT/directory
        self.mode=mode
        file=next(root.glob('ultralytics_yolo11*.py'))
        spec=importlib.util.spec_from_file_location(name,file)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        model=root/f'yolo11n_{task}_bayese_640x640_nv12.bin'
        self.net=getattr(module,name)(SimpleNamespace(model_path=str(model),
                                     score_thres=.36,is_open=False))
        self.net.nms_thresh=.48

    def run(self,bgr):
        h,w=bgr.shape[:2]
        m=self.net
        out=m.forward(m.pre_process(bgr))
        boxes,ids,scores,*etc=m.post_process(out,w,h)
        rgb=cv.cvtColor(bgr,cv.COLOR_BGR2RGB)
        labels=[]
        for n,k in enumerate(np.argsort(-scores)[:10]):
            cls=int(ids[k])
            x,y,xx,yy=map(int,boxes[k])
            x,y,xx,yy=max(0,x),max(0,y),min(w,xx),min(h,yy)
            if xx-x<3 or yy-y<3:continue
            color=COLORS[n%6]
            if self.mode==3:
                mask=etc[0][k].astype(np.uint8)
                if mask.shape!=(yy-y,xx-x):mask=cv.resize(mask,(xx-x,yy-y),interpolation=cv.INTER_NEAREST)
                mask=cv.threshold(mask,0,255,cv.THRESH_BINARY)[1]
                roi=rgb[y:yy,x:xx]
                mix=cv.addWeighted(roi,.52,np.full_like(roi,color),.48,0)
                cv.copyTo(mix,mask,roi)
                contours,_=cv.findContours(mask,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)
                cv.drawContours(roi,contours,-1,color,2,cv.LINE_AA)
            else:
                cv.rectangle(rgb,(x,y),(xx-1,yy-1),color,3,cv.LINE_AA)
            labels.append((x,y,COCO[cls]+' '+str(round(float(scores[k])*100))+'%',color))
        return rgb,labels

class Extractor:
    def __init__(self):
        self.lib=ct.CDLL(str(HERE/'face_roi.so'))
        self.handle=ct.c_void_p()
        self.lib.face_start.argtypes=[ct.c_char_p,ct.POINTER(ct.c_void_p)]
        self.lib.face_extract.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_void_p]
        self.lib.face_stop.argtypes=[ct.c_void_p]
        self.lib.face_stop.restype=None
        err=self.lib.face_start(bytes(HERE/'models/faceID.hbm'),ct.byref(self.handle))
        if err:
            self.close()
            raise RuntimeError('FaceID setup '+str(err))

    def __call__(self, crop):
        pic=cv.resize(crop,(128,128),interpolation=cv.INTER_AREA)
        planes=cv.cvtColor(pic,cv.COLOR_BGR2YUV_I420).reshape(-1)
        nv=planes.copy()
        nv[16384::2]=planes[16384:20480]
        nv[16385::2]=planes[20480:]
        out=np.zeros(128,np.int32)
        rc=self.lib.face_extract(self.handle,nv.ctypes.data,out.ctypes.data)
        if rc: raise RuntimeError('FaceID inference '+str(rc))
        v=out.astype(np.float32)
        n=float(np.linalg.norm(v))
        if n<1:raise ValueError('invalid embedding')
        return v/n

    def close(self):
        if self.handle:
            self.lib.face_stop(self.handle)
            self.handle=None

class Face:
    def __init__(self):
        self.detect=cv.FaceDetectorYN.create(str(HERE/'models/yunet.onnx'),'',(320,320),.76,.30,512)
        self.extract=None

    def find(self,bgr,matching=False):
        h,w=bgr.shape[:2]
        # Localise on a smaller frame. Always crop the original for inference.
        dw,dh={(544,448):(320,256),(448,544):(256,320)}.get((w,h),(w,h))
        small=bgr if (w,h)==(dw,dh) else cv.resize(bgr,(dw,dh),interpolation=cv.INTER_LINEAR)
        self.detect.setInputSize((dw,dh))
        rows=self.detect.detect(small)[1]
        if rows is None:return None,'请正对镜头'
        if len(rows)!=1:return None,'请单人体验'
        rows[0,:14:2]*=w/dw
        rows[0,1:14:2]*=h/dh
        x,y,bw,bh=rows[0,:4].astype(int)
        if bw<(52 if matching else 70) or bh<(60 if matching else 78):return None,'请靠近一点'
        if abs(x+bw/2-w/2)>(.36 if matching else .25)*w or min(x,y,w-x-bw,h-y-bh)<1:
            return None,'请移至中央'
        return rows[0],''

    def infer(self,bgr,row):
        x,y,w,h=row[:4]
        # Square region centred on the face, clipped to this frame.
        r=max(w,h)*.55
        cx,cy=x+w/2,y+h/2
        crop=bgr[max(0,int(cy-r)):int(cy+r),max(0,int(cx-r)):int(cx+r)]
        if self.extract is None:self.extract=Extractor()
        return self.extract(crop)

    def close(self):
        if self.extract:self.extract.close()

class Guests:
    """Keep temporary entries in RAM. Only opted-in entries reach the vault."""
    def __init__(self,home=None):
        self.entries={}
        self.serial=0
        self.unavailable=False
        self.home=home
        if home is not None:
            self.path=Path(home)/'.local/share/rdk-fair-private/guests.enc'
            self.keyfile=Path(home)/'.config/rdk-fair/guests.key'
            try:
                if self.path.exists():self.load()
            except Exception:
                # Never overwrite an unreadable file with a partial database.
                self.unavailable=True
                print('Guest vault unavailable. Temporary mode only.',flush=True)

    def cipher(self,create=False):
        from cryptography.fernet import Fernet
        if create and not self.keyfile.exists() and not self.path.exists():
            self.keyfile.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            with os.fdopen(os.open(self.keyfile,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as out:
                out.write(Fernet.generate_key())
                out.flush()
                os.fsync(out.fileno())
        return Fernet(self.keyfile.read_bytes())

    def load(self):
        payload=json.loads(self.cipher().decrypt(self.path.read_bytes()))
        rows=payload['guests']
        if payload['version']!=1 or not isinstance(rows,list) or len(rows)>12:
            raise ValueError('Invalid guest store')
        entries={}
        seen=set()
        for k,(name,values) in enumerate(rows,1):
            vec=np.array(values,dtype=np.float32)
            if (not isinstance(name,str) or not name.isalnum() or len(name)>6
                    or name.casefold() in seen or vec.shape!=(128,)
                    or not np.isclose(np.linalg.norm(vec),1.,atol=1e-4)):
                raise ValueError('Invalid guest entry')
            seen.add(name.casefold())
            entries[k]=SimpleNamespace(end=float('inf'),name=name,feature=vec,saved=True)
        self.entries=entries
        self.serial=len(entries)

    def commit(self,entries):
        if self.home is None or self.unavailable:return False
        try:
            rows=[[e.name,e.feature.tolist()] for e in entries.values() if e.saved]
            if not rows:
                self.path.unlink(missing_ok=True)
                return True
            raw=json.dumps(dict(version=1,guests=rows),allow_nan=False).encode()
            token=self.cipher(create=True).encrypt(raw)
            self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.path.parent,delete=False) as out:
                tmp=Path(out.name)
                try:
                    out.write(token)
                    out.flush()
                    os.fsync(out.fileno())
                    out.close()
                    os.replace(tmp,self.path)
                finally:
                    tmp.unlink(missing_ok=True)
            return True
        except Exception:
            print('Could not commit guest vault',flush=True)
            return False

    def remove(self,k):
        if k not in self.entries:return True
        if self.entries[k].saved and not self.commit({i:e for i,e in self.entries.items() if i!=k}):
            return False
        self.entries.pop(k).feature.fill(0)
        return True

    def purge(self,all_entries=False,temporary=False):
        # Shutdown clears process memory only. Disk deletion is always explicit.
        t=time.monotonic()
        for k,entry in list(self.entries.items()):
            if all_entries or (not entry.saved and (temporary or t>=entry.end)):
                entry.feature.fill(0)
                del self.entries[k]

    def used(self,name):
        return any(e.name.casefold()==name.casefold() for e in self.entries.values())

    def alias(self):
        n=self.serial+1
        while self.used(f'团子{n:02d}'):n+=1
        return f'团子{n:02d}'

    def match(self,arr,name=None,save=False):
        self.purge()
        v=np.asarray(arr,np.float32)
        if v.shape!=(3,128) or not np.isfinite(v).all() or np.min(v@v.T)<.68:
            return 'unstable',None
        probe=v.mean(axis=0)
        probe/=max(float(np.linalg.norm(probe)),1e-8)
        sims=sorted(((float(probe@e.feature),k) for k,e in self.entries.items()),reverse=True)
        if sims and sims[0][0]>=.76:
            score,k=sims[0]
            if len(sims)>1 and score-sims[1][0]<.05:return 'ambiguous',None
            if name is None:return 'known',k
            existing=self.entries[k]
            if save and not existing.saved:
                if existing.name.casefold()!=name.casefold():return 'rename',k
                saved=SimpleNamespace(name=existing.name,feature=probe,saved=True,end=float('inf'))
                if not self.commit({**self.entries,k:saved}):return 'storage',None
                existing.feature.fill(0)
                self.entries[k]=saved
                return 'promoted',k
            return 'exists',k
        if name is None:return 'unknown',None
        if not 1<=len(name)<=6 or not name.isalnum() or self.used(name):return 'invalid',None
        if len(sims)>=12:return 'full',None
        k=self.serial+1
        entry=SimpleNamespace(name=name,feature=probe,saved=save,
                              end=float('inf') if save else time.monotonic()+600)
        if save and not self.commit({**self.entries,k:entry}):return 'storage',None
        self.entries[k]=entry
        self.serial=k
        return 'added',k
