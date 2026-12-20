"""Deterministic gesture and X5 telemetry checks. No live frames or touch injection."""
from types import SimpleNamespace as NS
from collections import deque
from controls import GestureGate, candidate, destination
from metrics import Monitor,usage
from app import App
from engines import Guests
import ui

def hand(key,gesture,size=74,cx=250):
    pts=[NS(x=cx+(i%5)*size/4,y=180+(i//5)*size/4) for i in range(21)]
    if gesture in (12,13):
        # Upright closed fist, thumb extending on either side of the image.
        xy=[(0,0),(.15,-.33),(.28,-.51),(.51,-.59),(.74,-.59)]
        for x in (.13,0,-.13,-.26):
            xy.extend([(x,-.60),(x,-.84),(x,-.69),(x,-.46)])
        pts=[NS(x=cx+(1 if gesture==12 else -1)*x*size,y=235+y*size) for x,y in xy]
    return NS(track_id=key,points=[NS(type='hand_kps',point=pts)],
              attributes=[NS(type='gesture',value=gesture)])

def frame(*targets):
    return candidate(NS(targets=targets),(0,0),544,448)

left,right,palm=[frame(hand(1,v)) for v in (12,13,5)]
assert (left,right,palm)==((1,12),(1,13),(1,5))
victory=frame(hand(1,3))
assert victory==(1,3) and frame(hand(1,11)) is None
assert frame(hand(1,3),hand(2,13)) is False
assert frame(hand(1,13,18)) is False and frame(hand(1,5,55,475)) is False
assert frame(hand(1,12),hand(2,13)) is False
assert candidate(None,None,0,0) is False
assert frame() is None and frame(hand(1,0)) is None
unclear=hand(1,0)
unclear.points[0].point[0].y=265
assert frame(unclear) is False
for code in (12,13):
    target=hand(9,code)
    target.attributes[0].value=25-code
    assert frame(target) is False
    target.attributes[0].value=0
    assert frame(target)==(9,code)
    target.attributes=[]
    assert frame(target) is False
    target.attributes=[NS(type='gesture',value=code)]
    pts=target.points[0].point
    pts[4].x=pts[2].x
    pts[4].y=pts[2].y-50
    assert frame(target) is False
    target=hand(9,code)
    for i in (8,12,16,20):target.points[0].point[i].y=155
    assert frame(target) is False
# A single false direction cannot light the label. Intermittent losses
# and changes of track cannot make a held gesture fire again.
def replay(keys,step=.133):
    gate=GestureGate()
    previews=[]
    fired=[]
    for i,key in enumerate(keys):
        t=5+i*step
        event=t,key
        cmd=gate.feed(event,t+.03)
        if cmd:fired.append(cmd)
        assert gate.feed(event,t+.04) is None
        previews.append(gate.feedback(t+.04))
    return fired,previews

for first,other in ((left,right),(right,left)):
    for step in (.067,.133,.2):
        for noise in ([first,other],[first,False],[first,None],[first,first,other]):
            out,labels=replay(noise*20,step)
            assert not out and not any(labels)
        out,labels=replay([first]*5+[other]+[first]*24,step)
        assert out==[first[1]]
        assert labels[4] and labels[4]==labels[5]==labels[6]
        assert all(not label or label[0] not in ('上一项','下一项') or label[0]==labels[4][0] for label in labels)
        assert replay([first]*30+[False]*24+[(23,first[1])]*20,step)[0]==[first[1]]
        assert replay([first]*30+[None]*int(.66/step)+[first]*25,step)[0]==[first[1]]
        assert replay([first]*30+[None]*16+[other]*26,step)[0]==[first[1],other[1]]
        assert not replay([first]*4+[None]*10+[first]*4,step)[0]
assert replay([right]*7+[left]*16)[0]==[12]
assert replay([right]*7+[False,None]*16+[left]*16)[0]==[12]
assert replay([right]*30+[None]*2+[False]*3+[None]*3+[right]*18)[0]==[13]
assert replay([right]*30+[(1,12)]*35)[0]==[13]
print('PASS thumb direction, mirrored hands, neutral vs missing, 5/7.5/15 Hz, noisy labels, no repeat, rearm')

assert destination(-1,0,13)==(-1,1) and destination(-1,0,12)==(-1,4)
assert destination(0,0,12)==(4,4) and destination(4,4,13)==(0,0)
for m in range(5):
    assert destination(m,m,5)==(-1,m)
    assert destination(-1,m,3)==(m,m)
    assert destination(m,m,3)==(m,m)
assert abs(usage((100,50),(200,130))-20)<1e-6

class MockCamera:
    result=hand_event=None
    def select(self,j):
        self.job=j
        self.hand_event=None
    def navigation(self,value,turn):self.active=value

a=App.__new__(App)
a.cam=MockCamera()
a.db=Guests()
a.gate=GestureGate()
a.stats=Monitor()
a.feedback=a.press=a.hold=a.measured=None
a.gestures=True
a.title_taps=deque(maxlen=3)
a.switch_depth=lambda:None
a.show=a.present=lambda im:None
a.auto=False
a.turn=0
a.lasttap=0
a.selected=0
a.goto(-1)
clock=a.gate.blocked+1

def send(key,frames,step=.14,age=.05):
    global clock
    jumps=0
    for _ in range(frames):
        clock+=step
        a.cam.hand_event=(clock,key)
        active=a.mode
        a.controls(clock+age)
        jumps+=a.mode!=active
    return jumps

assert send(left,5)==0
assert send(None,2)==0
assert send(palm,6)==0
assert send(right,12,age=.5)==0
assert send(right,10,step=.51)==0
assert sum(send((i%2,13),1) for i in range(18))==0
assert send(False,3)==0
assert send(right,30)==0 and a.mode==-1 and a.selected==1 and a.job is None
assert send(victory,14)==0 and a.selected==1
send(None,9)
assert send(left,15)==0 and a.selected==0
send(None,9)
assert send(palm,13)==0 and a.mode==-1 and a.selected==0
assert send(victory,4)==0 and a.mode==-1
send(None,9)
assert send(victory,24)==1 and a.mode==0
assert send(left,14)==0 and send(False,8)==0 and send(left,12)==0
assert send(None,9)==0
for mode in (1,2,3,4,0):
    assert send(right,11)==1 and a.mode==mode
    send(None,8)
assert send(left,12)==1 and a.mode==4
send(None,9)
assert send(palm,18)==1 and a.mode==-1 and a.selected==4
send(None,9)
for i in range(5):
    assert send(right,13)==0 and a.mode==-1 and a.selected==i
    send(None,9)
    assert send(victory,12)==1 and a.mode==i
    send(None,9)
    assert send(victory,16)==0 and a.mode==i
    assert send(palm,15)==1 and a.mode==-1 and a.selected==i
    send(None,9)
assert not a.db.entries
assert send(left,14)==0 and a.selected==3
send(None,9)
a.lasttap=0
a.tap(NS(x=394,y=122))
assert a.mode==2 and a.selected==2
assert send(victory,14)==0 and a.mode==2
send(None,8)
a.goto(1,True)
assert send(left,11)==1 and a.mode==0 and not a.auto
send(None,9)
a.panel(True)
assert send(right,15)==0 and a.dashboard
a.gestures=False
a.panel(False)
assert send(right,15)==0 and not a.cam.active
a.gestures=True
for x,m in ((100,3),(239,3),(240,4),(400,4)):
    a.goto(-1)
    a.lasttap=0
    a.tap(NS(x=x,y=248))
    assert a.mode==m
a.lasttap=0
a.tap(NS(x=420,y=24))
assert a.mode==0
a.goto(4)
a.open_roster()
assert send(right,13)==0 and not a.cam.active
a.start_face()
a.edit_name()
assert send(right,13)==0 and not a.cam.active
a.start_face('样例',save=True)
deadline=a.job.until
a.job.samples.append('old orientation')
a.face_tap(34)
assert a.job.until==deadline and a.job.save and not a.job.samples
assert send(palm,15)==0 and not a.cam.active and not a.db.entries
a.goto(-2)
assert send(left,15)==0 and a.mode==-2
assert ui.dashboard(a.stats,True).size==(480,320)
print('PASS select, V to launch, remember on return, touch override, five modes, wrap, hold, release, cooldown, stale/gapped frames, auto, editor, enroll, exit, stats')
