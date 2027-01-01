"""Local queues for Your Emotion 3D. Preparing an existing project never starts a render."""
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess as sp
import sys
import time
import uuid
import wave

import render as film
import series
import storymaker as sm
import cast_engine as cast
import explainers
import soundtrack
import ye_writer as writer
import ye_fresh as fresh
import ye_dynamic as dyn
import ye_segments as segments
from ye_segments import save, checksum

ROOT=film.ROOT
DATA=ROOT/'autopilot-data'
STATE=DATA/'queue.json'
STOP=DATA/'stop.request'
RESERVE=10
GIB=1024**3
say=film.say
read=film.read
check=film.check

class StopRequested(Exception):
    pass

def stop():
    if STOP.exists():
        STOP.unlink(missing_ok=True)
        raise StopRequested()

@contextmanager
def exclusive():
    DATA.mkdir(exist_ok=True)
    with (DATA/'runner.lock').open('a+b') as f:
        if f.tell()==0:
            f.write(b'0')
            f.flush()
        f.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError('Another Autopilot is active. Use status instead.') from exc
        yield  # closing the descriptor also releases the OS lock after a crash

def state():
    data=read(STATE) if STATE.exists() else {'version':1,'job':None,'done':[]}
    check(data.get('version')==1 and isinstance(data.get('done'),list),'Unrecognized queue. Original preserved.')
    return data

def persist(data):
    save(STATE,data)

def relative(path):
    return path.resolve().relative_to(ROOT).as_posix()

def free():
    return shutil.disk_usage(ROOT).free/GIB

def space():
    while free()<RESERVE:
        say(f'STORAGE PAUSE | {free():.2f} GiB free | need {RESERVE} GiB. Rechecking in 60 seconds.')
        wait(time.time()+60)

def wait(deadline):
    while True:
        stop()
        remaining=deadline-time.time()
        if remaining<=0:return
        time.sleep(min(3,remaining))

def normalized(t):
    return ' '.join(re.findall(r'[a-z0-9]+',t.lower().replace('’','').replace("'","")))

def identity(script):
    words=[x['text'] for x in script['lines']]
    key=hashlib.sha256(normalized(' '.join(words)).encode()).hexdigest()
    item=dict(title=script['title'],edition=script.get('edition'),series=script.get('series'),
                hook=words[0],body=key)
    if fresh.is_fresh(script.get('topic')) or dyn.is_dynamic(script.get('topic')):item['topic']=script['topic']
    if script.get('series')=='custom':item.update(custom_topic=script['custom_topic'],custom_style=script['custom_style'])
    return item

def history(data):
    records=list(data['done'])
    known={r.get('edition') for r in records if r.get('edition')}
    for video,meta in series.completed(ROOT):
        if meta.get('edition') and meta['edition'] in known:continue
        item={'title':meta.get('title',''),'edition':meta.get('edition'),'file':relative(video),
              'series':meta.get('series')}
        try:
            project=film.project_path(meta['project'])
            obj=read(project)
            for loc in (project.parent,film.project_path(obj['captions']).parent):
                source=loc/'story.json'
                if source.is_file():
                    item.update(identity(read(source)))
                    break
        except (ValueError,KeyError,IndexError,TypeError,OSError,AttributeError):
            pass
        if isinstance(item['title'],str) and item['title']:
            records.append(item)
    return records

def duplicate(item,data):
    for old in reversed(history(data)):
        if ((item.get('topic') and item['topic']==old.get('topic')) or
            (item['edition'] and item['edition']==old.get('edition')) or
            item['body']==old.get('body') or
            normalized(item['title'])==normalized(old.get('title') or '') or
            normalized(item['hook'])==normalized(old.get('hook') or '')):
            return old
    return None

