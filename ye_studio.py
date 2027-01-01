"""Loopback-only control panel. Start this script with the installed project Python."""
import html, collections, http.server, json, os, re, secrets, shutil, subprocess as sp
import sys, threading, time, webbrowser
from datetime import datetime
from pathlib import Path
import autopilot as ap
import ye_youtube as yt
import ye_upload_wait as youtube_wait
import ye_publish as pub
from yeweb import accounts,calendar,engine,insights,progress,intelligence as v2,monitor
from ye_youtube import require,Problem
from yeweb import production,rights,profiles,longform,adaptive,modes,local_media,live

STATIC=ap.ROOT/'yeweb'/'static'
KEY=secrets.token_urlsafe(32)
PORT=profiles.read_profile()['port']
MIME={'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8',
      '.svg':'image/svg+xml','.ttf':'font/ttf','.txt':'text/plain; charset=utf-8'}
FILES={'/'+p.relative_to(STATIC).as_posix():p for p in STATIC.rglob('*') if p.is_file()
       and p.suffix in MIME and p.resolve()==p}
FILES['/']=STATIC/'index.html'

def stamp():
    return datetime.now(calendar.ZONE).strftime('%H:%M:%S')

def safe(value):
    s=yt.display(value)
    if re.search(r'(?i)bearer |oauth2?|googleusercontent|https?://|secret|token|[?&]code=|[A-Za-z0-9_=-]{48,}',s):
        return 'Check authorization and connections. Private diagnostics hidden.'
    return s

