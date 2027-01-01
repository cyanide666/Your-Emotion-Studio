"""Your Emotion 3D. Unattended vertical 1080p production, YouTube scheduling and local cleanup."""
import argparse
from contextlib import contextmanager
from datetime import timedelta
import hashlib
import http.client
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import time
import urllib.error

import autopilot as ap
import ye_publish as pub
import ye_youtube as yt
import ye_upload_wait as youtube_wait
import ye_shots1080 as shots
from ye_youtube import Problem, require, display

LOG = ap.DATA / 'auto1080.json'
SESSION = pub.PRIVATE / 'youtube-1080-session.dpapi'
FLAGS = {'selfDeclaredMadeForKids': False, 'containsSyntheticMedia': True}
PROFILE = 'your-emotion-1080x1920-v1'
say = ap.say


def plain(path):
    """Reject links, junctions and reparse points anywhere along a managed path."""
    require(path.is_absolute() and path == path.resolve(), 'Unexpected redirected path. Files retained.')
    for part in (path, *path.parents):
        if part == part.parent:
            break
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info,'st_file_attributes',0) & 0x400,
                'Redirected folder or file. Files retained.')
    return path


def load():
    plain(LOG)
    data = ap.read(LOG) if LOG.exists() else {'profile':PROFILE, 'active':None, 'receipts':[]}
    require(data.get('profile') == PROFILE and isinstance(data['receipts'],list),
            'Unknown Full HD log. No automatic changes.')
    if data['active']:
        require(data['active']['phase'] in ('render','ready','sending','accepted','verified'),
                'Unexpected job state. Files retained.')
    pending=data.get('pending',[])
    require(isinstance(pending,list) and all(isinstance(x,dict) and x.get('phase')=='ready' and isinstance(x.get('job'),dict) and x.get('sha256') and x.get('identity') for x in pending),
            'Invalid local video queue. Files retained.')
    making=data.get('making')
    require(making is None or isinstance(making,dict) and making.get('phase') in ('render','ready') and isinstance(making.get('job'),dict),
            'Invalid production checkpoint. Files retained.')
    jobs=[x['job']['digest'] for x in [data['active'],making,*pending] if x]
    require(len(jobs)==len(set(jobs)),'Duplicate production queue identity. Files retained.')
    return data


def save(book):
    ap.save(plain(LOG),book)


from . import accounts, calendar, intelligence as v2, quality, production, rights, adaptive
check_dates=calendar.choose


def next_kind(book):
    original=('mother' if book['receipts'][-1]['series']=='country' else 'country') if book['receipts'] else ap.next_kind()
    return v2.selected_kind(original)


@contextmanager
def topic_history(book):
    # The old topic chooser sees only MP4 files on disk. Include uploaded editions too.
    old = ap.explainers.brief
    def rotate(root):
        topics = ap.explainers.TOPICS
        past = {}
        seen = set()
        local = [m for _,m in ap.series.completed(root)]
        for m in local + book['receipts']:
            t,ed = m.get('topic'),m.get('edition')
            if ed and ed not in seen and t in topics:
                seen.add(ed)
                past[t]=len(seen)
        key=min(topics,key=lambda k:past.get(k,0))
        spec=topics[key]
        return key,{k:d for k,(n,d) in ap.explainers.SHOTS.items() if n in spec['modes']},spec
    ap.explainers.brief=rotate
    try:
        yield
    finally:
        ap.explainers.brief=old


def render_key(job):
    require(job['series'] in ('mother','country','custom') and re.fullmatch('[0-9a-f]{64}',job['digest']),
            'Invalid job identity.')
    return hashlib.sha256((PROFILE+'|'+job['digest']).encode('ascii')).hexdigest()


def output(job):
    name=job['series']+'-1080x1920-ye-'+render_key(job)[:20]+'.mp4'
    return plain(ap.ROOT/'output'/name)


