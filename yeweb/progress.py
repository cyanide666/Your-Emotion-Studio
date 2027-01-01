"""Local render telemetry. Cached frames never inflate the measured speed."""
from collections import deque
import math,re,time

class Meter:
    def __init__(self,clock=time.monotonic):
        self.clock=clock
        self.reset()
    def reset(self):
        self.started=None
        self.last=None
        self.total=0
        self.frame=0
        self.cached=0
        self.shots=0
        self.shot=0
        self.first=0
        self.end=0
        self.new=0
        self.anchor=None
        self.rates=deque(maxlen=8)
        self.stage='idle'
    def feed(self,line):
        t=self.clock()
        if m:=re.fullmatch(r'RENDER \| \d+x\d+ \| (\d+) frames \| (\d+) shots',line):
            self.reset();self.started=self.last=t
            self.total=int(m[1]);self.shots=int(m[2]);self.stage='rendering'
        elif m:=re.fullmatch(r'Shot (\d+)/(\d+) \| [^|]+ \| frames (\d+)-(\d+)',line):
            self.shot=int(m[1]);self.shots=int(m[2]);self.first=int(m[3])-1;self.end=int(m[4])
            self.frame=max(self.frame,self.first);self.anchor=None;self.last=t
            if self.total:self.stage='rendering'
        elif line=='REUSED' and self.stage=='rendering':
            self.cached+=max(0,self.end-max(self.first,self.frame));self.frame=max(self.frame,self.end)
            self.anchor=None;self.last=t
        elif m:=re.fullmatch(r'Frame +(\d+)',line):
            v=int(m[1])
            if self.stage=='rendering' and self.first<v<=self.end and v>self.frame:
                self.new+=v-max(self.first,self.frame)
                if self.anchor and t>self.anchor[0] and v>self.anchor[1]:
                    dt=t-self.anchor[0]
                    # Weighted by sample length; short/noisy samples are not extrapolated.
                    if dt>=.1:self.rates.append((v-self.anchor[1],dt))
                self.anchor=(t,v);self.frame=v;self.last=t
        elif line.startswith('RAM WAIT |'):
            if self.total:self.stage='paused';self.anchor=None;self.last=t
        elif line.startswith('PC AUTO |'):
            if self.total:self.stage='rendering';self.anchor=None;self.last=t
        elif line.startswith('SHOT VERIFIED |'):
            self.frame=max(self.frame,self.end);self.anchor=None;self.last=t
        elif line.startswith(('FINALIZING VIDEO','Checking previously joined MP4')):
            self.frame=self.total;self.stage='finalizing';self.last=t
        elif line.startswith('FULL HD VERIFIED'):
            self.frame=self.total;self.stage='complete';self.last=t
        elif line.startswith(('STORAGE PAUSE','STOPPED |','PAUSED |')):
            if self.stage in ('rendering','finalizing'):self.stage='paused';self.last=t
        elif line.startswith(('STORY TYPE','Next story')):
            self.reset()
    def snapshot(self,running,expected=0):
        t=self.clock()
        total=self.total or expected
        stage=self.stage
        if not running and stage in ('rendering','finalizing'):stage='paused'
        elapsed=max(0,(self.last if stage in ('complete','paused') and self.last is not None else t)-self.started) if self.started is not None else None
        frames=sum(n for n,_ in self.rates);secs=sum(s for _,s in self.rates)
        speed=frames/secs if secs>=.8 and frames>=3 else None
        quiet=max(0,t-self.last) if self.last is not None else None
        stale=(stage=='rendering' and quiet is not None and quiet>max(30,36/max(speed or 1, .1)))
        eta=math.ceil(max(0,total-self.frame)/speed) if stage=='rendering' and speed and not stale and self.frame<total else None
        return dict(stage='stalled' if stale else stage,frame=min(total,self.frame) if total else self.frame,
                    total=total,cached=self.cached,shot=self.shot,shots=self.shots,new=self.new,
                    fps=round(speed,2) if speed and stage=='rendering' and not stale else None,
                    eta_seconds=eta,elapsed_seconds=int(elapsed) if elapsed is not None else None,
                    last_update_seconds=int(quiet) if quiet is not None else None)
