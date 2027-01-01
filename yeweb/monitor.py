"""Resource sampling and optional, outgoing-only Telegram notifications."""
import ctypes as ct, json, os, re, subprocess as sp, threading, time, shutil
from urllib.request import Request,build_opener
import autopilot as ap
import ye_youtube as yt
import ye_publish as pub
from . import intelligence as v2

def telegram_path():
    from .engine import plain
    return plain(pub.PRIVATE/'telegram-v2.dpapi')
def send_telegram(binding,message):
    token=binding['token'];chat=binding['chat']
    yt.require(re.fullmatch(r'[0-9]{5,20}:[A-Za-z0-9_-]{20,100}',token) and re.fullmatch(r'-?[0-9]{1,20}',chat),'Invalid Telegram bot token or numeric chat ID.')
    req=Request('https://api.telegram.org/bot'+token+'/sendMessage',data=json.dumps({'chat_id':chat,'text':message[:500],'allow_paid_broadcast':False}).encode(),headers={'Content-Type':'application/json'})
    try:
        with build_opener(yt.NoRedirect()).open(req,timeout=15) as f:out=json.loads(f.read(65536))
        yt.require(out.get('ok') is True,'Telegram rejected the message. Check bot setup.')
    except Exception:
        raise yt.Problem('Telegram could not send. Check bot token, chat ID, /start and connection.') from None
def set_telegram(token,chat):
    yt.require(isinstance(token,str) and isinstance(chat,str),'Invalid Telegram settings.')
    bind={'token':token.strip(),'chat':chat.strip()}
    send_telegram(bind,'Your Emotion Studio V2: notification connection verified.')
    yt.save_binding(telegram_path(),bind)
class Monitor:
    def __init__(self):
        self.lock=threading.RLock();self.previous=None;self.sample={};self.gpu=None;self.gpu_attempt=0;self.gpu_busy=False
        self.note='';self.sending=False;self.last_send={};self.daily_notice={}
    def notify(self,text,level):
        if not re.match(r'^(COMPLETED \||V2 QUALITY (PASSED|REJECTED)|V2 ARCHIVED|V2 HOLD|YOUTUBE LIMIT WAIT|CODEX WAIT|Codex limit|CONNECTION WAIT|STORAGE PAUSE|Autopilot paused\.|Google sign-in expired|Worker stopped unexpectedly)',text,re.I) and level!='bad':return
        key=text.split('|')[0].strip()[:100]
        stamp=time.time()
        with self.lock:
            try:
                db=v2.read('intelligent-notifications.json',{'events':[]})
                events=db['events']
                if events and events[0]['text']==text and stamp-events[0]['at']<3600:return
                events.insert(0,dict(at=stamp,text=text[:400],level=level))
                v2.write('intelligent-notifications.json',{'events':events[:200]})
            except Exception:return
            try:connected=telegram_path().exists()
            except Exception:connected=False
            if not connected or self.sending or (key!='COMPLETED' and stamp-self.last_send.get(key,0)<3600):return
            self.sending=True;self.last_send[key]=stamp
        threading.Thread(target=self._send,args=(key,text),daemon=True).start()
    def _send(self,key,text):
        try:
            send_telegram(yt.stored(telegram_path()),'Your Emotion Studio: '+text[:350])
            self.note='Telegram notification delivered.'
        except Exception:self.note='Telegram unavailable. Local notification saved.'
        finally:
            with self.lock:self.sending=False
    def configure(self,token,chat):
        try:set_telegram(token,chat);self.note='Telegram connected; test message sent.'
        except Exception:self.note='Telegram setup failed. Check bot token, chat ID and /start. Previous settings retained.'
        finally:
            with self.lock:self.sending=False
    def telegram(self,token,chat):
        with self.lock:
            yt.require(not self.sending,'Wait for the current Telegram request.')
            self.sending=True;self.note='Checking Telegram…'
        threading.Thread(target=self.configure,args=(token,chat),daemon=True).start()
    def resources(self):
        now=time.monotonic()
        with self.lock:
            if now-self.sample.get('at',0)<2:return self.sample
            cpu=ram=total=None
            try:
                if os.name=='nt':
                    class FT(ct.Structure):_fields_=[('lo',ct.c_ulong),('hi',ct.c_ulong)]
                    vals=[FT() for _ in range(3)]
                    if ct.windll.kernel32.GetSystemTimes(*[ct.byref(x) for x in vals]):
                        idle,kernel,user=[(x.hi<<32)+x.lo for x in vals];ticks=(idle,kernel+user)
                    else:ticks=None
                    class MS(ct.Structure):_fields_=[('length',ct.c_uint32),('load',ct.c_uint32)]+[(k,ct.c_uint64) for k in ('total','available','page','pagefree','virtual','virtualfree','extended')]
                    m=MS();m.length=ct.sizeof(m)
                    if ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(m)):total=m.total/2**30;ram=(m.total-m.available)/2**30
                else:
                    vals=[int(v) for v in open('/proc/stat').readline().split()[1:9]];ticks=(vals[3]+vals[4],sum(vals))
                    vals={x.split(':')[0]:int(x.split()[1]) for x in open('/proc/meminfo') if x.startswith(('MemTotal:','MemAvailable:'))}
                    total=vals['MemTotal']/2**20;ram=(vals['MemTotal']-vals['MemAvailable'])/2**20
                if ticks and self.previous and ticks[1]>self.previous[1]:
                    cpu=round(min(100,max(0,100*(1-(ticks[0]-self.previous[0])/(ticks[1]-self.previous[1])))),1)
                self.previous=ticks
            except Exception:pass
            if os.name=='nt' and now-self.gpu_attempt>=20 and not self.gpu_busy:
                self.gpu_attempt=now;self.gpu_busy=True
                threading.Thread(target=self._gpu,daemon=True).start()
            self.sample=dict(at=now,cpu=cpu,ram=round(ram,2) if ram is not None else None,
                ram_total=round(total,2) if total is not None else None,gpu=self.gpu)
            return self.sample
    def _gpu(self):
        try:
            cmd=[os.path.join(os.environ.get('SystemRoot','C:\\Windows'),'System32','WindowsPowerShell','v1.0','powershell.exe'),'-NoProfile','-NonInteractive','-Command',
                 "$ErrorActionPreference='Stop'; (Get-Counter '\\GPU Engine(*)\\Utilization Percentage' -MaxSamples 1).CounterSamples | ForEach-Object { [PSCustomObject]@{n=$_.InstanceName;v=$_.CookedValue} } | ConvertTo-Json -Compress"]
            r=sp.run(cmd,capture_output=True,timeout=12,creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
            if r.returncode:raise ValueError
            a=json.loads(r.stdout.decode('utf-8-sig'));a=[a] if isinstance(a,dict) else a
            engines={}
            for v in a:
                match=re.search(r'(luid_.+?_eng_\d+_engtype_\w+)$',v['n'])
                if match:engines[match[1]]=engines.get(match[1],0)+max(0,float(v['v']))
            self.gpu=round(min(100,max(engines.values())),1) if engines else None
        except Exception:self.gpu=None
        finally:self.gpu_busy=False
    def status(self):
        try:connected=telegram_path().exists()
        except Exception:connected=False
        return {'resources':self.resources(),'telegram':connected,'telegram_busy':self.sending,
                'telegram_note':self.note,'notifications':v2.read('intelligent-notifications.json',{'events':[]})['events'][:50]}