def inspect_project(path):
    path=film.project_path(path)
    check(path.name=='project.json' and path.parent.parent==film.TEMP,
          'Expected work/<preview>/project.json inside the current project.')
    obj=read(path)
    check(obj.get('series') in ('country','mother','custom') and isinstance(obj.get('edition'),str)
          and obj['edition'],'Expected a story preview with its edition.')
    seq=film.schedule(obj['shots'])
    audio=film.project_path(obj['audio'])
    subs=film.project_path(obj['captions'])
    check(audio.is_relative_to(film.TEMP) and subs.is_relative_to(film.TEMP)
          and audio.suffix.lower()=='.wav' and re.fullmatch(r'work/[a-zA-Z0-9_-]+/words\.ass',relative(subs)),
          'Project must use its saved local WAV and ASS captions.')
    check('Dialogue:' in subs.read_text(encoding='utf-8-sig'),'No dialogue in subtitle file.')
    with wave.open(str(audio),'rb') as f:
        check(f.getframerate()==48000 and f.getnchannels() in (1,2) and f.getsampwidth()==2
              and f.getnframes()==len(seq)*2000,'Audio timing differs from the project. Original preserved.')
        f.setpos(f.getnframes()-1)
        check(len(f.readframes(1))==2*f.getnchannels(),'Truncated audio.')
    script_path=film.project_path(subs.parent/'story.json')
    script=sm.validate(read(script_path),list(film.ACTIONS))
    check(all(script.get(k)==obj.get(k) for k in ('series','edition','title','topic','source'))
          and len(script['lines'])==len(obj['shots']),'Saved story and project do not match.')
    dynamic=dyn.is_dynamic(script.get('topic'))
    if script['series']=='custom':check(dynamic,'Custom topics require validated dynamic scenes.')
    if fresh.is_fresh(script.get('topic')) or dynamic:
        series.validate(script,'explainer' if script['series']=='country' else script['series'],script['topic'])
    if dynamic:
        check(all(script.get(k)==obj.get(k) for k in ('country','source_id','subject','premise','setting','conflict','resolution','custom_topic','custom_style')),
              'Dynamic story metadata changed.')
    for line,shot in zip(script['lines'],obj['shots']):
        speaker=cast.speaker(line)
        act=line['action'] if dynamic else (fresh.voice_action(line,speaker) if fresh.is_fresh(script.get('topic')) else (line['action'] if speaker=='narrator' or line['action'] in explainers.SHOTS else 'say_'+speaker))
        if dynamic:check(line['scene']==shot.get('scene'),'Saved 3D shot differs from script.')
        check(act==shot['action'] and speaker==shot['speaker'],'Speech and shot order differ.')
    checks=[checksum(f) for f in (path,script_path,audio,subs,ROOT/'src'/'film.wasm',ROOT/'src'/'pixels.cjs')]
    if any(f[1]>=200 for f in seq):
        check(dynamic and all(f[1]>=200 for f in seq),'Invalid dynamic project.')
        checks.extend(checksum(ROOT/'src'/name) for name in ('film_dynamic.wasm','pixels_dynamic.cjs'))
    elif any(f[1]>=50 for f in seq):
        checks.extend(checksum(ROOT/'src'/name) for name in ('film_unique.wasm','pixels_unique.cjs'))
    if 'render_profile' in obj:
        check(obj['render_profile']=='smart-v4' and dynamic,'Unsupported render profile.')
        checks.extend(checksum(ROOT/'src'/name) for name in ('film_smart.wasm','pixels_smart.cjs'))
    digest=hashlib.sha256(('|'.join(checks)+'|720-v1').encode()).hexdigest()
    return obj,dict(stage='ready',path=relative(path),digest=digest,frames=len(seq),
                    audio=relative(audio),**identity(script))

def next_kind():
    return 'country' if series.next_mode(ROOT)=='explainer' else 'mother'

def plan(data):
    say(f'STORAGE | {free():.2f} GiB free | pause below {RESERVE} GiB')
    say('OUTPUT |',len(list(film.OUT.glob('*.mp4'))),'MP4 files |',len(data['done']),'Autopilot receipts')
    job=data['job']
    if job:
        say('QUEUE |',job['stage'].upper(),'|',job.get('title','Awaiting script'))
        say('TYPE |',job.get('series','unknown'))
        if job.get('stage')=='ready':
            say(f"SAVED AUDIO | {job['frames']/24:.2f}s | {job['frames']} frames | {job['audio']}")
            say('PLAN | 720x1280 | 24 fps | next after success:', 'mother' if job['series']=='country' else 'country')
            say('PREVIEW QUEUED')
        if job.get('until',0)>time.time():
            say('RETRY AFTER |',datetime.fromtimestamp(job['until']).isoformat(' ',timespec='seconds'))
    else:
        say('QUEUE EMPTY | Next story:',next_kind())
    say('YouTube upload and scheduling are off.')

def prepare(data,path):
    obj,item=inspect_project(path)
    if data['job'] and data['job'].get('digest')!=item['digest']:
        raise ValueError('A different job is pending. Use status. No queue entry replaced.')
    old=duplicate(item,data)
    if old:
        say('ALREADY RENDERED OR DUPLICATE |',old.get('file') or old['title'])
        if data['job']:
            data['job']=None
            persist(data)
        return
    data['job']=item
    persist(data)
    if item['series']!=next_kind():
        say('The selected preview has priority over automatic rotation.')
    say('AUDIO, CAPTIONS AND TIMING VERIFIED')