def report(job):
    dest=output(job)
    meta=ap.read(plain(dest.with_suffix('.json')))
    expected={'autopilot_digest':render_key(job),'project':job['path'],'fps':24,'width':1080,'height':1920,
              **{k:job[k] for k in ('series','edition','title','frames')}}
    require(all(meta.get(k)==v for k,v in expected.items()) and Path(meta['file'])==dest,
            'The render report does not match this 1080p output.')
    return meta


def identity(st):
    require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and 0<st.st_size<=256*1024**2,
            'Expected a single unlinked copy of a regular Short. Files retained.')
    return [str(st.st_dev),str(st.st_ino),st.st_size,st.st_mtime_ns]


def check_local(active):
    path=output(active['job'])
    require(active['file']==ap.relative(path) and active['identity']==identity(path.stat()),
            'Local MP4 identity changed. File retained.')
    report(active['job'])
    return path


def check_video(path,job):
    ff=ap.film.find_ffmpeg()
    ap.film.verify(ff,path,job['frames'])
    proc=subprocess.run([ff,'-nostdin','-hide_banner','-i',str(path)],capture_output=True,
                        encoding='utf8',errors='replace',timeout=45)
    require(re.search(r'Video: h264[^\r\n]*\b1080x1920\b[^\r\n]*\b24(?:\.0+)? fps\b',proc.stderr),
            'Expected an actual 1080x1920 H.264 stream at 24 fps. Nothing uploaded.')


def validate(job):
    require(0<job['frames']<=24*180,'Not a Short. Too long for this worker.')
    story=pub.validate_job(job)
    pub.validate_text(job['title'],pub.description(story))
    return story


def publication_flags(project):
    # Only newly mixed native cartoons without AI-generated music qualify.
    # Unknown or previously mixed audio stays at the conservative default.
    from . import disclosure
    flags=dict(FLAGS)
    if disclosure.eligible(project,ap.film.ACTIONS):flags['containsSyntheticMedia']=False
    return flags


def start_job(book,q):
    if not q['job'] or q['job']['stage']!='ready':
        accounts.authorize()
        ap.stop()
        ap.space()
        if not q['job']:
            q['job']=v2.new_writing_job(next_kind(book))
            ap.persist(q)
        require(q['job']['stage'] in ('writing','script','mix'),'Unexpected Autopilot job.')
        # Changing a login manually must not clear an existing usage cooldown.
        with topic_history(book):
            ap.request(q,ap.film.find_ffmpeg())
    job=q['job']
    story=validate(job)
    quality.preflight(job)
    pub.ensure_new(book,job)
    require(not ap.duplicate(job,q),'Already produced locally. No duplicate or old movie will be sent.')
    dest=output(job)
    require(not dest.exists() and not plain(dest.with_suffix('.json')).exists(),
            'This destination already existed. No old MP4 will be selected.')
    _,channel,slot=check_dates(book,job['title'])
    v2.check_horizon(slot)
    say('NEXT SLOT |',pub.local_time(slot),'| tentative')
    book['active']=dict(phase='render',job=job,channel=channel,file=ap.relative(dest),topic=story.get('topic'))
    save(book)


