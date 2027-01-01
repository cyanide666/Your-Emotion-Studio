"""Local publisher for Your Emotion's 720p Autopilot. The ZIP installer never starts a job."""
from datetime import datetime, timezone, timedelta
import argparse
import hashlib
import os
import re
import sys
import time
import urllib.error
import subprocess

import autopilot as ap
import ye_youtube as yt
from ye_youtube import require, Problem, display

LOG = ap.DATA/'publisher.json'
PRIVATE = ap.ROOT/'private'
SESSION = PRIVATE/'youtube-session.dpapi'
LEAD = timedelta(minutes=30)
say = ap.say


def now():
    return datetime.now(timezone.utc)


def save(state):
    ap.save(LOG,state)


def load():
    require(not LOG.is_symlink() and ap.DATA.resolve().parent==ap.ROOT, 'Unexpected publisher data path.')
    data=ap.read(LOG) if LOG.exists() else {'version':1,'active':None,'receipts':[]}
    require(data.get('version')==1 and isinstance(data.get('receipts'),list) and 'active' in data,
            'Unknown publisher format. Keep your receipts.')
    if data['active']:
        require(data['active']['stage'] in ('render','review','sending','accepted'),'Unknown pending transfer.')
    return data


def local_time(stamp):
    return stamp.astimezone(yt.DHAKA).strftime('%Y-%m-%d %H:%M ')+yt.ZONE_NAME


def authorize():
    require(PRIVATE.is_dir() and not PRIVATE.is_symlink() and PRIVATE.resolve().parent==ap.ROOT
            and not SESSION.is_symlink(),'Use Connections > Choose JSON in your own installation.')
    return yt.authorize(PRIVATE)


def check_dates(book,title):
    access,playlist,channel=authorize()
    busy,same,count=yt.inventory(access,playlist,channel,title)
    say('YOUTUBE VIDEOS CHECKED |',count)
    require(not same,'A matching title is already on the channel. Check Studio. No new upload.')
    for receipt in book['receipts']+book.get('retired',[]):
        if receipt.get('slot'):busy.add(yt.timestamp(receipt['slot']).date())
        require(not title or yt.title_key(receipt['title'])!=yt.title_key(title),
                'This title is already recorded locally.')
    return access,channel,yt.next_slot(busy,now()+LEAD)


def ensure_new(book,job,checksum=None):
    for old in book['receipts']+book.get('retired',[]):
        require(job['digest']!=old['digest'] and job['edition']!=old['edition'] and
                (not checksum or old['sha256']!=checksum),'This project or video is already recorded locally.')


def validate_job(job):
    require(job and job['stage']=='ready','No ready audio preview. Use Autopilot preview first.')
    story,actual=ap.inspect_project(ap.ROOT/job['path'])
    require(all(job.get(k)==v for k,v in actual.items()), 'Queued project, soundtrack or captions changed. Stopped.')
    return story


def expected(job):
    require(job['series'] in ('country','mother') and re.fullmatch('[a-f0-9]{64}',job['digest']),
            'Check the selected render identity.')
    filename=job['series']+'-720x1280-auto-'+job['digest'][:20]+'.mp4'
    dest=ap.film.OUT/filename
    require(dest.resolve().parent==ap.ROOT/'output' and not dest.is_symlink(),'Unexpected movie path.')
    return dest


def check_report(job):
    dest=expected(job)
    report=dest.with_suffix('.json')
    require(dest.is_file() and report.is_file() and not report.is_symlink(),'Expected the exact rendered MP4 and its report.')
    note=ap.read(report)
    checks={'autopilot_digest':job['digest'],'project':job['path'],'width':720,'height':1280,'fps':24,
            **{k:job[k] for k in ('edition','title','series','frames')}}
    require(all(note.get(k)==v for k,v in checks.items()) and ap.film.project_path(note['file'])==dest,
            'This MP4 report does not match the saved preview. No upload.')
    require(0<dest.stat().st_size<=256*1024*1024,'Expected a Short no larger than 256 MiB.')
    return dest


