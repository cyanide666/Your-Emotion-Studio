"""Use the existing Kokoro environment in a separate process. No installs and no cloud TTS."""
from pathlib import Path
import sys, wave, subprocess as sp, math, os, shutil, json, hashlib, uuid, array
from datetime import datetime

CAST = {
    'narrator':     ('Michael', 'am_michael', 'en-us', .86),
    'adult_man':    ('Puck', 'am_puck', 'en-us', .90),
    'adult_woman':  ('Bella', 'af_bella', 'en-us', .90),
    'elderly_man':  ('Santa', 'am_santa', 'en-us', .85),
    'elderly_woman':('Isabella', 'bf_isabella', 'en-gb', .86)
}
HOME=Path(__file__).resolve().parent
def say(*args): print(*args,flush=True)
def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def save(path,obj):path.write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding='utf-8')
def config():
    paths=[Path(os.environ.get(key,str(HOME/'assets'/'voices'/'kokoro'/filename))).resolve()
           for key,filename in [('YE_MODEL','kokoro-v1.0.onnx'),('YE_VOICES','voices-v1.0.bin')]]
    for p in paths:
        if not p.is_file():raise RuntimeError('Missing Kokoro asset: '+str(p)+'. Run Setup-Your-Emotion.cmd.')
    return tuple(paths)