def render(book,q,field='active'):
    active=book[field]
    job=active['job']
    dest=output(job)
    require(active['file']==ap.relative(dest),'Output identity differs. No render.')
    validate(job)
    say('REUSING SAVED MIX |',display(job['title']),'| %.2fs'%(job['frames']/24))
    if not (dest.is_file() and plain(dest.with_suffix('.json')).is_file()):
        require(q['job']==job,'Queue changed while rendering.')
        ap.stop()
        ap.space()
        node,ff=ap.film.setup()
        obj=validate(job)
        adaptive.preview(obj,job,node)
        key=render_key(job)
        cache=plain(ap.film.TEMP/'autopilot'/'shots1080'/key[:20])
        require(not dest.exists() or (cache/'started.json').is_file(),'Untracked movie already exists.')
        created=shots.render_cached(obj,ap.film.project_path(job['path']),dict(job,digest=key),ff,node,
                                    adaptive.worker_count(),ap.space,ap.stop)
        require(created==dest,'Unexpected output path.')
    meta=report(job)
    check_video(dest,job)
    if meta.get("render_profile")==adaptive.PROFILE:
        adaptive.metrics(job,meta)
        adaptive.thumbnail(dest,validate(job),job,ap.film.find_ffmpeg())
    ident=identity(dest.stat())
    digest=ap.checksum(dest)
    pub.ensure_new(book,job,digest)
    row={k:job[k] for k in ('title','edition','series','hook','body','digest')}
    row.update(file=ap.relative(dest),topic=active['topic'],profile=PROFILE,sha256=digest,identity=ident)
    if job['series']=='custom':row.update(custom_topic=job['custom_topic'],custom_style=job['custom_style'])
    saved=[m for m in q['done'] if m.get('digest')==job['digest']]
    if not saved:
        require(q['job']==job,'Queue no longer matches this video.')
        q['done'].append(row)
        q['job']=None
        ap.persist(q)
    else:
        require(saved==[row] and not q['job'],'Conflicting Autopilot receipt. File retained.')
    active.update(phase='ready',sha256=digest,identity=ident)
    save(book)
    shots.release(render_key(job))
    say('FULL HD VERIFIED |',dest)


def content(active):
    data=check_local(active).read_bytes()
    require(hashlib.sha256(data).hexdigest()==active['sha256'],'Local video changed. Nothing sent.')
    return data


def channel_access(active):
    access,playlist,channel=accounts.authorize()
    require(channel==active['channel'],'YouTube account changed. Local video retained.')
    return access,playlist


def upload(book):
    """Journal the session before the first file byte. Retry only within that session."""
    active=book['active']
    job=active['job']
    pub.ensure_new(book,job,active['sha256'])
    resume=active['phase']=='sending'
    if not resume:
        quality.check_video(active)
        rights.audit(job)
        v2.before_upload(active)
    data=content(active)
    if resume:
        access,_=channel_access(active)
        saved=yt.stored(plain(SESSION))
        require(saved['binding']==pub.binding(active),'Saved upload differs. No new upload started.')
        location=saved['url']
        say('RESUMING SAME YOUTUBE SESSION |',display(job['title']))
    else:
        require(active['phase']=='ready','Unexpected transfer state.')
        story=validate(job)
        access,channel,slot=check_dates(book,job['title'])
        require(channel==active['channel'],'Selected channel changed. No upload.')
        v2.check_horizon(slot)
        desc,tags=v2.seo(story,pub.description(story))
        meta=pub.metadata(job['title'],desc,publication_flags(story),'SCHEDULE',slot)
        meta['snippet']['tags']=tags
        active['meta']=meta
        pub.show_meta(meta)
        v2.before_upload(active)
        pub.guard(meta)
        location=yt.begin(access,meta,len(data))
        yt.save_binding(plain(SESSION),dict(url=location,binding=pub.binding(active)))
        active['phase']='sending'
        save(book)
    def before_bytes():
        ap.stop()
        pub.guard(active['meta'])
        if resume:
            fresh,playlist=channel_access(active)
            busy,dup,_=calendar.inventory(fresh,playlist,active['channel'],job['title'])
            stamp=yt.timestamp(active['meta']['status']['publishAt'])
            require(not dup and not calendar.same_day_full(stamp,busy),'Title or time is in use. Check Studio.')
            pub.guard(active['meta'])
    ident=yt.transfer(access,location,data,resume,before_bytes,pub.resume_delay)
    require(not any(r['id']==ident for r in book['receipts']),'Video ID already recorded. Stopping.')
    active.update(phase='accepted',id=ident)
    save(book)
    say('YOUTUBE ID SAVED |',ident,'| Waiting for processing and schedule verification')


