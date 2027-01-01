"""Durable independent producer and scheduler, with one worker and one upload journal."""
import argparse
import http.client
import os
import subprocess
import sys
import time
import urllib.error

import autopilot as ap
import ye_publish as pub
import ye_upload_wait as youtube_wait
from ye_youtube import Problem, require, display
from . import engine as e, intelligence as v2, quality, adaptive, production, accounts

MODES=('make','release','both')
LABELS={'make':'Video making','release':'Release to YouTube','both':'Autopilot'}
NETWORK=(urllib.error.URLError,ConnectionError,TimeoutError,http.client.HTTPException)

def local_queue(book):
    active=book.get('active')
    making=book.get('making')
    return ([active] if active and active['phase']=='ready' else [])+list(book.get('pending',[]))+([making] if making and making['phase']=='ready' else [])

def snapshot(book):
    rows=local_queue(book)
    return {'count':len(rows),'bytes':sum(x['identity'][2] for x in rows),
            'items':[{'title':display(x['job']['title']),'file':x['file'],'frames':x['job']['frames']} for x in rows[:40]],
            'upload_phase':(book.get('active') or {}).get('phase','')}

def migrate(book):
    # The previous render checkpoint retains its exact identity and slot-free status.
    active=book.get('active')
    if active and active['phase']=='render':
        require(not book.get('making'),'Two render checkpoints. No files changed.')
        book['making']=active;book['active']=None;e.save(book)
    return book

def next_kind(book,q):
    done=[x for x in q['done'] if x.get('profile')==e.PROFILE and x.get('series') in ('mother','country')]
    if done:return v2.selected_kind('mother' if done[-1]['series']=='country' else 'country')
    return e.next_kind(book)

def maker(book,q):
    """No Google calls, upload slots, upload session, or uploads in this function."""
    active=book.get('making')
    if not active:
        if not q.get('job'):
            q['job']={'stage':'writing','series':next_kind(book,q),'tries':0};ap.persist(q)
        if q['job']['stage']!='ready':
            require(q['job']['stage'] in ('writing','script','mix'),'Unexpected production stage.')
            with e.topic_history(book):
                if ap.request(q,ap.film.find_ffmpeg(),yield_wait=True) is False:return False
        job=q['job'];story=e.validate(job)
        quality.preflight(job)
        pub.ensure_new(book,job)
        require(not ap.duplicate(job,q),'Already produced locally. Retained for review.')
        dest=e.output(job)
        require(not dest.exists() and not e.plain(dest.with_suffix('.json')).exists(),
                'Destination already exists. No old MP4 adopted.')
        active=book['making']=dict(phase='render',job=job,channel=None,file=ap.relative(dest),topic=story.get('topic'))
        e.save(book)
    if active['phase']=='render':e.render(book,q,field='making')
    active=book['making']
    require(active['phase']=='ready','Unexpected production checkpoint.')
    # Complete the existing visual review now; upload reuses the cached result.
    quality.check_video(active)
    e.check_local(active)
    require(all(x['job']['digest']!=active['job']['digest'] for x in book.get('pending',[])),'Already queued.')
    book.setdefault('pending',[]).append(active);book['making']=None;e.save(book)
    ap.say('LOCAL QUEUE READY |',display(active['job']['title']),'|',active['file'])
    return True

def release(book,q):
    """Only completed queue entries; never call the generator or renderer."""
    if not book.get('active') and not book.get('pending') and book.get('making') and book['making']['phase']=='ready':
        maker(book,q)  # only commits a technically verified ready checkpoint; no render or generation
    if not book.get('active'):
        if not book.get('pending'):return False
        first=book['pending'][0]
        e.validate(first['job']);e.check_local(first)
        pub.ensure_new(book,first['job'],first['sha256'])
        # Bind only to the currently authorized channel for this profile.
        _,_,channel=accounts.authorize()
        require(first.get('channel') in (None,channel),'Queued video belongs to another channel. Retained.')
        active=dict(first,channel=channel)
        book['active']=active;book['pending']=book['pending'][1:];e.save(book)
    active=book['active']
    require(active['phase'] in ('ready','sending','accepted','verified'),'Unfinished render is not releasable.')
    if active['phase']=='ready':
        until=v2.read('intelligent-review-wait.json',{}).get('until',0)
        if until>time.time():raise v2.Hold('Saved Codex reviewer allowance wait',max(3,int(until-time.time())+1))
        # Avoid invoking the reviewer while uploads are manually held.
        v2.before_upload(active)
    if active['phase'] in ('ready','sending'):e.upload(book)
    if active['phase']=='accepted':e.verify(book,cooperative=True)
    if active['phase']=='verified':e.cleanup(book,q)
    require(not book['active'],'Incomplete upload. Local checkpoint retained.')
    return True

def ready_to_release(book):
    return bool(book.get('active') and book['active']['phase']!='render' or book.get('pending') or book.get('making') and book['making']['phase']=='ready')

def wait_state():return v2.read('production-modes-wait.json',{})
def set_wait(side,until):
    info=wait_state();info[side]=until;v2.write('production-modes-wait.json',info)
def deadline(side):
    return max(0,wait_state().get(side,0),youtube_wait.until() if side=='release' else 0,
               v2.read('intelligent-review-wait.json',{}).get('until',0) if side=='make' else 0)

def maintenance(mode):
    v2.daily_backup()
    try:
        if time.time()-v2.read('adaptive-last-cleanup.json',{}).get('at',0)>=86400:adaptive.cleanup()
    except (OSError,ValueError,Problem,KeyError):pass
    if mode=='both':
        # Only optional learning/trends in combined mode; they must not prevent local work.
        try:
            v2.update_learning()
            if production.settings()['trends']:production.refresh_trends()
        except (Problem,*NETWORK):pass