def job_info(job):
    say('SELECTED |',display(job['title']),'| %.2fs | %s | 720x1280 | 24 fps' % (job['frames']/24,job['series']))


def plan(book,queue):
    active=book['active']
    job=active['job'] if active else queue['job']
    if active:say('PUBLISHER STAGE |',active['stage'].upper())
    if active and active['stage'] in ('sending','accepted'):
        say('Existing upload pending. Check YouTube Studio. Use once to verify or resume only this session.')
        show_meta(active['meta'])
        if active.get('id'):say('VIDEO ID |',display(active['id']))
    elif job and job.get('stage')=='ready':
        validate_job(job)
        job_info(job)
        ensure_new(book,job)
        if active and active['stage']=='review':
            path=check_report(job)
            require(ap.checksum(path)==active['sha256'],'Saved MP4 changed. Check before retrying.')
            say('REUSE MP4 |',path)
        else:
            say('SAVED AUDIO |',job['audio'])
        _,_,slot=check_dates(book,job['title'])
        say('PROPOSED SLOT |',local_time(slot),'| Not reserved')
    else:
        say('No queued preview. Only run can request a new story.')
    say('VERIFIED RECEIPTS |',len(book['receipts']))
    say('SHORTS | One release per available day at 06:00 AM configured local')
    say('NO RENDER | NO UPLOAD | NO SCHEDULE CREATED')


def prepare(book,queue,batch):
    active=book['active']
    if not active:
        if not queue['job'] or queue['job']['stage']!='ready':
            if not batch:
                say('No ready audio or pending upload. No new story requested.')
                return None
            authorize()
            ap.stop()
            ap.space()
            ap.request(queue,ap.film.find_ffmpeg())
        job=queue['job']
        validate_job(job)
        ensure_new(book,job)
        check_dates(book,job['title'])
        require(not expected(job).exists() and not expected(job).with_suffix('.json').exists(),
                'Output existed before this job. No old MP4 will be picked.')
        if ap.duplicate(job,queue):
            raise Problem('This preview matches a completed local video. Existing output was left alone.')
        active={'stage':'render','job':job}
        book['active']=active
        save(book)
    job=active['job']
    story=validate_job(job)
    ensure_new(book,job)
    job_info(job)
    if active['stage']=='render':
        dest=expected(job)
        if not (dest.is_file() and dest.with_suffix('.json').is_file()):
            require(queue.get('job')==job,'The Autopilot queue changed. No different job was selected.')
            ap.space()
            node,ff=ap.film.setup()
            require(ap.process(queue,node,ff,max(1,min(4,(os.cpu_count() or 4)-1))),
                    'The renderer skipped a duplicate. No upload.')
        dest=check_report(job)
        # A crash can leave an exact report on disk before Autopilot updates its queue.
        rows=[row for row in queue['done'] if row.get('digest')==job['digest']]
        if not rows:
            require(queue.get('job')==job, 'Queue mismatch during render recovery.')
            ap.film.verify(ap.film.find_ffmpeg(),dest,job['frames'])
            queue['done'].append({k:job[k] for k in ('title','edition','series','hook','body','digest')}
                                 |{'file':ap.relative(dest)})
            queue['job']=None
            ap.persist(queue)
        else:
            require(len(rows)==1 and rows[0]['file']==ap.relative(dest),'Ambiguous render receipt.')
        active.update(stage='review',sha256=ap.checksum(dest))
        save(book)
    else:
        say('REUSING VERIFIED MP4 | No new render')
    dest=check_report(job)
    ensure_new(book,job,active['sha256'])
    require(ap.checksum(dest)==active['sha256'],'MP4 changed since creation. Stopped.')
    ap.film.verify(ap.film.find_ffmpeg(),dest,job['frames'])
    return dest,story


