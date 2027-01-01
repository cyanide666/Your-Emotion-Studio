"""Opt-in localhost monitor. No generation, network calls, private logs, or schedule changes."""
import base64
import collections
import json
import os
import re
import secrets
import stat
import struct
import subprocess as sp
import threading
import time
from pathlib import Path

SESSION=re.compile('[a-f0-9]{32}')
RENDER=re.compile('[a-f0-9]{20}')
ROLES={'narrator','adult_man','adult_woman','elderly_man','elderly_woman'}
VOICE_NAMES={'Michael','Puck','Bella','Santa','Isabella'}
BMP_BYTES=54+360*640*3

def emit(kind,*values):
    if os.environ.get('YE_LIVE_SESSION'):
        print('LIVE '+kind+' | '+' | '.join(map(str,values)),flush=True)

def script_event(script):
    if not os.environ.get('YE_LIVE_SESSION'):return
    try:
        rows=[{'speaker':x.get('speaker','narrator'),'text':x['text'],'action':x.get('action','')} for x in script['lines']]
        assert 1<=len(rows)<=20
        payload={'title':str(script['title'])[:160],'lines':rows}
        text=json.dumps(payload,ensure_ascii=False,separators=(',',':'))
        if len(text)<=16000:emit('SCRIPT',text)
    except (KeyError,TypeError,ValueError,AssertionError):pass

def writer_run(cmd,*,cwd,env,input,timeout):
    """Preserve Codex JSONL and stderr for the existing failure logic.
    Expose only public lifecycle markers, never reasoning, tool output or raw diagnostics."""
    if not os.environ.get('YE_LIVE_SESSION'):
        return sp.run(cmd,cwd=cwd,env=env,input=input,timeout=timeout,capture_output=True)
    proc=sp.Popen(cmd,cwd=cwd,env=env,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE)
    out=[];err=[]
    def stdout():
        markers=set()
        for line in proc.stdout:
            out.append(line)
            try:
                obj=json.loads(line);kind=obj.get('type','')
                item=obj.get('item',{})
                marker={'thread.started':'Connected to Codex','turn.started':'Writing story and scenes','turn.completed':'Response received; validating'}.get(kind)
                if kind in ('item.started','item.updated','item.completed') and isinstance(item,dict) and item.get('type')=='agent_message':
                    marker='Story response available; validating' if kind=='item.completed' else 'Receiving story response'
                if marker and marker not in markers:
                    markers.add(marker);emit('WRITER',marker)
            except (ValueError,TypeError,AttributeError):pass
    def stderr():
        while True:
            block=proc.stderr.read(65536)
            if not block:break
            err.append(block)
    def feed():
        try:proc.stdin.write(input);proc.stdin.flush()
        except (BrokenPipeError,OSError):pass
        finally:
            try:proc.stdin.close()
            except OSError:pass
    threads=[threading.Thread(target=f,daemon=True) for f in (stdout,stderr,feed)]
    for t in threads:t.start()
    try:proc.wait(timeout=timeout)
    except BaseException:
        if proc.poll() is None:proc.kill();proc.wait()
        for t in threads:t.join(timeout=3)
        raise
    for t in threads:t.join(timeout=5)
    if any(t.is_alive() for t in threads):raise sp.TimeoutExpired(cmd,timeout)
    proc.stdout.close();proc.stderr.close()
    return sp.CompletedProcess(cmd,proc.returncode,b''.join(out),b''.join(err))

def worker_env(env,root):
    # Prefer a working configured path, otherwise the already-migrated local voice assets.
    defaults={'YE_MODEL':root/'assets/voices/kokoro/kokoro-v1.0.onnx',
              'YE_VOICES':root/'assets/voices/kokoro/voices-v1.0.bin',
              'YE_PYTHON':root/'.venv/Scripts/python.exe',
              'YE_RHUBARB':root/'tools/rhubarb/local/rhubarb.exe'}
    for key,p in defaults.items():
        if (not env.get(key) or not Path(env[key]).is_file()) and p.is_file():env[key]=str(p)
    return env

def story_checkpoint(job,now=None):
    """Expose only known public reasons and the real durable deadline, not private draft data."""
    import ye_dynamic as dyn
    now=time.time() if now is None else now
    if not isinstance(job,dict) or job.get('stage')!='writing':return None
    until=job.get('until')
    if type(until) not in (int,float) or not now<until<now+7*86400:return None
    reason=job.get('wait_reason')
    if reason not in ('Story quality retry','Source / connection wait','Codex limit','Duplicate story retry'):return None
    retries=job.get('fresh_retries',0)
    return {'reason':reason,'until':until,
            'retries':retries if type(retries)==int and 0<=retries<=1000000 else 0,
            'feedback':dyn.previous_feedback(job.get('validation_feedback')) if reason=='Story quality retry' else ''}