class Studio:
    def __init__(self):
        self.lock=threading.RLock()
        self.proc=None
        self.worker_kind=''
        self.worker_side=''
        self.live=live.State(ap.ROOT)
        self.media_cache=[]
        self.media_checked=0.0
        self.task=''
        self.rights_cache=[]
        self.stopping=False
        self.last_error=''
        self.events=collections.deque(maxlen=400)
        self.meter=progress.Meter()
        self.monitor=monitor.Monitor()
        self.remote_calendar=[]
        self.insights=insights.Insights()
        self.step=''
        self.frame=0
        self.last_frame_log=0
        self.scan_at=0
        self.remote=set()
        self.synced=''
        self.scanned=None
        self.auth={'youtube':'unchecked','chat':'unchecked'}
        self.note=''

    def log(self,line,level='info'):
        with self.lock:self.events.appendleft(dict(time=stamp(),text=safe(line),level=level))
        try:self.monitor.notify(safe(line),level)
        except Exception:pass

    def running(self):
        return self.proc is not None

    def external(self):
        if self.running() or self.task:return False
        try:
            with ap.exclusive():return False
        except RuntimeError:return True

    def status(self):
        with self.lock:
            book=engine.load()
            q=ap.state()
            upload=book['active'] or {}
            making=book.get('making') or {}
            # Show the currently rendering/writing job rather than an unrelated queued upload.
            producing=self.worker_kind=='make' or self.worker_kind=='both' and self.worker_side=='make'
            active=making if producing else upload or making
            job=active.get('job') or q.get('job') or {}
            phase=active.get('phase') or job.get('stage','')
            if self.worker_kind=='landscape':
                ls=longform.state();job=dict(ls.get('job') or {},title=ls.get('title','Landscape anthology'))
                phase='landscape'
            times=calendar.times()
            rows=calendar.receipts(book)
            current=upload.get('meta',{}).get('status',{}).get('publishAt')
            taken=calendar.reserved(rows)|self.remote
            if current:taken.add(calendar.minute(yt.timestamp(current)))
            slots=calendar.upcoming(taken,times,pub.now(),6)
            history=[dict(id=x['id'],title=yt.display(x['title']),slot=yt.timestamp(x['slot']).isoformat(),
                        series=x['series'],local=x.get('local','')) for x in reversed(book['receipts'][-80:])]
            verified={r['id'] for r in [*book['receipts'],*pub.load()['receipts']] if r.get('id')}
            accepted=bool(upload.get('id') and upload['id'] not in verified and upload.get('phase') in ('accepted','verified'))
            telemetry=self.meter.snapshot(self.running(),job.get('frames',0))
            if active.get('sha256') and job.get('frames'):
                telemetry.update(frame=job['frames'],total=job['frames'],stage='complete',eta_seconds=None,fps=None)
            # Channel-wide scan is a separate count (includes manual uploads).
            # The worker refreshes it while planning; Analytics can provide more detailed totals.
            scan=self.scanned
            with self.insights.lock:
                last=max(self.insights.results.values(),key=lambda r:r['updated'],default=None)
            if last and last['updated']>self.scan_at:
                scan=last['channel']['total']
            if scan is None:
                channel_count=None
            else:channel_count=scan

            # Cache the directory scan briefly; playback always rechecks the actual file.
            if time.monotonic()-self.media_checked>=5 or not self.media_checked:
                self.media_cache=local_media.catalogue()
                self.media_checked=time.monotonic()
            local_queue=modes.snapshot(book)
            all_waiting={r['file'] for r in modes.local_queue(book)}
            by_file={r['file']:r for r in self.media_cache}
            # Include every queued video, not just the first 40. The browser pages the list.
            local_queue['items']=[{'title':yt.display(r['job']['title']),'file':r['file'],
                                  'frames':r['job']['frames'],'media':by_file.get(r['file'])}
                                 for r in modes.local_queue(book)]
            other_media=[r for r in self.media_cache if r['file'] not in all_waiting]
            current_media=by_file.get(active.get('file'))
            disk=shutil.disk_usage(ap.ROOT)
            ext=self.external()
            return dict(running=self.running(),external=ext,stopping=self.stopping,task=self.task,
                        error=self.last_error,note=self.note,events=list(self.events),phase=phase,
                        step=self.step,frame=telemetry['frame'],frames=job.get('frames',0),telemetry=telemetry,rendered=bool(active and active.get('sha256')),
                        title=yt.display(job.get('title','')),series=job.get('series',''),until=job.get('until'),wait_reason=job.get('wait_reason',''),upload_wait_until=youtube_wait.until(),
                        times=times,slots=[s.isoformat() for s in slots],current=current,history=history,
                        total=len(book['receipts']),verified_uploads=len(verified),accepted_pending=int(accepted),channel_count=channel_count,channel_count_at=max(self.scan_at,last['updated'] if last else 0) or None,analytics_task=self.insights.task,analytics_connected=insights.grant_path().is_file(),auth=dict(self.auth),synced=self.synced,scanned=self.scanned,
                        worker_kind=self.worker_kind,local_queue=local_queue,other_media=other_media,current_media=current_media,release_retry=max(youtube_wait.until(),modes.deadline('release')),profile='Windows CLI' if accounts.selected()=='default' else 'Studio login',
                        custom=accounts.CONNECT.exists(),free=round(disk.free/2**30,1),disk=round(disk.total/2**30,1))

    def live_status(self,body):
        with self.lock:
            requested=body.get('preview') is True
            seen=body.get('seen_frame')
            if type(seen) is not int or body.get('render')!=self.live.render:seen=None
            result=self.live.status(requested,self.running() and self.worker_kind!='landscape',seen)
            # Read-only fallback for a script already saved before this session.
            if not result['script'] and not result['writer']:
                try:
                    book=engine.load();q=ap.state();active=book.get('making') or book.get('active') or {}
                    job=q.get('job') or active.get('job') or {}
                    if job.get('script'):
                        path=ap.film.project_path(job['script'])
                    elif job.get('path'):
                        obj=ap.read(ap.film.project_path(job['path']))
                        path=ap.film.project_path(obj['captions']).parent/'story.json'
                    else:path=None
                    if path and path.parent.is_relative_to(ap.film.TEMP) and path.name=='story.json' and path.stat().st_size<512*1024:
                        script=ap.read(path)
                        result['script']={'title':yt.display(script['title']),'lines':[{'speaker':yt.display(x.get('speaker','narrator')),'text':str(x['text'])[:500],'action':yt.display(x.get('action',''))} for x in script['lines'][:20]]}
                        if not result['writer']:result['writer']='Saved story'
                except (OSError,ValueError,TypeError,KeyError,Problem):pass
            if not self.running():
                result['phase']='Paused' if self.last_error else 'Idle / stopped'
            result['running']=self.running()
            result['telemetry']=self.meter.snapshot(self.running())
            result['mode']=self.worker_kind
            result['release_wait_until']=youtube_wait.until()
            result['checkpoint']=None
            if self.running() and self.worker_kind in ('make','both'):
                try:result['checkpoint']=live.story_checkpoint(ap.state().get('job'))
                except (OSError,ValueError,TypeError,KeyError,Problem):pass
            return result

    def begin(self,kind='both'):
        require(kind in (*modes.MODES,'landscape'),'Unknown worker.')
        if kind!='release':require(not (ap.DATA/'profile-needs-login.json').exists(),'Connect ChatGPT for this channel profile first.')
        require(not self.running() and not self.task and not self.external() and self.insights.task not in ('connect','disconnect'),'A task is already active.')
        require(os.name=='nt','Production uses your Windows project.')
        if kind!='release':
            require(self.auth['chat']=='ok','Connect ChatGPT in Connections first.')
        if kind in ('release','both'):
            require(self.auth['youtube']=='ok','Connect and verify your own YouTube channel first.')
        require(not pub.load()['active'],'Resolve the pending 720p job in the earlier Publisher.')
        engine.plain(ap.STOP).unlink(missing_ok=True)
        v2.path('emergency.request').unlink(missing_ok=True)
        self.last_error=self.step=self.note=''
        self.frame=0
        self.meter.reset()
        env=live.worker_env(dict(os.environ,PYTHONUTF8='1',PYTHONIOENCODING='utf-8'),ap.ROOT)
        env['YE_LIVE_SESSION']=self.live.reset()
        args=[sys.executable,'-u','-m','yeweb.modes',kind] if kind!='landscape' else [sys.executable,'-u','-m','yeweb.longform']
        if kind!='landscape':profiles.intent(True,kind)
        proc=sp.Popen(args,cwd=ap.ROOT,stdin=sp.DEVNULL,
                      stdout=sp.PIPE,stderr=sp.STDOUT,env=env,encoding='utf8',errors='replace',
                      creationflags=getattr(sp,'CREATE_NO_WINDOW',0))
        self.proc=proc
        self.worker_kind=kind
        self.worker_side=''
        self.stopping=False
        self.log(modes.LABELS[kind]+' started. Checking saved checkpoints.' if kind!='landscape' else 'Landscape export started. No automatic upload.')
        threading.Thread(target=self.watch,args=(proc,),daemon=True).start()

    def line(self,line):
        with self.lock:
            try:
                if self.live.feed(line):return
            except Exception:pass
            self.meter.feed(line)
            if line in ('MODE WORK | make','MODE WORK | release'):
                side=line.rsplit(' ',1)[1]
                if side!=self.worker_side:self.meter.reset()
                self.worker_side=side
                self.step='Making video' if side=='make' else 'Releasing saved video'
                return
            if m:=re.fullmatch('Frame +([0-9]+)',line):
                self.frame=int(m[1])
                now=time.monotonic()
                if now-self.last_frame_log>=12:
                    t=self.meter.snapshot(self.running())
                    self.last_frame_log=now
                    msg=f"Frames | {t['frame']}/{t['total']}"
                    if t['eta_seconds'] is not None:msg+=f" | {t['fps']:.2f} fps | ~{t['eta_seconds']}s remaining"
                    self.log(msg)
                return
            if line.startswith('RENDER |'):self.frame=0;self.last_frame_log=0
            if m:=re.fullmatch(r'YOUTUBE VIDEOS CHECKED \| (\d+)',line):
                self.auth['youtube']='ok';self.scanned=int(m[1]);self.synced=stamp();self.scan_at=time.time()
            if line.startswith(('Writing one story','DYNAMIC WRITER')):self.auth['chat']='ok'
            if line.startswith('PAUSED |'):
                self.last_error=safe(line.partition('|')[2].strip())
                if re.search('grant|authorization|Google|401|permission',line,re.I):self.auth['youtube']='check'
                if re.search('Codex|ChatGPT',line,re.I):self.auth['chat']='check'
                if 'YouTube-Plan.zip' in self.last_error or 'YouTube Plan' in self.last_error:self.last_error='Google sign-in expired. Open Connections and select Reconnect YouTube.'
                self.log(self.last_error,'bad')
                return
            marks={'LOCAL QUEUE READY |':'Saved to local queue','PRODUCTION MODE |':'Starting selected mode','MODE HOLD |':'Waiting at checkpoint','MODE WAIT |':'Waiting at checkpoint','RAM WAIT |':'Waiting for available RAM','PC AUTO |':'Rendering','V4 PREVIEW |':'Testing 3D scene','V4 PREVIEW PASSED':'Scene preview passed','V4 THUMBNAIL':'Thumbnail suggestion','V3 LANDSCAPE READY':'Landscape export saved','V3 LANDSCAPE |':'Landscape chapter','V3 DIRECTOR |':'Scene continuity','V3 FOLEY |':'Sound effects','V3 TREND |':'Public chart signals','V3 RIGHTS |':'Asset rights audit','V2 QUALITY |':'Quality inspection','V2 QUALITY PASSED':'Quality approved',
                   'V2 QUALITY REJECTED':'Quality rejected; work retained','V2 HOLD':'Waiting at V2 checkpoint',
                   'V2 ARCHIVED':'Archived story','V2 BACKUP':'Daily backup','V2 LEARNING':'Learning from Analytics',
                   'V2 RECOVERY':'Recovering saved work','STORY TYPE':'Writing story','Writing one story':'Writing story','CODEX WAIT':'Waiting for Codex',
                   'YOUTUBE LIMIT WAIT':'Waiting for YouTube upload limit',
                   'DISCOVERING |':'Finding a new factual topic','DYNAMIC WRITER':'Designing new story and 3D scenes',
                   'DYNAMIC STORY READY':'New story accepted','NEW 3D SCENES':'New scenes planned',
                   'DISCOVERY WAIT':'Waiting for sources or connection','UNIQUE STORY REJECTED':'Retrying story quality','DRAFT CORRECTED |':'Checking corrected draft',
                   'STORY WAIT':'Waiting for next story attempt','Duplicate detected':'Retrying duplicate story',
                   'STORAGE PAUSE':'Waiting for storage','CONNECTION WAIT':'Waiting for internet',
                   'REUSING SAVED MIX':'Loading soundtrack','RENDER |':'Rendering','Shot ':'Rendering',
                   'REUSED':'Reusing cached frames','SHOT VERIFIED':'Shot saved','FINALIZING VIDEO':'Finalizing video',
                   'Checking previously joined MP4':'Verifying saved video',
                   'FULL HD VERIFIED':'Checking schedule','PRIVATE UPLOAD':'Uploading','RESUMING SAME':'Resuming upload',
                   'YOUTUBE ID SAVED':'Processing on YouTube','YOUTUBE | processing':'Processing on YouTube',
                   'YOUTUBE PROCESSED':'Verifying upload','LOCAL MP4 PERMANENTLY':'Cleaning up',
                   'COMPLETED |':'Scheduled','Next story':'Waiting for next story','MIXING SOUND':'Mixing audio'}
            for key,value in marks.items():
                if line.startswith(key):
                    self.step=value
                    if key=='FULL HD VERIFIED':line='Full HD render verified'
                    if key=='COMPLETED |':self.frame=0
                    self.log(line,'good' if key in ('COMPLETED |','YOUTUBE PROCESSED') else 'info')
                    return
            if line.startswith(('NEXT SLOT','Codex limit','Title |','STOPPED |','YOUTUBE |','YOUTUBE VIDEOS CHECKED')):
                self.log(line)

    def watch(self,proc):
        try:
            for line in proc.stdout:self.line(line.strip())
        finally:
            code=proc.wait()
            with self.lock:
                if self.meter.stage in ('rendering','finalizing'):self.meter.feed('STOPPED | At checkpoint.')
                self.proc=None
                self.worker_kind=''
                try:self.live.lease(False)
                except Exception:pass
                self.stopping=False
                if code and not self.last_error:
                    self.last_error='Worker stopped unexpectedly. Check connections, storage and the saved queue.'
                self.log('Autopilot paused.' if code else 'Autopilot stopped. YouTube schedules remain active.','bad' if code else 'info')

    def account_job(self,kind):
        try:
            with ap.exclusive():
                if kind=='check':
                    try:chat='ok' if not (ap.DATA/'profile-needs-login.json').exists() and accounts.signed_in() else 'check'
                    except Exception:chat='check'
                    with self.lock:self.auth['chat']=chat
                elif kind in ('chat','default','logout'):
                    if kind=='logout':accounts.signout()
                    else:
                        accounts.chat(kind=='default')
                        engine.plain(ap.DATA/'profile-needs-login.json').unlink(missing_ok=True)
                    with self.lock:
                        self.auth['chat']='check' if kind=='logout' else 'ok'
                        if kind!='logout' and re.search('Codex login|ChatGPT login',self.last_error,re.I):self.last_error=''
                        self.note='Codex signed out.' if kind=='logout' else 'ChatGPT login verified.'
                        self.log(self.note,'good')
                    return
                elif kind in ('youtube','client'):accounts.google(kind=='client')
                access,playlist,channel=accounts.authorize()
                remote=[]
                busy,_,num=calendar.inventory(access,playlist,channel,details=remote)
                with self.lock:
                    self.remote=busy
                    self.remote_calendar=remote
                    self.scanned=num
                    self.scan_at=time.time()
                    self.synced=stamp()
                    self.auth['youtube']='ok'
                    if self.last_error and ('Google sign-in expired' in self.last_error or 'Google rejected the Desktop client' in self.last_error):self.last_error=''
                    self.note='Channel checked. '+str(num)+' videos scanned.'
                    self.log(self.note,'good')
        except Exception as e:
            with self.lock:
                service='chat' if kind in ('chat','default','logout') else 'youtube'
                self.auth[service]='check'
                self.note=(safe(e) if isinstance(e,Problem) else 'Connection check failed. Check internet or sign in again.')
                if 'YouTube-Plan.zip' in self.note or 'YouTube Plan' in self.note:self.note='Google authorization needs attention. Select Reconnect YouTube.'
                self.log(self.note,'bad')
        finally:
            with self.lock:self.task=''

    def intelligent_status(self):
        with self.lock:
            book,q=engine.load(),ap.state();active=book.get('active') or (book.get('pending') or [{}])[0]
            job=active.get('job') or v2.actual_job(book,q) or {}
            cfg=v2.settings()
            past=v2.read('intelligent-archive.json',{'retired':[]})['retired']
            # Latest analytics cache may include remote scheduled jobs not recorded locally.
            with self.insights.lock:
                latest=max(self.insights.results.values(),key=lambda r:r['updated'],default=None)
            rows={}
            for r in calendar.receipts(book):
                if r.get('id') and r.get('slot'):
                    rows[r['id']]=dict(id=r['id'],title=yt.display(r.get('title','Video')),slot=r['slot'],state='recorded')
            for r in self.remote_calendar:
                rows[r['id']]=r
            if latest and latest['updated']>=self.scan_at:
                for r in latest['videos']:
                    if r.get('state') in ('scheduled','public') and r.get('published'):
                        rows[r['id']]=dict(id=r['id'],title=r['title'],slot=r['published'],state=r['state'])
                    elif r['id'] in rows:
                        rows.pop(r['id'])
            today=pub.now().astimezone(calendar.ZONE).date()
            upcoming=[]
            from datetime import timedelta
            for r in rows.values():
                try:date=yt.timestamp(r['slot']).astimezone(calendar.ZONE).date()
                except (ValueError,TypeError):continue
                if today-timedelta(days=7)<=date<=today+timedelta(days=90):upcoming.append(r)
            upcoming.sort(key=lambda r:yt.timestamp(r['slot']))
            available=bool(active.get('phase')=='ready' and active.get('sha256') and
                (cfg['pause_upload'] or cfg['manual_review'] and not v2.approved(active) or not self.running()))
            return dict(settings=cfg,queue_token=v2.queue_token(book,q),can_archive=v2.can_archive(book,q) and (not book.get('active') or book['active']['phase'] in ('render','ready')) and not (not book.get('active') and book.get('pending')) and not engine.SESSION.exists() and not self.running() and not self.external(),
                         ready=available,digest=job.get('digest') if available else None,approved=v2.approved(active),
                         quality=v2.compact_review(v2.latest_audit(job)),learning=v2.read('intelligent-learning.json',{}),
                         backup=v2.read('intelligent-backup.json',{}),archived=len(past),
                         archive=[dict(title=yt.display(r.get('title','Untitled draft')),action=r['action'],reason=yt.display(r.get('reason','')),at=r['at']) for r in reversed(past[-20:])],
                         calendar=upcoming,calendar_at=max(self.scan_at,latest['updated'] if latest else 0),phase=active.get('phase') or job.get('stage',''),**self.monitor.status())

    def preview(self,digest):
        with self.lock:
            require(isinstance(digest,str) and re.fullmatch('[a-f0-9]{64}',digest),'Invalid preview identity.')
            status=self.intelligent_status()
            require(status['ready'] and status['digest']==digest,'Pause uploads or stop at a ready checkpoint first.')
            book=engine.load();active=book.get('active') or (book.get('pending') or [{}])[0]
            require(active.get('phase')=='ready' and active['job']['digest']==digest,'Queue changed. Refresh.')
            file=engine.check_local(active)
            return file

    def optimizer_status(self):
        with self.lock:
            with self.insights.lock:
                adaptive.retention_from_cache(self.insights.results,self.insights.video_results)
            return dict(adaptive.status(),busy=bool(self.running() or self.external() or self.task))

    def production_status(self):
        with self.lock:
            result=production.status()
            with self.insights.lock:
                latest=max(self.insights.results.values(),key=lambda r:r['updated'],default=None)
            result.update(long=longform.status(),profiles=profiles.registered(),profile=profiles.read_profile(),
                          rights_assets=self.rights_cache,worker=self.worker_kind,task=self.task,
                          rights_busy=bool(self.task or self.insights.task),
                          busy=bool(self.running() or self.external() or self.task),
                          actual_subscribers=latest['channel'].get('subscribers') if latest else None)
            return result

    def production_task(self,kind,body):
        try:
            from contextlib import nullcontext
            with (nullcontext() if kind in ('v3-rights-refresh','v3-rights-attest') else ap.exclusive()):
                if kind=='v3-rights-refresh':
                    result=rights.register()
                    with self.lock:self.rights_cache=result
                elif kind=='v3-rights-attest':
                    rights.attest(body.get('name'),body.get('sha256'),body.get('note'))
                    result=rights.register()
                    with self.lock:self.rights_cache=result
                elif kind=='v3-trends':production.refresh_trends(force=True)
                elif kind=='v3-profile-create':
                    profiles.create(body.get('handle'),body.get('title'),body.get('share'))
            self.log('V3 | '+kind[3:]+' complete','good')
        except Exception as e:
            self.log('V3 | '+(safe(e) if isinstance(e,Problem) else 'Local action failed; check the project and Activity.'),'bad')
        finally:
            with self.lock:self.task=''

    def action(self,cmd,body):
        with self.lock:
            if cmd=='times':
                values=calendar.put(body.get('times'))
                self.log('Saved schedule · '+', '.join(values),'good')
            elif cmd=='v4-settings':
                adaptive.save_settings(body.get('settings'))
                self.log('V4 PC settings saved. Existing prepared scene and schedule unchanged.','good')
            elif cmd=='v4-clean':
                require(not self.running() and not self.external() and not self.task,'Stop production before cleanup.')
                with ap.exclusive():count,size=adaptive.cleanup()
                self.log('V4 CACHE | '+str(count)+' files | '+str(round(size/1048576,1))+' MiB recovered','good')
            elif cmd=='v3-settings':
                production.save_settings(body.get('settings'));self.log('V3 settings saved. New stories only; existing schedule unchanged.','good')
            elif cmd=='v3-earn':
                production.earn_save(body.get('values'));self.log('Studio Earn snapshot saved.','good')
            elif cmd=='v3-startup':
                profiles.startup(body.get('enabled'));self.log('Windows sign-in startup setting saved.','good')
                if self.running() and self.worker_kind in modes.MODES:profiles.intent(True,self.worker_kind)
            elif cmd in ('v3-rights-refresh','v3-rights-attest','v3-trends','v3-profile-create'):
                require(not self.task and not self.insights.task and (cmd in ('v3-rights-refresh','v3-rights-attest') or not self.running() and not self.external()),'Finish account tasks; stop production before profile setup or trend refresh.')
                self.task=cmd
                threading.Thread(target=self.production_task,args=(cmd,body),daemon=True).start()
            elif cmd=='v3-profile-open':
                profiles.launch(body.get('id'))
            elif cmd in ('v3-long-new','v3-long-resume'):
                require(not self.running() and not self.external() and not self.task and not self.insights.task,'Stop Shorts before using Landscape.')
                require(os.name=='nt','Use your Windows project.')
                require(self.auth['chat']=='ok' and not (ap.DATA/'profile-needs-login.json').exists(),'Check ChatGPT in Connections first.')
                require(not pub.load()['active'] and not (engine.load()['active'] or {}).get('phase') in ('sending','accepted','verified'),'Complete the existing upload before landscape work.')
                if cmd=='v3-long-new':longform.new(body.get('count'),body.get('mode'))
                else:require(longform.state() and longform.state().get('state')!='complete','No pending landscape export.')
                profiles.intent(False);self.begin('landscape')
            elif cmd=='v2-settings':
                v2.set_settings(body.get('settings'))
                self.log('V2 settings saved. Changes apply at the next checkpoint.','good')
            elif cmd=='v2-emergency':
                profiles.intent(False)
                require(self.running() or self.external(),'Worker already stopped.')
                v2.path('emergency.request').touch()
                engine.plain(ap.STOP).touch()
                self.stopping=self.running()
                self.log('Emergency stop requested. Current rendering shot can be interrupted; upload session retained.','bad')
            elif cmd in ('v2-skip','v2-regenerate'):
                require(not self.running() and not self.external() and not self.task,'Stop the worker before changing the queue.')
                require(isinstance(body.get('queue_token'),str),'Refresh the queue first.')
                with ap.exclusive():
                    v2.recover_archive()
                    v2.archive(engine.load(),ap.state(),cmd[3:],body['queue_token'])
                self.log('V2 ARCHIVED | '+cmd[3:]+' | All existing files retained','good')
            elif cmd=='v2-approve':
                require(self.intelligent_status()['ready'],'Hold the completed job before approval.')
                book=engine.load();active=book.get('active') or (book.get('pending') or [{}])[0]
                v2.approve(active,body.get('digest'))
                self.log('Approved this rendered preview. Quality checks remain mandatory.','good')
            elif cmd=='v2-backup':
                require(not self.running() and not self.external() and not self.task,'Stop production before requesting a manual backup.')
                with ap.exclusive():v2.daily_backup(force=True)
                self.log('V2 BACKUP | Snapshot ensured for today.','good')
            elif cmd=='v2-telegram-connect':
                require(not self.running() and not self.external(),'Stop production before connecting Telegram.')
                self.monitor.telegram(body.get('token'),body.get('chat'))
            elif cmd=='v2-telegram-disconnect':
                require(not self.monitor.sending,'Wait for Telegram request to finish.')
                monitor.telegram_path().unlink(missing_ok=True)
                self.monitor.note='Telegram disconnected. Local notifications remain.'
            elif cmd=='play-native':
                local_media.open_native(body.get('id'))
            elif cmd=='open-output':
                require(os.name=='nt','Open the output folder on your Windows PC.')
                os.startfile(str(engine.plain(ap.ROOT/'output')))
            elif cmd in ('start','make','release'):self.begin('both' if cmd=='start' else cmd)
            elif cmd=='stop':
                require(self.running() or self.external(),'The worker is already stopped.')
                profiles.intent(False)
                engine.plain(ap.STOP).touch()
                self.stopping=self.running()
                self.log('Stop requested. Finishing the current checkpoint.')
            elif cmd.startswith('insights-'):
                kind=cmd.removeprefix('insights-')
                require(kind in ('refresh','connect','disconnect','reach','video'),'Unsupported Analytics action.')
                require(not self.task,'Wait for the current account task.')
                if kind in ('connect','disconnect'):
                    require(not self.running() and not self.external(),'Stop production before changing Google Analytics permissions.')
                self.insights.start(kind,body.get('days',28),body.get('force') is True,body.get('video'))
            elif cmd in ('check','chat','default','logout','youtube','client'):
                require(not self.running() and not self.task and not self.external() and not self.insights.task,'Stop the worker before checking or switching accounts.')
                self.task=cmd
                self.note=''
                threading.Thread(target=self.account_job,args=(cmd,),daemon=True).start()
            else:raise Problem('Unsupported action.')
        return {'ok':True}

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def setup(self):
        super().setup()
        self.request.settimeout(12)
    def reply(self,data,code=200,mime='application/json; charset=utf-8'):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime)
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        is_manual=self.path=='/Your-Emotion-Manual-BN.html'
        policy=("default-src 'none'; img-src data:; style-src 'unsafe-inline'; font-src data:;" if is_manual
                else "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; media-src 'self' blob:;")
        self.send_header('Content-Security-Policy',policy+" frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'")
        self.send_header('Content-Length',str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def local(self):
        return self.client_address[0]=='127.0.0.1' and self.headers.get_all('Host')==[self.server.authority]
    def do_GET(self):
        if not self.local():return self.reply({},403)
        f=FILES.get(self.path)
        if not f:return self.reply({},404)
        content=f.read_bytes()
        if f.suffix in ('.html','.js'):
            content=content.replace(b'Asia/Dhaka',yt.ZONE_NAME.encode('ascii'))
            if f.suffix=='.html':
                content=content.replace(b'__CHANNEL_HANDLE__',html.escape(yt.HANDLE).encode('utf8'))
                content=content.replace(b'__CHANNEL_TITLE__',html.escape(yt.TARGET).encode('utf8'))
            if f.name in ('index.html','studio.js'):
                content=content.replace(b'127.0.0.1:8765',('127.0.0.1:'+str(PORT)).encode())
        self.reply(content,mime=MIME[f.suffix])
    def do_POST(self):
        if (not self.local() or self.headers.get('Origin')!='http://'+self.server.authority
            or not secrets.compare_digest(self.headers.get('X-Studio','').encode(),KEY.encode())
            or self.headers.get('Content-Type')!='application/json' or not self.path.startswith('/api/')):
            return self.reply({'error':'Reopen Studio using the Windows launcher.'},403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            require(1<=size<=1024 and not self.headers.get('Transfer-Encoding'),'Invalid request size.')
            body=json.loads(self.rfile.read(size))
            require(type(body)==dict,'Invalid request.')
            cmd=self.path[5:]
            studio=self.server.studio
            if cmd=='status':data=studio.status()
            elif cmd=='live-status':data=studio.live_status(body)
            elif cmd=='v2-status':data=studio.intelligent_status()
            elif cmd=='v3-status':data=studio.production_status()
            elif cmd=='v4-status':data=studio.optimizer_status()
            elif cmd=='local-preview':
                # Authenticated POST; opaque catalogue identity, never a client filesystem path.
                content=local_media.read_video(body.get('id'))
                try:return self.reply(content,mime='video/mp4')
                except (BrokenPipeError,ConnectionResetError,TimeoutError):return
            elif cmd=='v2-preview':
                file=studio.preview(body.get('digest'))
                # Only the active verified local output; never an arbitrary path.
                with file.open('rb') as stream:
                    size=file.stat().st_size
                    require(0<size<=256*1024**2,'Preview size exceeds the local limit.')
                    self.send_response(200)
                    self.send_header('Content-Type','video/mp4')
                    self.send_header('Content-Length',str(size))
                    self.send_header('Cache-Control','no-store')
                    self.send_header('X-Content-Type-Options','nosniff')
                    self.end_headers()
                    shutil.copyfileobj(stream,self.wfile,1024*1024)
                return
            elif cmd=='insights-status':
                vid=body.get('video')
                require(vid is None or (isinstance(vid,str) and insights.ID.fullmatch(vid)),'Invalid video.')
                data=studio.insights.status(body.get('days',28),vid)
            else:data=studio.action(cmd,body)
        except Problem as e:return self.reply({'error':safe(e)},409)
        except Exception:return self.reply({'error':'Check project data and file permissions.'},500)
        self.reply(data)

class Host(http.server.ThreadingHTTPServer):
    daemon_threads=True
    allow_reuse_address=False
    def __init__(self,port=PORT):
        super().__init__(('127.0.0.1',port),Handler)
        self.authority='127.0.0.1:'+str(self.server_port)
        self.studio=Studio()
    def handle_error(self,*args):pass

def main():
    if os.name!='nt' or sys.version_info<(3,11):sys.exit('Run this on your Windows PC with Python 3.11+.')
    os.chdir(ap.ROOT)
    engine.plain(ap.DATA).mkdir(exist_ok=True)
    engine.plain(accounts.SELECT)
    try:server=Host()
    except OSError:sys.exit('The local Studio port is in use. Return to the existing window.')
    url='http://'+server.authority+'/#'+KEY
    print('YOUR EMOTION STUDIO | Local only. Keep this window open. Stop the worker in the dashboard before closing.')
    print('Opening dashboard. If needed, open this private link on this PC only. Do not share it.')
    print(url,flush=True)
    threading.Timer(.5,lambda:webbrowser.open(url,new=2)).start()
    if not server.studio.external():
        server.studio.action('check',{})
        if '--autostart' in sys.argv and profiles.wants_resume():
            def resume():
                until=time.monotonic()+180
                while server.studio.task and time.monotonic()<until:time.sleep(1)
                with server.studio.lock:
                    if (profiles.wants_resume() and not server.studio.task and not server.studio.running()
                            and (profiles.resume_mode()=='release' or server.studio.auth.get('chat')=='ok')):
                        try:server.studio.begin(profiles.resume_mode())
                        except Exception:server.studio.log('Automatic resume paused; check Connections.','bad')
            threading.Thread(target=resume,daemon=True).start()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        if server.studio.running():ap.STOP.touch()
        server.server_close()

if __name__=='__main__':main()