def description(story):
    import ye_fresh
    import ye_dynamic as dyn
    if dyn.is_dynamic(story.get('topic')):
        if story['series']=='custom':
            if story.get('custom_style')=='fiction':
                return 'An original fictional animated story by '+yt.TARGET+': '+story['subject']+'.'
            sid=story.get('source_id')
            require(story.get('custom_style')=='facts' and type(sid)==int and story['topic']=='dynamic-custom-fact-'+str(sid) and
                    story.get('source')=='https://en.wikipedia.org/?curid='+str(sid),'Invalid custom explainer source.')
            return 'An original animated explainer by '+yt.TARGET+'. Illustration, not real footage.\nSource: '+story['source']
        if story['series']=='mother':
            return 'An original fictional animated story by '+yt.TARGET+': '+story['subject']+'.'
        sid=story.get('source_id')
        require(type(sid)==int and story['topic']=='dynamic-fact-'+str(sid) and
                story.get('source')=='https://en.wikipedia.org/?curid='+str(sid),'Invalid discovered source.')
        return 'An original animated explainer by '+yt.TARGET+'. Illustration, not real footage.\nSource: '+story['source']
    spec=ye_fresh.CATALOG.get(story.get('topic'))
    if spec and spec['series']=='mother':
        return 'An original animated story by '+yt.TARGET+': '+spec['label']+'. This story is fictional.'
    if story['series']=='mother':
        return 'An original animated story about a mother and her grown child. This story is fictional.'
    source=story.get('source')
    topic=ap.explainers.TOPICS.get(story.get('topic'),{})
    require(source and source==topic.get('source'),'Check the source of this explainer before uploading.')
    return 'An animated explainer by '+yt.TARGET+'.\nSource: '+source


def validate_text(title,desc):
    require(0<len(title)<=100 and title.strip() and yt.title_key(title) and len(desc.encode('utf8'))<=5000,
            'Use a title of 1-100 characters and a description of at most 5,000 UTF-8 bytes.')
    require('<' not in title+desc and '>' not in title+desc and all(c.isprintable() for c in title)
            and all(c.isprintable() or c=='\n' for c in desc),'Remove unsupported or invisible characters.')


def flag(label):
    while True:
        value=input(label+' [Y/N, Enter cancels]: ').strip().upper()
        if not value:raise EOFError
        if value in ('Y','N'):return value=='Y'


def audience():
    return dict(selfDeclaredMadeForKids=flag('Made for kids? Y if directed at children, N for general audiences'),
                containsSyntheticMedia=flag('Disclose realistic altered or synthetic content?'))


def metadata(title,desc,flags,action,slot):
    validate_text(title,desc)
    visibility={'SCHEDULE':'private','PRIVATE':'private','UNLISTED':'unlisted','PUBLIC NOW':'public'}
    require(action in visibility and set(flags)=={'selfDeclaredMadeForKids','containsSyntheticMedia'}
            and all(type(f) is bool for f in flags.values()),'Choose privacy and audience first.')
    status={'privacyStatus':visibility[action],**flags}
    if action=='SCHEDULE':
        status['publishAt']=slot.astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
    return {'snippet':dict(title=title,description=desc,categoryId='1',defaultLanguage='en'),'status':status}


def show_meta(meta):
    sn=meta['snippet']
    st=meta['status']
    say('YouTube | '+yt.TARGET+' |',yt.HANDLE)
    say('Title |',sn['title'])
    say('Description |',sn['description'])
    say('Made for kids |',st['selfDeclaredMadeForKids'],'| Realistic altered/synthetic |',st['containsSyntheticMedia'])
    if 'publishAt' in st:
        say('PRIVATE UPLOAD -> PUBLIC |',local_time(yt.timestamp(st['publishAt'])))
    else:
        say('Visibility |',st['privacyStatus'].upper(),'| NO TIMER')


def notice():
    say('YouTube Terms https://www.youtube.com/t/terms | Guidelines https://www.youtube.com/howyoutubeworks/policies/community-guidelines/')
    say('Only upload content you have rights to share. Check audience and AI disclosures.')
    say('YouTube API Services | Google privacy https://policies.google.com/privacy | See YOUTUBE-PUBLISH.md')