def status(active,access):
    ident=active['id']
    require(re.fullmatch(yt.ID_PATTERN,ident),'Invalid video ID.')
    fields='items(id,snippet(channelId,title,publishedAt),status(privacyStatus,publishAt,uploadStatus,selfDeclaredMadeForKids))'
    data=yt.request(yt.VIDEOS,access=access,params=dict(id=ident,part='snippet,status',fields=fields))
    rows=data.get('items',[])
    if not rows:return 'missing'
    require(len(rows)==1 and rows[0]['id']==ident,'Different video ID. Local file retained.')
    row=rows[0]
    sn,st=row['snippet'],row['status']
    require(sn['channelId']==active['channel'] and sn['title']==active['job']['title'],
            'Different channel or title. Local file retained.')
    require(st.get('selfDeclaredMadeForKids',False) is False,'Audience setting differs. Review in Studio.')
    target=yt.timestamp(active['meta']['status']['publishAt'])
    result=st.get('uploadStatus')
    require(result not in ('rejected','failed','deleted'),'Video failed or was rejected. Local file retained.')
    if st.get('privacyStatus')=='private':
        if not st.get('publishAt'):return 'unconfirmed'
        require(yt.timestamp(st['publishAt'])==target,'Wrong YouTube time. Check Studio. Local MP4 kept.')
        if target<=pub.now():return 'unconfirmed'
    elif st.get('privacyStatus')=='public' and target<=pub.now():
        # A machine may have been switched off after YouTube accepted the upload.
        require(sn.get('publishedAt') and abs((yt.timestamp(sn['publishedAt'])-target).total_seconds())<120,
                'Public release time differs. Local file retained.')
    else:return 'unconfirmed'
    return 'processed' if result=='processed' else 'processing'


def verify(book,cooperative=False):
    active=book['active']
    access,_=channel_access(active)
    for i in range(36):
        ap.stop()
        if i and i%12==0:access,_=channel_access(active)
        result=status(active,access)
        if result=='processed':
            active.update(phase='verified',checked=pub.now().isoformat())
            save(book)
            say('YOUTUBE PROCESSED AND VERIFIED |',yt.HANDLE,'|',
                pub.local_time(yt.timestamp(active['meta']['status']['publishAt'])))
            say('STUDIO | https://studio.youtube.com/video/'+active['id']+'/edit')
            return
        if cooperative:
            raise v2.Hold('YouTube processing or schedule confirmation pending; checking the same ID',30 if result=='processing' else 60)
        if result!='processing' and i>=5:
            raise Problem('YouTube has not confirmed the schedule. Check Studio. MP4 kept, retry checks this ID only.')
        delay=min(60,5+5*i)
        say('YOUTUBE |',result,'| Checking again in',delay,'seconds | Local MP4 retained')
        ap.wait(time.time()+delay)
    raise Problem('Processing is still pending. MP4 kept. Restart to check the same ID without another upload.')


def delete_windows(path,active):
    """Hash and mark the same exclusive Windows handle for deletion, without using the Recycle Bin."""
    import ctypes as ct
    from ctypes import wintypes as w
    import msvcrt
    api=ct.WinDLL('kernel32',use_last_error=True)
    api.CreateFileW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,w.LPVOID,w.DWORD,w.DWORD,w.HANDLE]
    api.CreateFileW.restype=w.HANDLE
    api.CloseHandle.argtypes=[w.HANDLE]
    api.CloseHandle.restype=w.BOOL
    api.SetFileInformationByHandle.argtypes=[w.HANDLE,ct.c_int,w.LPVOID,w.DWORD]
    api.SetFileInformationByHandle.restype=w.BOOL
    # GENERIC_READ | DELETE, deny sharing, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT.
    handle=api.CreateFileW(str(path),0x80010000,0,None,3,0x00200000,None)
    if handle==ct.c_void_p(-1).value:raise ct.WinError(ct.get_last_error())
    try:
        fd=msvcrt.open_osfhandle(handle,os.O_RDONLY|os.O_BINARY)
    except BaseException:
        api.CloseHandle(handle)
        raise
    with os.fdopen(fd,'rb') as f:
        st=os.fstat(f.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_nlink==1 and st.st_size==active['identity'][2],
                'Unexpected file at cleanup. No deletion.')
        require(hashlib.file_digest(f,'sha256').hexdigest()==active['sha256'],'File changed. Local MP4 kept.')
        flag=ct.c_ubyte(1)
        if not api.SetFileInformationByHandle(handle,4,ct.byref(flag),ct.sizeof(flag)):
            raise ct.WinError(ct.get_last_error())


