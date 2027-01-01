"""Original local, non-musical sound accents driven by rendered geometry.
No downloaded samples, no music generation and no replacement of the established score."""
import array, hashlib, math, random, sys, wave, os
import autopilot as ap
from . import intelligence as v2
RATE=48000

def plan(shots):
    cues=[];t=0
    for i,s in enumerate(shots):
        dur=s['frames']/24;scene=s.get('scene',{})
        def add(kind,at,length,gain):
            length=min(length,dur-at)
            if length>=.06:cues.append(dict(kind=kind,start=round((t+at)*RATE),samples=round(length*RATE),gain=gain,shot=i+1))
        if scene:
            props=scene['objects'];actors=scene['actors']
            if scene['world']=='water' or any(o['kind']=='waterfall' or o['kind']=='pipe' and o['motion']=='flow' for o in props):
                add('water',0,min(dur,2.4),.017)
            elif scene['world'] in ('outdoor','desert','snow','sunset') and any(o['motion'] in ('sway','flow') for o in props):
                add('breeze',.10,min(dur-.1,1.8),.010)
            if any(a['pose']=='walk' for a in actors):
                for at in (.3,.75,1.22,1.72):
                    if at<dur-.13:add('step',at,.16,.04)
            if any(o['kind'] in ('door','window','box_gift') and o['motion']=='open' for o in props):
                add('latch',min(.7,dur*.3),.32,.026)
            if any(o['kind'] in ('book','envelope') and o['motion'] in ('open','sway','slide') for o in props):
                add('paper',min(.45,dur*.3),.30,.019)
            if any(o['kind'] in ('ball','box','basket') and o['motion']=='bounce' for o in props):
                add('tap',min(.84,dur*.36),.19,.035)
        t+=dur
    return cues

def samples(cue):
    # Filtered seeded noise, no pitch or melody. Short shaped impulses and texture only.
    rnd=random.Random(int(hashlib.sha256(repr(sorted(cue.items())).encode()).hexdigest()[:16],16))
    n=cue['samples'];kind=cue['kind'];low=0.;prev=0.
    for i in range(n):
        white=rnd.uniform(-1,1);low+=({'step':.035,'tap':.055,'latch':.13,'paper':.35,'water':.09,'breeze':.013}[kind])*(white-low)
        u=i/max(1,n-1);edge=min(1,u*13,(1-u)*8)
        if kind in ('step','tap','latch'):signal=(low*1.8+(white-prev)*.1)*math.exp(-4*u)
        elif kind=='paper':signal=(white-low)*.55*(.45+.55*abs(math.sin(i*.0017)))
        elif kind=='water':signal=low*1.8+(white-low)*.18
        else:signal=low*2.6
        prev=white
        yield int(signal*edge*cue['gain']*32767)

def apply(obj,work):
    cues=plan(obj['shots'])
    if not cues:return obj
    src=ap.film.project_path(obj['audio'])
    dest=work/'soundtrack-v3.wav';tmp=work/'soundtrack-v3.tmp.wav'
    from .engine import plain
    plain(dest);plain(tmp)
    if dest.exists() or tmp.exists():raise ValueError('New Foley work folder is not empty.')
    with wave.open(str(src),'rb') as w:
        n=w.getnframes()
        if (w.getframerate(),w.getnchannels(),w.getsampwidth())!=(RATE,2,2):raise ValueError('Foley expects the saved 48 kHz stereo soundtrack.')
        if n!=sum(s['frames'] for s in obj['shots'])*2000:raise ValueError('Foley timeline mismatch.')
        pcm=array.array('h',w.readframes(n))
    if sys.byteorder!='little':pcm.byteswap()
    for c in cues:
        if c['start']<0 or c['start']+c['samples']>n:raise ValueError('Foley outside story timing.')
        for j,s in enumerate(samples(c)):
            p=2*(c['start']+j)
            # Quiet effects preserve voice clarity; soft headroom guard.
            for ix in (p,p+1):
                pcm[ix]=max(-30000,min(30000,pcm[ix]+s))
    try:
        if sys.byteorder!='little':pcm.byteswap()
        with wave.open(str(tmp),'wb') as w:
            w.setparams((2,2,RATE,0,'NONE','not compressed'));w.writeframes(pcm.tobytes())
        os.replace(tmp,dest)
    finally:tmp.unlink(missing_ok=True)
    record={'version':1,'origin':'Original procedural non-musical effects','base':ap.relative(src),
            'base_sha256':ap.checksum(src),'mixed_sha256':ap.checksum(dest),'cues':cues}
    ap.save(work/'foley.json',record)
    v2.write('production-last-foley.json',{'effects':len(cues),'kinds':sorted({x['kind'] for x in cues}),'at':__import__('time').time()})
    ap.say('V3 FOLEY |',len(cues),'scene-synced effects | existing voices and score retained')
    return dict(obj,audio=ap.relative(dest))