def choose(book,video,story,batch):
    title=story['title']
    desc=description(story)
    if not batch:
        say('Watch before uploading |',video)
        if story.get('source'):say('Check the story against the source |',story['source'])
        try:os.startfile(str(video))
        except (OSError,AttributeError):say('Open the file shown above in your video player.')
        notice()
        flags=audience()
    else:flags=batch
    while True:
        validate_text(title,desc)
        access,channel,slot=check_dates(book,title)
        meta=metadata(title,desc,flags,'SCHEDULE',slot)
        show_meta(meta)
        if batch:return access,channel,meta
        say('SCHEDULE = upload now, public at the time above. PRIVATE = keep private, no timer.')
        say('UNLISTED = anyone with the link. PUBLIC NOW = public immediately. EDIT = change text.')
        choice=input('Type your exact choice (Enter cancels before upload): ').strip()
        if not choice:raise EOFError
        if choice=='EDIT':
            title=input('New title, Enter keeps current: ').strip() or title
            new=input('New description, Enter keeps current, - clears: ').strip()
            desc='' if new=='-' else new or desc
            continue
        if choice not in ('SCHEDULE','PRIVATE','UNLISTED','PUBLIC NOW'):continue
        access,channel,current=check_dates(book,title)
        if choice=='SCHEDULE' and current!=slot:
            say('The available date changed. Please review it again.')
            continue
        return access,channel,metadata(title,desc,flags,choice,current)


def read_content(active):
    data=check_report(active['job']).read_bytes()
    require(hashlib.sha256(data).hexdigest()==active['sha256'],'Video changed. No bytes sent.')
    return data


def guard(meta):
    ap.stop()
    stamp=meta['status'].get('publishAt')
    if stamp:
        require(yt.timestamp(stamp)>now()+timedelta(minutes=5),
                'Too close to the saved release time. No further video bytes sent. Check Studio.')


def binding(active):
    return dict(digest=active['job']['digest'],sha256=active['sha256'],channel=active['channel'],meta=active['meta'])


def resume_delay(seconds):
    say('Checking this upload again in',seconds,'seconds...')
    ap.wait(time.time()+seconds)


def send(book,access,content,resume=False):
    active=book['active']
    if resume:
        require(SESSION.is_file(),'Missing upload session. Check Studio. Do not re-upload.')
        saved=yt.stored(SESSION)
        require(saved['binding']==binding(active),'Session does not match the video. Check Studio.')
        location=saved['url']
    else:
        guard(active['meta'])
        location=yt.begin(access,active['meta'],len(content))
        yt.save_binding(SESSION,dict(url=location,binding=binding(active)))
        active['stage']='sending'
        save(book)
    def before_bytes():
        guard(active['meta'])
        if resume:
            # A status probe may already have returned a complete response. Only check
            # for a slot conflict if there are still bytes to send.
            fresh,playlist,channel=authorize()
            require(active['channel']==channel,'Channel changed.')
            busy,dup,_=yt.inventory(fresh,playlist,channel,active['meta']['snippet']['title'])
            stamp=active['meta']['status'].get('publishAt')
            require(not dup and (not stamp or yt.timestamp(stamp).date() not in busy),
                    'Title or date now in use. Review in Studio. No new upload started.')
            guard(active['meta'])
    say('YOUTUBE |', 'RESUMING SAME SESSION' if resume else 'UPLOADING', '|',len(content),'bytes')
    ident=yt.transfer(access,location,content,resume,before_bytes,resume_delay)
    active.update(stage='accepted',id=ident)
    save(book)
    say('YOUTUBE VIDEO ID |',ident)