def cleanup(book,q):
    active=book['active']
    require(active['phase']=='verified' and active.get('checked'),'No verified record. No deletion.')
    job=active['job']
    dest=output(job)
    rows=[r for r in q['done'] if r.get('digest')==job['digest']]
    require(len(rows)==1 and rows[0].get('profile')==PROFILE and rows[0]['file']==ap.relative(dest)
            and rows[0]['sha256']==active['sha256'] and rows[0]['identity']==active['identity'],
            'Render history and upload disagree. Local MP4 kept.')
    stamp=active['meta']['status']['publishAt']
    receipt=dict(id=active['id'],digest=job['digest'],sha256=active['sha256'],edition=job['edition'],
                 title=job['title'],series=job['series'],topic=active['topic'],slot=stamp,
                 checked=active['checked'],processed=True,local='absent')
    if job['series']=='custom':receipt.update(custom_topic=job['custom_topic'],custom_style=job['custom_style'])
    require(load()['active']==active,'Verification record not on disk. MP4 retained.')
    if dest.exists():
        check_local(active)
        access,_=channel_access(active)
        require(status(active,access)=='processed','YouTube status changed. Local video kept.')
        receipt['local']='retained'
        say('LOCAL MP4 RETAINED |',dest.name)
    book['receipts'].append(receipt)
    book['active']=None
    save(book)
    plain(SESSION).unlink(missing_ok=True)
    say('COMPLETED |',display(job['title']),'|',pub.local_time(yt.timestamp(stamp)))


def cycle(book,q):
    ap.stop()
    require(not pub.load()['active'],'A 720p Publisher job is still pending. The new mode will not take it over.')
    if not book['active']:start_job(book,q)
    if book['active']['phase']=='render':render(book,q)
    if book['active']['phase'] in ('ready','sending'):upload(book)
    if book['active']['phase']=='accepted':verify(book)
    if book['active']['phase']=='verified':cleanup(book,q)
    require(not book['active'],'Incomplete transfer. Stopped.')


def banner():
    say('YOUR EMOTION |',yt.HANDLE,'| 1080x1920 | 24 fps | English | General audience | AI disclosure by content type')
    say('AUTOMATIC | Private upload -> PUBLIC at selected configured local times | Optional preview approval')
    say('After verified processing and schedule, retain your local MP4.')
    say('Original story, soundtrack, captions and receipts stay on disk. Ctrl+C stops future work.')


def plan(book,q):
    banner()
    active=book['active']
    if active:
        say('IN PROGRESS |',active['phase'].upper(),'|',display(active['job']['title']))
        if active.get('id'):say('YouTube ID |',active['id'])
        if active.get('meta'):pub.show_meta(active['meta'])
    else:
        job=q.get('job')
        if job and job['stage']=='ready':
            validate(job)
            say('QUEUED |',display(job['title']),'| %.2fs'%(job['frames']/24))
        else:say('NEXT TYPE |',job['series'] if job else next_kind(book))
        _,_,slot=check_dates(book,(job or {}).get('title'))
        say('PROPOSED SLOT |',pub.local_time(slot),'| Not reserved')
    say('FULL HD RECEIPTS |',len(book['receipts']))
    say('NO RENDER | NO UPLOAD | NO DELETION')


def worker(count):
    # Legacy CLI/launcher still works and uses the same queue.
    from . import modes
    modes.worker('both',count)
