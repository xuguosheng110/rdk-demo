"""Static, on-device test. No live camera, visitor images, or running database."""
import tempfile,subprocess,sys
import time,threading,cv2 as cv, numpy as np
from types import SimpleNamespace as NS
from stream import Camera
from app import App
from controls import GestureGate
from engines import Guests
import ui,names

def makepic(pic):
    i420=cv.cvtColor(pic,cv.COLOR_BGR2YUV_I420).reshape(-1)
    nv=i420.copy()
    pixels=pic.shape[0]*pic.shape[1]
    nv[pixels::2]=i420[pixels:pixels+pixels//4]
    nv[pixels+1::2]=i420[pixels+pixels//4:]
    return NS(data=nv.tobytes(),step=pic.shape[1],height=pic.shape[0],width=pic.shape[1])

cv.setNumThreads(1)
img=cv.imread('/opt/tros/humble/share/face_landmarks_detection/config/image.png')
blank=np.zeros((448,544,3),np.uint8)
blank[22:426,97:447]=cv.resize(img,(350,404))
names.build_index()
assert '明' in names.INDEX['ming']
cam=Camera.__new__(Camera)
cam.face=None
cam.lock=threading.Lock()
cam.select=lambda job:setattr(cam,'job',job)
ap=App.__new__(App)
ap.cam=cam
vault=tempfile.TemporaryDirectory()
ap.db=Guests(vault.name)
ap.mode=4
ap.turn=ap.view=0
ap.auto=False
ap.gate=GestureGate()
ap.dashboard=False
ap.show=lambda im:im.size==(480,320)
ap.start_face()

def tap(x,y):
    e=NS(x=x,y=y)
    ap.lasttap=0
    ap.tap(e)
    ap.release(e)

def press(key):
    x,y,w,h=next(k[:4] for k in ap.editor.keys() if k[-1]==key)
    tap(x+w//2,y+h//2)

def scan():
    result=None
    j=ap.job
    t=time.monotonic()
    action=j.action
    j.samples.clear()
    for i in range(3):
        ts=100000000*i
        pic=cv.convertScaleAbs(blank,alpha=(1+i*.012),beta=0)
        rgb,box,hint,res=cam.run(j,ts,makepic(pic),None)
        assert res is not None,hint
        j.samples.append((ts,box,res))
        result=ap.face_result(j,ts,box,hint,time.monotonic())
        assert ui.face_view(j.mode,rgb,box,*result,len(ap.db.entries)).size==(480,320)
        if i<2:assert result[0]=='采集中'
    print('PASS three static frames',action,round((time.monotonic()-t)*1000),'ms')
    return result

assert ap.job.action=='preview'
assert cam.run(ap.job,0,makepic(blank),None)[3] is None
assert cam.face.extract is None
tap(212,285)
assert cam.job is None
press('ABC')
press('type:T')
press('123')
press('type:1')
assert ap.editor.name=='T1'
press('清空')
press('拼音')
for ch in 'ZHANG':press('type:'+ch)
press('save')
assert ap.editor and ap.editor.notice and not ap.db.entries
press('pick:张')
for ch in 'MING':press('type:'+ch)
press('pick:明')
press('save')
assert ap.job.name=='张明'
assert scan()[:2]==('入库成功','张明')
assert ap.job.action=='match'
# The success card must remain present on both immediate next frames.
for ts in (300000000,400000000):
    j=ap.job
    _,box,hint,v=cam.run(j,ts,makepic(blank),None)
    j.samples.append((ts,box,v))
    assert ap.face_result(j,ts,box,hint,time.monotonic())[:2]==('入库成功','张明')
shown=[]
ap.show=shown.append
ap.render_face(j,ts,(None,None,'请单人体验',None),time.monotonic(),[])
assert ap.receipt and not ap.recent and shown[-1].size==(480,320)
assert ap.face_result(j,ts,None,'请单人体验',time.monotonic())[1]=='请单人体验'
j.samples.clear()
assert scan()[:2]==('欢迎回来','张明')
tap(212,285)
ap.editor.name='张明'
press('save')
assert ap.editor and ap.editor.notice
press('清空')
press('pick:团团')
press('save')
assert scan()[:2]==('已经入库','张明')
assert len(ap.db.entries)==1
tap(380,284)
assert ap.editor.visible==(1,)
tap(400,75)
assert len(ap.db.entries)==1
tap(38,26)
assert ap.job.action=='match' and not ap.db.path.exists()
vec=ap.db.entries[1].feature
tap(212,285)
assert not ap.editor.save
press('persist')
assert ap.editor.save
ap.editor.name='张明'
press('save')
assert ap.job.save
assert scan()[:2]==('已长期保存','张明')
assert not np.any(vec) and ap.db.entries[1].saved
path=ap.db.path
assert path.stat().st_mode&0o777==0o600 and ap.db.keyfile.stat().st_mode&0o777==0o600
assert '张明'.encode() not in path.read_bytes()
saved=path.read_bytes()
eye=np.eye(128,dtype=np.float32)
assert ap.db.match([eye[1]]*3,'短期')==('added',2)
assert path.read_bytes()==saved
# Check in a new interpreter with its own isolated test directory.
subprocess.run([sys.executable,'-B','-c',
    'from engines import Guests;import sys;g=Guests(sys.argv[1]);'
    'assert len(g.entries)==1 and g.entries[1].saved and g.entries[1].name=="张明"',
    vault.name],check=True)
tap(390,280)
assert ap.editor.visible==(2,1)
tap(380,288)
assert len(ap.db.entries)==2
tap(380,288)
assert len(ap.db.entries)==1 and ap.db.entries[1].saved
tap(40,20)
ap.db.purge(True)
ap.db=Guests(vault.name)
assert len(ap.db.entries)==1 and ap.db.entries[1].saved
ap.start_face()
assert scan()[:2]==('欢迎回来','张明')
# With the same fixture farther away, enroll still asks for a closer face.
small=np.zeros_like(blank)
small[146:302,177:367]=cv.resize(blank,(190,156))
grey=cv.cvtColor(cv.cvtColor(small,cv.COLOR_BGR2GRAY),cv.COLOR_GRAY2BGR)
_,box,hint,v=cam.run(ap.job,1,makepic(grey),None)
assert v is not None,hint
assert ap.db.match([v]*3)==('known',1)
print('PASS smaller grayscale fixture, width',box[2])
tap(383,281)
tap(388,78)
tap(388,78)
assert not ap.db.entries and not path.exists()
tap(45,23)
assert ap.job.action=='preview'
tap(212,285)
assert not ap.editor.save
press('save')
assert ap.job.name.startswith('团子')
tap(204,284)
assert ap.job.action=='preview' and not ap.db.entries
tap(212,285)
press('pick:团团')
press('persist')
press('save')
assert scan()[:2]==('入库成功','团团')
assert ap.db.entries[2].saved and len(Guests(vault.name).entries)==1
path.write_bytes(b'bad data')
g=Guests(vault.name)
assert g.unavailable and g.match([eye[2]]*3,'长期',True)==('storage',None)
assert not g.entries and path.read_bytes()==b'bad data'
assert g.match([eye[1]]*3,'临时')==('added',1)
g.entries[1].end=0
g.purge()
assert not g.entries
cam.face.close()
vault.cleanup()
print('PASS fresh enrollment, immediate next frames, greeting, roster, temporary clear, promotion, encrypted restart, deletion, corrupt vault handling')