def env():
    d=HOME/'work'/'voice-temp'
    d.mkdir(exist_ok=True,parents=True)
    e=os.environ.copy()
    e.update(TMP=str(d),TEMP=str(d),TMPDIR=str(d),PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1')
    for k in ('PYTHONHOME','PYTHONPATH','VIRTUAL_ENV'):e.pop(k,None)
    return e
def runtime():
    candidates=[os.environ.get('YE_PYTHON'),HOME/'.venv'/'Scripts'/'python.exe',sys.executable]
    for p in candidates:
        if p and Path(p).is_file():
            test=sp.run([str(p),'-B','-c','import importlib.util as u,sys;sys.exit(0 if u.find_spec("kokoro_onnx") else 1)'],
                        env=env(),cwd=HOME,capture_output=True,timeout=30)
            if test.returncode==0:return str(p)
    raise RuntimeError('Kokoro is missing. Run Setup-Your-Emotion.cmd or set YE_PYTHON to a compatible local Python environment.')
def rhubarb():
    if os.environ.get('YE_RHUBARB'):
        p=Path(os.environ['YE_RHUBARB'])
        if not p.is_file():raise RuntimeError('YE_RHUBARB does not point to an executable.')
        return p
    for base in (HOME,):
        for p in (base/'tools'/'rhubarb').rglob('rhubarb.exe'):
            return p
    path=shutil.which('rhubarb')
    return Path(path) if path else None
def speaker(beat):
    role=beat.get('speaker','narrator')
    if role not in CAST:raise ValueError(f'Unknown voice role {role!r}. No fallback used.')
    return role
def check_wave(p):
    with wave.open(str(p),'rb') as w:
        a=w.getframerate()
        if w.getnchannels()!=1 or w.getsampwidth()!=2 or not 8000<=a<=96000: raise ValueError('Invalid voice audio format.')
        n=w.getnframes()
        samples=array.array('h',w.readframes(n))
        if n!=len(samples) or not .1<n/a<30 or max(map(abs,samples))<50:raise ValueError(f'Empty or invalid voice audio: {p.name}')
        return n/a
def fingerprint(p):
    s=p.stat()
    return [str(p.resolve()),s.st_size,s.st_mtime_ns]
def prepare(folder,script):
    model,bank=config()
    cache=HOME/'work'/'kokoro-cache'
    cache.mkdir(exist_ok=True,parents=True)
    records=[]
    for i,line in enumerate(script['lines']):
        role=speaker(line)
        name,voice,lang,speed=CAST[role]
        record={'role':role,'name':name,'voice':voice,'lang':lang,'speed':speed,'text':line['text']}
        fp=json.dumps([record,fingerprint(model),fingerprint(bank),'v1'],sort_keys=True)
        key=hashlib.sha256(fp.encode()).hexdigest()
        cp=cache/(key+'.wav')
        if cp.exists():
            try:check_wave(cp)
            except (OSError,ValueError,wave.Error,EOFError):cp.unlink(missing_ok=True)
        record['cache']=key
        records.append(record)
    save(folder/'speech.json',{'model':str(model),'bank':str(bank),'lines':records})
    if any(not (cache/(x['cache']+'.wav')).exists() for x in records):
        py=runtime()
        say('Kokoro Python:',py)
        say('Voice assets:',model,bank)
        job=sp.run([py,'-B',str(Path(__file__).resolve()),'--worker',str(folder)],cwd=HOME,env=env())
        if job.returncode:raise RuntimeError('Local Kokoro failed. See the line above. No Windows voice was substituted.')
    for i,r in enumerate(records):
        dst=folder/f'line-{i}.wav'
        shutil.copyfile(cache/(r['cache']+'.wav'),dst)
        duration=check_wave(dst)
        say(f"{i+1:02d} | {r['role']} | {r['name']} | {r['voice']} | {duration:.2f}s")
    return records

def worker(folder):
    from kokoro_onnx import Kokoro
    import numpy as np
    job=read(folder/'speech.json')
    engine=Kokoro(job['model'],job['bank'])
    supported=set(engine.get_voices()) if hasattr(engine,'get_voices') else set(engine.voices.keys())
    missing=sorted({item['voice'] for item in job['lines']} - supported)
    if missing: raise RuntimeError('Missing voices in this bank: '+', '.join(missing))
    for r in job['lines']:
        dest=HOME/'work'/'kokoro-cache'/(r['cache']+'.wav')
        if dest.is_file():continue
        say('Speaking with',r['name'],'...')
        samples,rate=engine.create(r['text'],voice=r['voice'],speed=r['speed'],lang=r['lang'])
        a=np.asarray(samples,dtype=np.float32).ravel()
        if not a.size or not np.isfinite(a).all():raise RuntimeError('Bad samples for '+r['voice'])
        peak=float(np.max(np.abs(a)))
        if peak<.002:raise RuntimeError('Silent voice '+r['voice'])
        a=np.minimum(1,np.maximum(-1,a*min(2.4,.89/peak)))
        samples=(a*32767).astype('<i2')
        temp=dest.with_suffix('.'+uuid.uuid4().hex+'.tmp')
        try:
            with wave.open(str(temp),'wb') as f:
                f.setparams((1,2,int(rate),0,'NONE','PCM'))
                f.writeframes(samples.tobytes())
            check_wave(temp)
            temp.replace(dest)
        finally:temp.unlink(missing_ok=True)
def preview(play=True):
    folder=HOME/'work'/('voices-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:5])
    folder.mkdir(parents=True)
    text=['The whole family had kept one secret.',"Mom, who left this box here?",
          'Open it. We saved it for you.',"I remember those little boots.",'You kept them all this time?']
    script={'lines':[{'speaker':role,'text':words} for role,words in zip(CAST,text)]}
    records=prepare(folder,script)
    hashes=set()
    path=folder/'five-voices.wav'
    with wave.open(str(path),'wb') as out:
        rate=0
        for i,r in enumerate(records):
            with wave.open(str(folder/f'line-{i}.wav'),'rb') as f:
                if i==0:
                    rate=f.getframerate()
                    out.setparams((1,2,rate,0,'NONE','PCM'))
                if f.getframerate()!=rate:raise RuntimeError('Changing sample rate.')
                data=f.readframes(f.getnframes())
                hashes.add(hashlib.sha256(data).hexdigest())
                out.writeframesraw(data+bytes(int(.52*rate)*2))
    if len(hashes)!=5:raise RuntimeError('The same audio was returned twice.')
    say('Lip movement:',rhubarb() or 'speech volume (Rhubarb not found)')
    say('ALL 5 VOICES READY')
    say('AUDIO:',path)
    if play and os.name=='nt':
        try:os.startfile(str(path))
        except OSError:say('Open the audio file above to hear the voices.')
    return path
POSE={'A':(0,0,0),'B':(.20,0,1),'C':(.52,.1,.87),'D':(.97,.1,.72),'E':(.62,.78,.14),
      'F':(.32,1,0),'G':(.155,0,1),'H':(.44,.08,.73),'X':(0,0,0)}
def movement(folder,i,beat,n,pcm):
    if speaker(beat)=='narrator':return []
    app=rhubarb()
    if app:
        txt=folder/f'line-{i}.txt'
        dest=folder/f'line-{i}-cues.json'
        txt.write_text(beat['text'],encoding='utf8')
        try:
            sp.run([str(app),'-f','json','--extendedShapes','GHX','-d',str(txt),'-o',str(dest),
                    str(folder/f'line-{i}.wav')],check=True,cwd=folder,env=env(),capture_output=True,timeout=90)
            cues=read(dest)['mouthCues']
            if not cues or not any(q['value'] not in ['X','A'] for q in cues):raise ValueError('No speech cues')
            poses=[]
            for j in range(n):
                t=(j+.5)/24
                value=next((q['value'] for q in cues if float(q['start'])<=t<float(q['end'])),'X')
                poses.append(POSE[value])
            say('Lip sync |',speaker(beat),'| Rhubarb')
            return poses
        except (KeyError,TypeError,sp.SubprocessError,OSError,ValueError) as exc:
            say('Rhubarb failed on line',i+1,type(exc).__name__)
    say('Lip sync |',speaker(beat),'| approximate from speech volume')
    raw=array.array('h',pcm)
    peaks=[]
    for j in range(n):
        values=raw[j*2000:j*2000+2000]
        peaks.append(math.sqrt(sum(x*x for x in values)/max(1,len(values))))
    ceiling=max(120,sorted(peaks)[int(n*.88)])
    return [(round(min(.85,max(0,x/ceiling-.06)),3),.17,.66) if x>max(45,ceiling*.11) else POSE['X'] for x in peaks]
if __name__=='__main__':
    try:
        if len(sys.argv)==3 and sys.argv[1]=='--worker':worker(Path(sys.argv[2]))
        else:preview('--no-open' not in sys.argv)
    except Exception as e:sys.exit('VOICE CHECK STOPPED: '+str(e))