def settings():
    for f in (film.TEMP,film.TOOLS,film.OUT):f.mkdir(exist_ok=True)
    os.environ.update({k:str(film.TEMP) for k in ('TMP','TEMP','TMPDIR')})
    os.environ['PIP_CACHE_DIR']=str(film.TOOLS/'pip-cache')

def folder():
    f=film.TEMP/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8])
    f.mkdir()
    return f

def request(data,ff,*,yield_wait=False):
    job=data['job']
    if not job:
        from yeweb import intelligence as v2
        job=v2.new_writing_job(v2.selected_kind(next_kind()))
        data['job']=job
        persist(data)
    if job['stage']=='writing':
        job.setdefault('fresh_retries',0)
        cast.config()
        cast.runtime()
        while True:
            stop()
            from yeweb import intelligence as v2
            if v2.refresh_custom_writing(job):persist(data)
            if job.get('until',0)>time.time():
                say('STORY WAIT | Next attempt',datetime.fromtimestamp(job['until']).isoformat(' ',timespec='seconds'))
                if yield_wait:return False
                wait(job['until'])
            space()
            mode='explainer' if job['series']=='country' else job['series']
            draft=folder()
            say('STORY TYPE:',job['series'])
            try:
                script=writer.generate(draft,ROOT,list(film.ACTIONS),mode,history(data)+job.get('rejected',[]),retry_feedback=job.get('validation_feedback'),topic=job.get('custom_topic'),style=job.get('custom_style','fiction'))
            except writer.Limited as exc:
                job['tries']+=1
                seconds=exc.seconds or min(3600,900*2**min(2,job['tries']-1))
                job['until']=time.time()+seconds
                job['wait_reason']='Codex limit'
                persist(data)
                say('Codex limit reported.', 'Using reported wait.' if exc.seconds else 'Estimated backoff.')
                continue
            except dyn.Retry as exc:
                job['until']=time.time()+exc.seconds
                job['wait_reason']='Source / connection wait'
                persist(data)
                say('DISCOVERY WAIT |',str(exc),'| retry after',exc.seconds,'seconds')
                continue
            except fresh.Rejected as exc:
                job['fresh_retries']=job.get('fresh_retries',0)+1
                delay=min(1800,15*2**min(7,job['fresh_retries']-1))
                job['until']=time.time()+delay
                job['wait_reason']='Story quality retry'
                job['validation_feedback']=dyn.validation_feedback(exc)
                persist(data)
                say('UNIQUE STORY REJECTED |',str(exc),'| automatic retry in',delay,'seconds')
                continue
            who=identity(script)
            if duplicate(who,data):
                recent=job.setdefault('rejected',[])
                recent.append(who)
                persist(data)
                if dyn.is_dynamic(script.get('topic')):
                    job['until']=time.time()+min(1800,30*len(recent))
                    job['wait_reason']='Duplicate story retry'
                    persist(data)
                    say('Duplicate detected before speech. Waiting for another unique draft.')
                    continue
                if len(recent)%2:
                    say('Duplicate detected before speech. One new script attempt in 15 seconds.')
                    if yield_wait:
                        job['until']=time.time()+15;job['wait_reason']='Duplicate story retry';persist(data);return False
                    wait(time.time()+15)
                    continue
                raise RuntimeError('Two duplicate drafts. Stopped before audio or video. Review the last topic.')
            script_path=draft/'story.json'
            save(script_path,script)
            from yeweb import production,adaptive
            job={'stage':'script','script':relative(script_path),'script_hash':checksum(script_path),**who,'production_foley':production.settings()['foley']}
            selected=adaptive.profile_for(script.get('topic'))
            if selected:job['render_profile']=selected
            data['job']=job
            persist(data)
            from yeweb import live
            live.script_event(script)
            break
    if job['stage']=='script':
        stop()
        space()
        source=film.project_path(job['script'])
        check(checksum(source)==job['script_hash'],'Queued script was edited. Preserved.')
        script=read(source)
        # Durable script checkpoint before independent editorial/fact review.
        from yeweb import quality
        quality.script_check(script,source.parent)
        path=folder()
        obj=sm.narrate(script,path,ROOT,ff,list(film.ACTIONS))
        save(path/'dry.json',obj)
        job.update(stage='mix',dry=relative(path/'dry.json'))
        persist(data)
    if job['stage']=='mix':
        stop()
        space()
        obj=read(film.project_path(job['dry']))
        path=folder()
        from yeweb import production,disclosure
        obj=disclosure.mix_shorts(obj,path,ff,ai_music=production.settings()['ai_music'],
                                 use_foley=bool(job.get('production_foley') and dyn.is_dynamic(obj.get('topic'))))
        if job.get('render_profile')=='smart-v4':obj['render_profile']='smart-v4'
        save(path/'project.json',obj)
        _,item=inspect_project(path/'project.json')
        data['job']=item
        persist(data)