def attempt(side,book,q,failures):
    try:
        ap.say('MODE WORK |',side)
        ok=maker(book,q) if side=='make' else release(book,q)
        failures[side]=0
        if ok:
            set_wait(side,0)
            if v2.settings()['backup']:v2.daily_backup(force=True)
        return ok
    except v2.Hold as exc:
        delay=exc.seconds;ap.say('MODE HOLD |',LABELS[side],'|',exc.reason,'| Retry in',delay,'s')
    except ap.writer.Limited as exc:
        delay=exc.seconds or 900
        v2.write('intelligent-review-wait.json',{'until':time.time()+delay})
        ap.say('MODE HOLD |',LABELS[side],'| Codex allowance | Retry in',delay,'s')
    except ap.dyn.Retry as exc:
        delay=exc.seconds;ap.say('MODE HOLD |',LABELS[side],'| Source or reviewer waiting',delay,'s')
    except quality.Reject as exc:
        book,q=e.load(),ap.state()
        if not v2.settings()['auto_quarantine']:
            raise Problem('Quality check rejected this video. Local files retained: '+str(exc)[:180]) from None
        v2.archive_target(book,q,'quarantine',field='making' if side=='make' or not book.get('active') else 'active',reason=str(exc))
        ap.say('V2 QUALITY REJECTED |',str(exc)[:160],'| Work archived and kept')
        delay=30
    except Problem as exc:
        if side=='release' and youtube_wait.limited(exc):
            until=youtube_wait.remember()
            ap.say('YOUTUBE LIMIT WAIT | Saved local queue | next upload attempt in',round(until-time.time()),'seconds')
            return False
        if side=='release' and ('Google request failed (HTTP 5' in str(exc) or 'YouTube upload HTTP 5' in str(exc) or 'Processing is still pending.' in str(exc)):
            failures[side]+=1;delay=min(900,30*2**min(failures[side]-1,5))
            ap.say('CONNECTION WAIT | Release checkpoint retained | retry in',delay,'s')
        elif side=='release' and any(x in str(exc).lower() for x in ('authorization','google sign-in','grant','permission','http 401','http 403','codex login','youtube account changed','access token','oauth')):
            # Do not rotate accounts, bypass platform controls, or discard a queued video.
            delay=900;ap.say('MODE HOLD | Release needs connection or permission check | Local files retained')
        else:raise
    except NETWORK:
        failures[side]+=1;delay=min(900,30*2**min(failures[side]-1,5))
        ap.say('CONNECTION WAIT |',LABELS[side],'| retry in',delay,'s')
    except (subprocess.CalledProcessError,subprocess.TimeoutExpired,RuntimeError) as exc:
        if isinstance(exc,RuntimeError) and str(exc)!='Shot interrupted. Completed shots remain in the local cache.':raise
        failures[side]+=1
        if failures[side]>3:raise Problem('Repeated local process failure; checkpoints retained. Check FFmpeg, voice and storage.') from None
        delay=min(600,60*failures[side]);ap.say('V2 RECOVERY |',LABELS[side],'| retry in',delay,'s')
    set_wait(side,time.time()+max(3,delay))
    return False

def worker(mode,count=None):
    require(mode in MODES,'Unknown production mode.')
    ap.say('PRODUCTION MODE |',LABELS[mode],'| 1080x1920 | 24 fps')
    if mode!='make':pub.notice()
    accounts.use_selected()
    ap.settings()
    v2.recover_archive()
    migrate(e.load())
    done=0;failures={'release':0,'make':0};last_idle=''
    last_maintenance=0
    while count is None or done<count:
        ap.stop()
        require(not pub.load()['active'],'Resolve the old 720p Publisher job first.')
        if time.time()-last_maintenance>=3600:
            maintenance(mode);last_maintenance=time.time()
        book,q=e.load(),ap.state()
        if mode!='make' and ready_to_release(book) and deadline('release')<=time.time():
            if attempt('release',book,q,failures):
                done+=1;last_idle='';ap.wait(time.time()+3);continue
            book,q=e.load(),ap.state()
        if mode!='release' and deadline('make')<=time.time() and ap.free()>=ap.RESERVE and (q.get('job') or {}).get('until',0)<=time.time():
            if attempt('make',book,q,failures):
                if mode=='make':done+=1
                last_idle='';ap.wait(time.time()+3);continue
        book,q=e.load(),ap.state()
        note=('Waiting for local completed videos' if mode=='release' and not ready_to_release(book) else
              'Storage reserve reached; keeping files' if mode!='release' and ap.free()<ap.RESERVE else
              'Waiting at saved quota, quality or network checkpoint')
        if note!=last_idle:ap.say('MODE WAIT |',note);last_idle=note
        ap.wait(time.time()+10)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=MODES)
    args=parser.parse_args()
    os.chdir(ap.ROOT)
    require(os.name=='nt','Use your Windows project.')
    for p in (ap.DATA,ap.DATA/'runner.lock'):e.plain(p)
    with ap.exclusive():
        for p in (ap.STOP,ap.STATE,e.SESSION,ap.film.OUT,ap.film.TEMP):e.plain(p)
        worker(args.mode)

if __name__=='__main__':
    try:main()
    except (KeyboardInterrupt,ap.StopRequested):print('STOPPED | All queue checkpoints retained.',flush=True)
    except (Problem,ValueError,RuntimeError) as exc:sys.exit('PAUSED | '+display(exc))
    except Exception as exc:sys.exit('PAUSED | '+type(exc).__name__+' | Saved files retained. Check Activity.')
