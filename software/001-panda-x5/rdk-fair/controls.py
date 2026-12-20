"""Touchless exhibition navigation, using fresh TROS gestures and hand landmarks."""
from collections import deque

PAGES=5
COMMANDS={12:'上一项',13:'下一项',5:'回首页',3:'进入应用'}
HOLD={12:.90,13:.90,5:1.25,3:.90}

def destination(mode,selected,code):
    """Return the new page and highlighted card, in the visible row order."""
    if code in (12,13):
        index=((selected if mode==-1 else mode)+(1 if code==13 else -1))%PAGES
        return (-1 if mode==-1 else index),index
    if code==3 and mode==-1:return selected,selected
    if code==5 and mode>=0:return -1,mode
    return mode,selected

def thumb_direction(xs,ys,span,code):
    """Unmirrored camera. Image +x is the presenter's left, for either hand."""
    dx,dy=xs[4]-xs[2],ys[4]-ys[2]
    side=1 if dx>0 else -1
    inferred=12 if side>0 else 13
    if span<=0 or code not in (0,inferred):return False
    # A sideways thumb must extend beyond the other fingers, not across
    # them. Reject thumbs-up, folded thumbs, and ambiguous diagonals.
    ahead=min(side*(xs[4]-x) for x in xs[5:])
    reach=side*(xs[4]-sum(xs[i] for i in (5,9,13,17))/4)
    if abs(dx)<max(.16*span,.85*abs(dy)) or reach<.34*span or ahead<.06*span:
        return False
    folded=sum(ys[i]-ys[i-2]>.025*span for i in (8,12,16,20))
    if folded<2:return False
    if not code:
        # The TROS classifier can return 0 for a clear back-of-hand
        # thumb. Only allow this fallback for an unambiguous closed fist.
        if (folded<3 or abs(dx)<max(.29*span,1.65*abs(dy))
                or reach<.58*span or ahead<.22*span
                or min(side*(xs[i]-xs[i-1]) for i in (3,4))<.075*span
                or ys[0]-ys[9]<.31*span):return False
    return inferred

def candidate(msg,offset,w,h):
    """None is release, False is uncertain, a tuple is a single valid hand."""
    if msg is None:return False
    selected=[]
    occupied=False
    for t in msg.targets:
        codes={int(a.value) for a in t.attributes if a.type=='gesture'}
        hand=next((p for p in t.points if p.type=='hand_kps'),None)
        if hand is None:
            if codes.intersection(COMMANDS) or any(r.type=='hand' for r in getattr(t,'rois',())):
                return False
            continue
        if len(hand.point)!=21 or len(codes)>1:return False
        xs=[v.x-offset[0] for v in hand.point]
        ys=[v.y-offset[1] for v in hand.point]
        if not all(0<=x<w for x in xs) or not all(0<=y<h for y in ys):return False
        cx,cy=sum(xs)/21,sum(ys)/21
        span=max(max(xs)-min(xs),max(ys)-min(ys))
        code=next(iter(codes),None)
        # A resting hand can remain on the table, well inside the frame.
        # Look for a lowered palm AND fingers; a missing label alone is
        # never evidence of release. Leave a margin around a raised thumb.
        if (code not in COMMANDS and span>0 and ys[0]-ys[9]<.16*span
                and ys[0]-min(ys[i] for i in (8,12,16,20))<.45*span
                and min(xs[5:])-.14*span<xs[4]<max(xs[5:])+.14*span):
            continue
        if not (.10*w<cx<.90*w and .10*h<cy<.90*h and span>=.105*min(w,h)):
            if code in COMMANDS:return False
            if span>=.08*min(w,h) and .06*w<cx<.94*w and .06*h<cy<.94*h:
                occupied=True
            continue
        if code in (2,11):continue  # sustained thumbs-up or OK can rearm
        occupied=True
        if code in (0,12,13):
            direction=thumb_direction(xs,ys,span,code)
            if not direction and code:return False
            code=direction
        if code in COMMANDS:selected.append((t.track_id,code))
    if len(selected)>1:return False
    if selected:return selected[0]
    return False if occupied else None

class GestureGate:
    """Debounce the preview separately from voting to navigate or rearm."""
    def __init__(self):
        self.last=-1.
        self.blocked=0.
        self.locked=False
        self.toast=0.
        self.release_reset()
        self.clear()

    def release_reset(self):
        self.released=None
        self.empty=0

    def clear(self):
        self.current=None
        self.since=self.hit=self.elapsed=0.
        self.count=self.streak=0
        self.visible=False
        self.votes=deque(maxlen=5)

    def cancel(self,t):
        self.clear()
        self.release_reset()
        self.blocked=max(self.blocked,t+.75)

    def feedback(self,t):
        if self.locked and t<self.toast:return '请放下手再操作',1.
        if not self.visible or t-self.hit>.55:return None
        code=self.current[1]
        return COMMANDS[code],min(.98,self.elapsed/HOLD[code])

    def feed(self,event,t,home=False):
        if event is None:return
        when,key=event
        if when<=self.last:return
        gap=when-self.last
        self.last=when
        fresh=0<=t-when<=.40
        if gap>.38 or not fresh:
            self.clear()
            self.release_reset()
            if not fresh:return
        if self.locked:
            if key is not None:
                self.release_reset()
                return
            if self.released is None:self.released=when
            self.empty+=1
            if self.empty>=4 and when-self.released>=.75:
                self.locked=False
                self.release_reset()
            return
        if when<self.blocked:return
        if key and key[1]==(5 if home else 3):key=False
        if self.current and key!=self.current:
            # Hold the label briefly without charging the progress bar.
            # A new track never inherits the previous hand's hold time.
            same_track=not key or key[0]==self.current[0]
            self.votes.append(False)
            self.streak=0
            if (self.visible and same_track and when-self.hit<=.32
                    and self.votes.count(False)<=1):return
            self.clear()
        if not key:return
        if self.current and when-self.hit>.45:self.clear()
        if not self.current:
            self.current=key
            self.since=when
        elif self.streak:
            self.elapsed+=min(.23,when-self.hit)
        self.hit=when
        self.count+=1
        self.streak+=1
        self.votes.append(True)
        if self.streak>=3 and when-self.since>=.17:self.visible=True
        code=key[1]
        if (not self.visible or self.count<5 or self.streak<2
                or sum(self.votes)<4 or self.elapsed<HOLD[code]):return
        self.clear()
        self.locked=True
        self.release_reset()
        self.blocked=t+1.45
        self.toast=t+1.10
        return code