def confirm(book,access,channel):
    active=book['active']
    require(active['stage']=='accepted' and active['channel']==channel,'Unexpected video or channel.')
    for delay in (0,2,4,8):
        ap.wait(time.time()+delay)
        result=yt.remote(access,channel,active['id'],active['meta'])
        if result:break
    require(result,'Upload returned a video ID, but privacy or schedule is unconfirmed. Check Studio. Run once to recheck only.')
    stamp=active['meta']['status'].get('publishAt')
    receipt=dict(id=active['id'],digest=active['job']['digest'],edition=active['job']['edition'],
                 sha256=active['sha256'],title=active['meta']['snippet']['title'],slot=stamp,
                 visibility=active['meta']['status']['privacyStatus'],checked=now().isoformat())
    book['receipts'].append(receipt)
    book['active']=None
    save(book)
    SESSION.unlink(missing_ok=True)
    if stamp:say('YOUTUBE SCHEDULE VERIFIED |',yt.HANDLE,'|',local_time(yt.timestamp(stamp)))
    else:say('UPLOAD VERIFIED |',receipt['visibility'].upper(),'| NO SCHEDULE')
    say('YouTube status |',result,'| https://studio.youtube.com/video/'+receipt['id']+'/edit')
    if result!='processed':say('Check processing and any restrictions in Studio before release.')


def finish(book,queue,batch):
    ap.stop()
    active=book['active']
    if active and active['stage'] in ('sending','accepted'):
        require(not batch,'Resolve the pending upload with once before starting a batch.')
        access,_,channel=authorize()
        require(active['channel']==channel,'Wrong channel. Check Studio.')
        show_meta(active['meta'])
        if active['stage']=='sending':
            say('Review Studio before resuming. This may finish an existing upload.')
            if input('Type RESUME for the same session only (Enter cancels): ').strip()!='RESUME':raise EOFError
            send(book,access,read_content(active),True)
        else:say('CHECKING SAVED ID ONLY |',active['id'])
    else:
        ready=prepare(book,queue,batch)
        if not ready:return False
        ap.stop()
        video,story=ready
        access,channel,meta=choose(book,video,story,batch)
        active=book['active']
        active.update(meta=meta,channel=channel)
        ensure_new(book,active['job'],active['sha256'])
        show_meta(meta)
        send(book,access,read_content(active))
    confirm(book,access,channel)
    return True


def opt_in(book,queue,count):
    active=book['active']
    require(not active or active['stage'] in ('render','review'), 'Use once to resolve the previous transfer.')
    job=active['job'] if active else queue.get('job')
    title=job.get('title') if job else None
    _,_,slot=check_dates(book,title)
    notice()
    if title:say('First pending story |',display(title))
    say('UNATTENDED UPLOAD | Your Emotion',yt.HANDLE,'|',str(count)+' videos maximum' if count else 'until stopped')
    say('Uses the pending preview first, then the signed-in Codex allowance for new 720p stories.')
    say('Alternates factual explainers and fictional mother stories. No individual review.')
    say('Uploads each video privately, then makes it PUBLIC at 06:00 AM configured local on the next available day.')
    say('First possible slot |',local_time(slot),'| One release per day. Videos may upload in quick succession.')
    say('Uses generated titles, the explainer source or a fiction note, and YouTube default notifications.')
    say('Use once instead for individual title, description, privacy or audience choices.')
    say('Batch answers apply to every video. Use only if accurate for all of them.')
    flags=audience()
    say('Made for kids |',flags['selfDeclaredMadeForKids'],'| Synthetic disclosure |',flags['containsSyntheticMedia'])
    say('Ctrl+C stops local production. Already scheduled videos remain scheduled in YouTube Studio.')
    phrase='AUTO SCHEDULE '+(str(count) if count else 'UNTIL STOPPED')
    if input('Type '+phrase+' to authorize this batch (Enter cancels): ').strip()!=phrase:raise EOFError
    return flags


def resolve(book,video_id):
    active=book['active']
    require(active and active['stage'] in ('sending','accepted'),'No uncertain upload to check.')
    access,_,channel=authorize()
    require(channel==active['channel'] and re.fullmatch(yt.ID_PATTERN,video_id),'Check channel and video ID.')
    require(not active.get('id') or active['id']==video_id,'A different ID was already returned. Check Studio.')
    require(yt.remote(access,channel,video_id,active['meta']),'No matching title, channel and status on YouTube.')
    show_meta(active['meta'])
    say('Confirm the actual video in Studio. A title match alone cannot identify its content.')
    say('https://studio.youtube.com/video/'+video_id+'/edit')
    if input('Type MATCH to record this existing video locally: ').strip()!='MATCH':raise EOFError
    active.update(stage='accepted',id=video_id)
    save(book)
    confirm(book,access,channel)


