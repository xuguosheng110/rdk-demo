import numpy as np, cv2 as cv,time
from engines import Face,Guests,Yolo,ROOT
cv.setNumThreads(1)
pic=cv.imread('/opt/tros/humble/share/face_landmarks_detection/config/image.png')
face=Face()
row,hint=face.find(pic)
assert row is not None,hint
v=face.infer(pic,row);w=face.infer(pic.copy(),row)
assert v.shape==(128,) and np.isclose(v@w,1,atol=1e-4)
assert face.find(np.zeros_like(pic))[0] is None
db=Guests()
assert db.match([v,w,v],'团团')==('added',1)
assert db.match([v,v,w],'圆圆')==('exists',1)
assert db.match([v,v,w])==('known',1)
assert db.match([-v,-w,-v])==('unknown',None)
assert db.match([-v,-w,-v],'团团')==('invalid',None)
assert db.match([v,-w,v])==('unstable',None)
vec=db.entries[1].feature
db.entries[1].end=0
db.purge()
assert not np.any(vec)
eye=np.eye(128,dtype=np.float32)
for i in range(12):assert db.match([eye[i]]*3,str(i))==('added',i+2)
assert db.match([eye[12]]*3,'满')==('full',None)
db.purge(True)
assert len(db.entries)==0
print("PASS sample only: face detector, 128-dimensional X5 BPU template, add, duplicate, match, reject, erase",flush=True)
face.close()
pic=cv.resize(cv.imread(str(ROOT/'03_instance_segmentation_sample/02_ultralytics_yolo11_seg/bus.jpg')),(320,426))
nets={}
for i in [1,3]:
 nets[i]=Yolo(i)
 for photo in (np.zeros((448,544,3),np.uint8),pic):
  tm=time.monotonic();im,labels=nets[i].run(photo)
  assert im.shape==photo.shape
  assert bool(labels)==(photo is pic)
  print('PASS mode',i,len(labels),'targets',round(1000*(time.monotonic()-tm)),'ms',flush=True)
