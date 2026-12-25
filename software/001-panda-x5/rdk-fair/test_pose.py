"""On-board regression with the installed TROS fixtures only, no live capture."""
from collections import Counter
import os
import threading
import time
import cv2 as cv
import numpy as np
import rclpy

from tros_pose import LIB,BODY,HAND,Pose,encode,REPLY_TIMEOUT
from controls import GestureGate
import ui

def nv12(bgr):
    h,w=bgr.shape[:2]
    z=h*w
    planes=cv.cvtColor(bgr,cv.COLOR_BGR2YUV_I420).reshape(-1)
    nv=planes.copy()
    nv[z::2]=planes[z:z+z//4]
    nv[z+1::2]=planes[z+z//4:]
    return nv.reshape(h*3//2,w)

def main():
    os.environ.update(ROS_LOCALHOST_ONLY='1',ROS_DOMAIN_ID='87')
    cv.setNumThreads(1)
    raw=np.fromfile(LIB/HAND/'config/960x544.nv12',np.uint8).reshape(816,960)
    v=cv.cvtColor(raw,cv.COLOR_YUV2BGR_NV12)
    one_hand=nv12(cv.resize(v[:,:660],(544,448)))
    v=nv12(cv.resize(v[:,120:780],(544,448)))
    group=nv12(cv.resize(cv.imread(str(LIB/BODY/'config/person_body.jpg')),(544,448)))
    blank=nv12(np.zeros((448,544,3),np.uint8))
    for turn in range(4):
        msg,(x,y)=encode(v,1234567890,7,turn)
        buf=np.frombuffer(msg.data,np.uint8).reshape(816,960)
        assert msg.header.stamp.sec==1 and msg.header.stamp.nanosec==234567890
        expected=np.rot90(v[:448],-turn)
        h,w=expected.shape
        assert np.array_equal(buf[y:y+h,x:x+w],expected)
        assert np.array_equal(buf[544+y//2:544+(y+h)//2,x:x+w].reshape(h//2,w//2,2),
                              np.rot90(v[448:].reshape(224,272,2),-turn))
    rclpy.init()
    node=rclpy.create_node('test_fair_pose')
    det=Pose(node)
    spin=threading.Thread(target=rclpy.spin,args=(node,),daemon=True)
    spin.start()
    try:
        for case,pic in [('victory',v),('empty',blank),('group',group)]:
            hits=Counter()
            gate=GestureGate()
            commands=[]
            times=[]
            end=time.monotonic()+8
            while time.monotonic()<end and len(times)<(22 if case=='victory' else 12):
                t=time.monotonic()
                rgb,out=det.run(pic,time.time_ns())
                command=gate.feed((t,det.intent),time.monotonic(),home=True)
                if command:commands.append(command)
                if det.fresh:
                    times.append(1000*(time.monotonic()-t))
                    hits[out[:3]]+=1
                    for view in (0,8):
                        assert ui.live(2,view,False,rgb,out).size==(480,320)
                time.sleep(max(0,1/15-(time.monotonic()-t)))
            print('fixture',case,hits,'median ms',round(float(np.median(times))) if times else None,flush=True)
            assert len(times)>=10
            if case=='victory':
                assert sum(n for (b,h,s),n in hits.items() if b and h and s=='胜利 V')>=5
                # This crop contains two simultaneous V gestures.
                assert not commands
            elif case=='empty':assert set(hits)=={(0,0,'请站入画面')}
            else:
                assert any(b>=2 for b,h,s in hits)
                assert not any(s in ('捏合拖动','逆时针画圈','顺时针画圈') for b,h,s in hits)
        gate=GestureGate()
        commands=[]
        for _ in range(24):
            t=time.monotonic()
            det.run(one_hand,time.time_ns(),render=False)
            command=gate.feed((t,det.intent),time.monotonic(),home=True)
            if command:commands.append(command)
            time.sleep(max(0,.133-time.monotonic()+t))
        print('fixture single V menu actions',commands,flush=True)
        assert commands==[3]
    finally:
        det.close()
        rclpy.shutdown()
        spin.join(1)
        node.destroy_node()
    print('PASS 4 rotations, official pose, hands, V, no stale skeleton, group, zoom and shutdown')

def test_thumbs():
    """Exercise hand landmarks and gestures on official hand crops, no camera."""
    from ai_msgs.msg import PerceptionTargets,Target,Roi
    from sensor_msgs.msg import RegionOfInterest
    from tros_pose import GESTURE,Skeleton
    from controls import candidate
    # Crops have no body. Supply their bounding boxes on the isolated
    # test topic, then use the normal X5 hand and classification nodes.
    rclpy.init()
    node=rclpy.create_node('test_thumb_direction')
    det=Pose(node)
    body=node.create_publisher(PerceptionTargets,det.ns+'/body',4)
    thread=threading.Thread(target=rclpy.spin,args=(node,),daemon=True)
    thread.start()
    try:
        det.spawn(HAND,'hand','body',[])
        det.spawn(GESTURE,'static','hand',['is_dynamic_gesture:=false','time_interval_sec:=0.2'])
        end=time.monotonic()+6
        while not (det.pub.get_subscription_count() and body.get_subscription_count()):
            assert time.monotonic()<end, 'hand model not ready'
            time.sleep(.1)
        time.sleep(.75)
        seq=0
        for i,(side,flip,expected) in enumerate([('left',False,13),('right',False,12),
                                                  ('left',True,12),('right',True,13)]):
            path=LIB/'gesture_control/images'/('image-thumb'+side+'.jpeg')
            crop=cv.resize(cv.imread(str(path)),(164,164))
            bgr=np.full((448,544,3),184,np.uint8)
            bgr[144:308,190:354]=crop[:,::-1] if flip else crop
            mat=nv12(bgr)
            gate=GestureGate()
            panel=Skeleton()
            fired=[]
            labels=Counter()
            for _ in range(22):
                t=time.monotonic()
                seq+=1
                stamp=time.time_ns()
                image,(x,y)=encode(mat,stamp,seq,0)
                rect=RegionOfInterest(x_offset=x+190,y_offset=y+144,width=164,height=164)
                hand=Target(track_id=i+2,type='person',rois=[Roi(type='hand',confidence=.96,rect=rect)])
                with det.cv:
                    det.wanted=(stamp,image.header.frame_id)
                    det.output.clear()
                det.pub.publish(image)
                body.publish(PerceptionTargets(header=image.header,targets=[hand]))
                with det.cv:
                    det.cv.wait_for(lambda:'static' in det.output,timeout=REPLY_TIMEOUT)
                    out=det.output.get('static')
                    det.wanted=None
                key=candidate(out,(x,y),544,448)
                cmd=gate.feed((t,key),time.monotonic())
                if cmd:fired.append(cmd)
                if out is not None:
                    _,info=panel.draw(bgr.copy(),(x,y),stamp,out,None)
                    labels[info[2]]+=1
                time.sleep(max(0,.10-time.monotonic()+t))
            print('fixture thumb',side,'mirror',flip,'actions',fired,'panel',labels,flush=True)
            assert fired==[expected]
            assert labels['拇指向左' if expected==12 else '拇指向右']>=5
            assert not labels['拇指向右' if expected==12 else '拇指向左']
    finally:
        det.close()
        rclpy.shutdown()
        thread.join(1)
        node.destroy_node()
    print('PASS left/right, palm/back, mirrored crops, single firing, detail labels')

if __name__=='__main__':
    main()
    test_thumbs()