def retire(book):
    """Retire a transfer without making any further uploads or asserting remote success."""
    active=book['active']
    require(active and active['stage'] in ('sending','accepted'),'No unresolved transfer. Use park for unsent work.')
    show_meta(active['meta'])
    if active.get('id'):say('Video ID |',display(active['id']))
    say('Check https://studio.youtube.com before proceeding. YouTube may have received and scheduled this video.')
    say('Retiring permanently blocks local retry for this video. It never cancels an existing release.')
    if input('After checking Studio, type RETIRE WITHOUT RETRY to move on: ').strip()!='RETIRE WITHOUT RETRY':
        raise EOFError
    book.setdefault('retired',[]).append(dict(digest=active['job']['digest'],edition=active['job']['edition'],
         sha256=active['sha256'],title=active['meta']['snippet']['title'],slot=active['meta']['status'].get('publishAt')))
    book['active']=None
    save(book)
    SESSION.unlink(missing_ok=True)
    say('RETIRED LOCALLY | No YouTube change. Original video and reserved local date kept.')


def park(book,queue):
    active=book['active']
    require(active and active['stage'] in ('render','review'),'Only unsent work can be parked.')
    job_info(active['job'])
    if input('Type PARK to set this unsent preview aside. Files will be kept: ').strip()!='PARK':raise EOFError
    ap.save(ap.DATA/'parked'/('publisher-'+str(time.time_ns())+'.json'),active)
    if queue['job']==active['job']:
        queue['job']=None
        ap.persist(queue)
    book['active']=None
    save(book)
    say('PARKED | Original files retained. No YouTube changes.')


def main():
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(errors='replace')
    os.chdir(ap.ROOT)
    p=argparse.ArgumentParser(description=__doc__)
    cmds=p.add_subparsers(dest='mode',required=True)
    cmds.add_parser('plan',help='Read the queue and check a tentative time. No render or upload.')
    cmds.add_parser('once',help='Review the queued Short. Explicit confirmation required to upload.')
    batch=cmds.add_parser('run',help='Opt in to continuous production and uploads, one release per day.')
    batch.add_argument('--count',type=int,help='Maximum number of videos in this run including pending work.')
    cmds.add_parser('match',help='Check an uncertain insert using its Studio video ID. Never sends files.').add_argument('id')
    cmds.add_parser('retire',help='After checking Studio, close an uncertain transfer with no retry. Local only.')
    cmds.add_parser('park',help='Set aside one pending unsent item.')
    args=p.parse_args()
    require(os.name=='nt' and sys.version_info>=(3,11),'Use the Windows profile from YouTube Plan and Python 3.11+.')
    if args.mode=='run' and args.count is not None and args.count<1:p.error('--count must be positive')
    with ap.exclusive():
        queue=ap.state()
        book=load()
        if args.mode=='plan':return plan(book,queue)
        if args.mode=='retire':return retire(book)
        if args.mode=='park':return park(book,queue)
        ap.STOP.unlink(missing_ok=True)
        if args.mode=='match':return resolve(book,args.id)
        ap.settings()
        if args.mode=='once':
            finish(book,queue,None)
            return
        flags=opt_in(book,queue,args.count)
        count=0
        while args.count is None or count<args.count:
            if not finish(book,queue,flags):break
            count+=1
            say('SCHEDULES VERIFIED THIS RUN |',count)
            if count!=args.count:
                say('Next story in 10 seconds. Press Ctrl+C to stop.')
                ap.wait(time.time()+10)


if __name__=='__main__':
    raise SystemExit('Use Start-Your-Emotion.cmd and the Studio publisher.')