def process(data,node,ff,workers):
    job=data['job']
    if not job or job['stage']!='ready':
        raise ValueError('No ready preview. Use prepare or preview first.')
    path=film.project_path(job['path'])
    obj,current=inspect_project(path)
    check(current['digest']==job['digest'],'Queued assets have changed. Pausing before render.')
    old=duplicate(job,data)
    if old:
        say('ALREADY RENDERED OR DUPLICATE |',old.get('file') or old['title'])
        data['job']=None
        persist(data)
        return False
    stop()
    space()
    say('REUSING SAVED MIX |',job['title'])
    video=segments.render_cached(obj,path,job,ff,node,workers,space,stop)
    row={k:job[k] for k in ('title','edition','series','hook','body','digest')}|{'file':relative(video)}
    if job.get('topic'):row['topic']=job['topic']
    data['done'].append(row)
    data['job']=None
    persist(data)
    segments.release(job['digest'])
    return True

def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(errors='replace')
    os.chdir(ROOT)
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest='command',required=True)
    sub.add_parser('prepare',help='Check and queue existing audio. No Codex or render.').add_argument('path')
    sub.add_parser('park',help='Set aside the queued draft or preview without deleting any files.')
    sub.add_parser('status',help='Read the queue.')
    sub.add_parser('preview',help='Prepare one new script and soundtrack only if the queue is empty.')
    sub.add_parser('once',help='Finish only the queued audio. Never ask for a new story.')
    batch=sub.add_parser('run',help='Produce 720p Shorts continuously. Uses the signed-in Codex allowance for new scripts.')
    batch.add_argument('--count',type=int,help='Finish up to this many Shorts, including pending work.')
    sub.add_parser('stop',help='Request a graceful stop after the current stage or shot.')
    args=cli.parse_args()
    if args.command=='status':
        plan(state())
        return
    if args.command=='stop':
        DATA.mkdir(exist_ok=True)
        STOP.touch()
        say('STOP REQUESTED | Finish the active stage or shot.')
        return
    if args.command=='run' and args.count is not None and args.count<1:
        cli.error('Use a positive --count.')
    with exclusive():
        # The 720p legacy CLI must not replace an independent 1080p render checkpoint.
        from yeweb import engine
        book=engine.load()
        if book.get('making') or (book.get('active') or {}).get('phase')=='render':
            raise ValueError('A 1080p render checkpoint is pending. Resume in Studio; local files retained.')
        data=state()
        if args.command=='park':
            if data['job']:
                parked=DATA/'parked'/(uuid.uuid4().hex+'.json')
                save(parked,data['job'])
                say('SAVED ASIDE |',parked)
                if data['job'].get('path'):
                    say('To restore this preview, use prepare with',data['job']['path'])
                data['job']=None
                persist(data)
            else:
                say('QUEUE EMPTY')
            return
        if args.command=='prepare':
            prepare(data,args.path)
            plan(data)
            say('NO CODEX REQUEST | NO RENDER | NO UPLOAD')
            return
        STOP.unlink(missing_ok=True)
        if args.command=='once':
            if not data['job'] or data['job']['stage']!='ready':
                say('NO READY PREVIEW | No render started.')
                return
        if args.command=='preview' and data['job'] and data['job']['stage']=='ready':
            plan(data)
            say('REUSING SAVED MIX |',ROOT/data['job']['audio'])
            return
        settings()
        space()
        if args.command=='preview':
            request(data,film.find_ffmpeg())
            plan(data)
            say('AUDIO READY:',ROOT/data['job']['audio'])
            return
        node,ff=film.setup()
        workers=max(1,min(4,(os.cpu_count() or 4)-1))
        count=0
        while True:
            stop()
            space()
            if args.command=='run':
                request(data,ff)
            if not process(data,node,ff,workers):
                break
            count+=1
            if args.command=='once' or (args.count is not None and count>=args.count):
                break
            say('Next video in 10 seconds. Press Ctrl+C to stop.')
            wait(time.time()+10)
        say('AUTOPILOT FINISHED | New videos:',count)

if __name__=='__main__':
    try:main()
    except (StopRequested,KeyboardInterrupt):
        say('AUTOPILOT STOPPED | Queue and completed shots kept.')
    except (OSError,ValueError,KeyError,TypeError,IndexError,AttributeError,RuntimeError,
            wave.Error,EOFError,sp.SubprocessError) as exc:
        sys.exit('AUTOPILOT PAUSED | '+str(exc))