class State:
    def __init__(self,root):
        self.root=root;self.session='';self.render='';self.script=None;self.writer='';self.writer_at=0
        self.voice={'total':0,'ready':0,'timed':0,'name':''};self.upload={'sent':0,'total':0,'status':'Idle'}
        self.events=collections.deque(maxlen=25);self.phase='Idle';self.requested=False
        self.preview_status='Preview off';self.cpu=None;self.free_ram=None;self.high_cpu_samples=0
        self._ticks=None;self._sample_at=0
    def directory(self):
        from .engine import plain
        p=plain(self.root/'autopilot-data'/'live-monitor');p.mkdir(exist_ok=True);return p
    def lease(self,enabled):
        from .engine import plain
        d=self.directory();p=plain(d/'lease.json')
        temp=d/('lease-'+secrets.token_hex(6)+'.tmp')
        try:
            temp.write_text(json.dumps({'session':self.session,'enabled':bool(enabled),'until':time.time()+12}),encoding='ascii')
            os.replace(temp,p)
        finally:temp.unlink(missing_ok=True)
    def reset(self):
        self.session=secrets.token_hex(16);self.render='';self.script=None;self.writer='';self.writer_at=0
        self.voice={'total':0,'ready':0,'timed':0,'name':''};self.upload={'sent':0,'total':0,'status':'Idle'}
        self.events.clear();self.phase='Starting worker'
        try:self.lease(False)
        except Exception:pass
        return self.session
    def event(self,text):
        self.phase=text;self.events.appendleft({'at':time.time(),'text':text})
    def feed(self,line):
        """Called on the already-running worker log reader. True = consumed private monitor protocol."""
        if line.startswith('LIVE '):
            try:
                kind,_,rest=line[5:].partition(' | ')
                parts=rest.split(' | ')
                if kind=='WRITER' and rest in ('Connected to Codex','Writing story and scenes','Response received; validating','Story response available; validating','Receiving story response'):
                    self.writer=rest
                    if not self.writer_at:self.writer_at=time.time()
                    self.event(rest)
                elif kind=='SCRIPT':
                    payload=json.loads(rest)
                    rows=payload['lines']
                    if 1<=len(rows)<=20 and all(isinstance(x,dict) and isinstance(x.get('text'),str) and len(x['text'])<=500 and x.get('speaker') in ROLES for x in rows):
                        self.script={'title':str(payload['title'])[:160],'lines':[{'speaker':x['speaker'],'text':x['text'],'action':str(x.get('action',''))[:80]} for x in rows]}
                        self.writer='Validated story available';self.event('Script ready')
                elif kind=='VOICE' and len(parts)>=2:
                    n=int(parts[1])
                    if not 0<=n<=20:return True
                    if parts[0]=='plan':self.voice={'total':n,'ready':0,'timed':0,'name':''};self.event('Generating character voices')
                    elif parts[0]=='ready':self.voice['ready']=n;self.event('Voice clips ready')
                    elif parts[0]=='timed':self.voice['timed']=n
                elif kind=='RENDER' and RENDER.fullmatch(rest):
                    self.render=rest;self.event('Rendering 1080p')
                elif kind=='UPLOAD' and len(parts)==3:
                    status,sent,total=parts[0],int(parts[1]),int(parts[2])
                    if status in ('sending','confirmed','accepted') and 0<=sent<=total and 0<total<=256*1024**2:
                        # An attempted retry is not a new acknowledgement. Keep the last confirmed offset.
                        prior=self.upload['sent'] if status=='sending' and self.upload['total']==total else 0
                        self.upload={'status':status.capitalize(),'sent':max(prior,sent),'total':total}
                        self.event('Upload '+status)
            except (ValueError,KeyError,TypeError,AttributeError,IndexError,OverflowError):pass
            return True
        if line=='MODE WORK | release':
            self.upload={'sent':0,'total':0,'status':'Checking queue'};self.event('Checking release queue')
        elif line=='MODE WORK | make':
            self.event('Preparing next video')
        elif line.startswith(('STORY TYPE','DYNAMIC WRITER','Writing one story')):
            self.writer='Writing new story';self.writer_at=time.time();self.script=None;self.render=''
            self.voice={'total':0,'ready':0,'timed':0,'name':''};self.event('Writing script')
        elif line.startswith('Speaking with '):
            name=line.removeprefix('Speaking with ').split(' ')[0].strip('.')
            if name in VOICE_NAMES:self.voice['name']=name;self.event('Speaking with '+name)
        elif match:=re.fullmatch(r'(\d{1,2}) \| (narrator|adult_man|adult_woman|elderly_man|elderly_woman) \| (Michael|Puck|Bella|Santa|Isabella) \| [A-Za-z0-9_]+ \| [0-9.]+s',line):
            n=int(match[1])
            if 1<=n<=self.voice['total']:
                self.voice['ready']=max(self.voice['ready'],n);self.voice['name']=match[3];self.event('Voice clip '+str(n)+' ready')
        elif line.startswith('DRAFT CORRECTED |'):self.event('Setting metadata corrected locally; validating')
        elif line.startswith('UNIQUE STORY REJECTED |'):self.writer='Story rejected; retry pending';self.event('Story validation rejected the draft')
        elif line.startswith('Codex limit reported.'):self.writer='Waiting for Codex';self.event('Codex allowance wait')
        elif line.startswith('Lip sync |'):self.event('Synchronizing lips')
        elif line.startswith('MIXING SOUND'):self.event('Mixing soundtrack')
        elif line.startswith('V4 PREVIEW |'):self.event('Existing low-resolution scene quality check')
        elif line.startswith('FINALIZING VIDEO'):self.event('Encoding final MP4')
        elif line.startswith('FULL HD VERIFIED'):self.event('1080p render verified')
        elif line.startswith('LOCAL QUEUE READY'):self.event('Saved to local video queue')
        elif line.startswith('PRIVATE UPLOAD'):self.event('Starting YouTube upload')
        elif line.startswith('YOUTUBE ID SAVED'):self.upload['status']='Accepted; processing';self.event('Waiting for YouTube processing')
        elif line.startswith('YOUTUBE PROCESSED'):self.upload['status']='Schedule verified';self.event('YouTube schedule verified')
        elif line.startswith('COMPLETED |'):self.upload['status']='Scheduled';self.event('Scheduled successfully')
        elif line.startswith('YOUTUBE LIMIT WAIT'):self.upload['status']='Quota wait';self.event('YouTube quota wait')
        elif line.startswith(('STORY WAIT','CODEX WAIT','DISCOVERY WAIT','MODE HOLD','MODE WAIT','CONNECTION WAIT','RAM WAIT','STORAGE PAUSE')):self.event('Waiting at saved checkpoint')
        elif line.startswith(('PAUSED |','STOPPED |')):self.event('Paused / stopped')
        return False
    def resources(self):
        # No PowerShell polling, GPU counters, psutil or extra processes.
        now=time.monotonic()
        if now-self._sample_at<4:return
        self._sample_at=now
        try:
            if os.name=='nt':
                import ctypes as c
                class FT(c.Structure):_fields_=[('lo',c.c_uint32),('hi',c.c_uint32)]
                vals=[FT() for _ in range(3)]
                if c.windll.kernel32.GetSystemTimes(*[c.byref(x) for x in vals]):
                    idle,kernel,user=[(x.hi<<32)+x.lo for x in vals];ticks=(idle,kernel+user)
                else:ticks=None
            else:
                with open('/proc/stat') as f:v=[int(x) for x in f.readline().split()[1:9]]
                ticks=(v[3]+v[4],sum(v))
            if ticks and self._ticks and ticks[1]>self._ticks[1]:
                self.cpu=round(max(0,min(100,100*(1-(ticks[0]-self._ticks[0])/(ticks[1]-self._ticks[1])))),1)
                self.high_cpu_samples=self.high_cpu_samples+1 if self.cpu>=97 else 0
            self._ticks=ticks
            from .production import available_ram
            ram=available_ram();self.free_ram=round(ram/2**30,2) if ram is not None else None
        except (OSError,ValueError,AttributeError,TypeError,ImportError):pass
    def frame(self,seen=None):
        from .engine import plain
        p=plain(self.root/'autopilot-data'/'live-monitor'/'frame.bin')
        try:
            st=p.lstat()
            if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1 or st.st_size>BMP_BYTES+4096 or st.st_size<BMP_BYTES+4:return None
            raw=p.read_bytes();n=struct.unpack_from('<I',raw)[0]
            if not 1<=n<=2048 or len(raw)!=4+n+BMP_BYTES:return None
            meta=json.loads(raw[4:4+n]);img=raw[4+n:]
            if meta.get('session')!=self.session or meta.get('render')!=self.render or not self.render or not img.startswith(b'BM'):return None
            if type(meta.get('frame')) is not int or meta['frame']<1 or not isinstance(meta.get('at'),(int,float)):return None
            if meta['frame']==seen:return None
            return {'frame':meta['frame'],'at':meta['at'],'data':'data:image/bmp;base64,'+base64.b64encode(img).decode('ascii')}
        except (OSError,ValueError,TypeError,KeyError,struct.error):return None
    def status(self,requested,running,seen_frame=None):
        self.requested=bool(requested);self.resources()
        from . import adaptive
        reserve=max(3,adaptive.settings()['reserve_ram']+.5)
        if not requested:self.preview_status='Preview off'
        elif not running or not self.session:self.preview_status='Waiting for local worker'
        elif self.free_ram is None:self.preview_status='Paused: RAM measurement unavailable'
        elif self.free_ram<reserve:self.preview_status='Paused: low available RAM'
        elif self.high_cpu_samples>=2:self.preview_status='Paused: CPU is saturated'
        else:self.preview_status='Live capture enabled · up to every 5s'
        enabled=self.preview_status.startswith('Live capture')
        try:self.lease(enabled)
        except Exception:self.preview_status='Preview unavailable; production continues';enabled=False
        image=None
        if enabled and self.render:
            try:
                image=self.frame(seen_frame)
            except Exception:pass
        return {'phase':self.phase,'writer':self.writer,'writer_at':self.writer_at,'script':self.script,'voice':self.voice,
                'upload':self.upload,'events':list(self.events),'preview':self.preview_status,'enabled':enabled,
                'cpu':self.cpu,'free_ram':self.free_ram,'render':self.render,'frame':image}
