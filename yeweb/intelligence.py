"""V2 control plane. Only additive, local files; no changes to credentials or reserved slots."""
import collections, datetime as dt, hashlib, json, math, os, re, statistics, time, threading, secrets
from pathlib import Path
import autopilot as ap
import ye_publish as pub
import ye_youtube as yt

DEFAULT={'mode':'alternate','max_days':7,'manual_review':True,'pause_upload':False,
         'ai_review':True,'learning':True,'backup':True,'auto_quarantine':True}
DEFAULT.update(custom_topic='',custom_style='fiction')

def path(name):
    from .engine import plain
    return plain(ap.DATA/name)
def read(name,default):
    p=path(name);return ap.read(p) if p.exists() else default
def write(name,obj):ap.save(path(name),obj)
def settings():
    return validated(read('intelligent-settings.json',DEFAULT))
def validated(value):
    optional={'custom_topic','custom_style'}
    yt.require(type(value)==dict and set(DEFAULT)-optional<=set(value)<=set(DEFAULT),'Invalid Intelligent V2 settings.')
    value=dict(DEFAULT,**value)
    import ye_dynamic as dyn
    try:value['custom_topic']=dyn.custom_topic(value['custom_topic'], required=value['mode']=='custom')
    except ValueError as exc:raise yt.Problem(str(exc)) from exc
    yt.require(value['custom_style'] in ('fiction','facts'),'Choose Fiction or Informational.')
    yt.require(value['mode'] in ('alternate','country','mother','custom') and type(value['max_days'])==int and 0<=value['max_days']<=365,'Choose a story mode and 0–365 days.')
    yt.require(all(type(value[k])==bool for k,v in DEFAULT.items() if type(v)==bool),'Invalid on/off setting.')
    return dict(value)
def set_settings(value):
    if isinstance(value,dict) and ('custom_topic' not in value or 'custom_style' not in value):
        old=settings()
        value={**{k:old[k] for k in ('custom_topic','custom_style')},**value}
    write('intelligent-settings.json',validated(value))
def job_token(job):
    return hashlib.sha256(json.dumps(job,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest() if job else ''
def queue_token(book,q):
    return job_token({'active':book.get('active'),'making':book.get('making'),'pending':book.get('pending',[]),'job':q.get('job')})
def selected_kind(original):
    mode=settings()['mode'];return original if mode=='alternate' else mode
def new_writing_job(kind):
    job={'stage':'writing','series':kind,'tries':0}
    if kind=='custom':
        cfg=settings()
        import ye_dynamic as dyn
        job.update(custom_topic=dyn.custom_topic(cfg['custom_topic']),custom_style=cfg['custom_style'])
    return job

def refresh_custom_writing(job):
    """Adopt a changed custom brief before the next writing attempt only.
    Keep pending network/quota/quality cooldowns and every accepted checkpoint.
    """
    if job.get('stage')!='writing':return False
    cfg=settings()
    if job.get('series')!='custom' and cfg['mode']!='custom':return False
    kind=ap.next_kind() if cfg['mode']=='alternate' else cfg['mode']
    new={'series':kind}
    if kind=='custom':new.update(custom_topic=cfg['custom_topic'],custom_style=cfg['custom_style'])
    if all(job.get(k)==v for k,v in new.items()):return False
    for key in ('custom_topic','custom_style','validation_feedback','rejected','fresh_retries'):
        job.pop(key,None)
    job.update(new)
    return True

def archive_field(book,q):
    a=book.get('active')
    if a and a.get('phase') in ('render','ready'):return 'active'
    if book.get('making') or q.get('job'):return 'making'
    return 'active'
def actual_job(book,q):
    a=book.get('active') or book.get('making') or {}
    return a.get('job') or q.get('job')
def can_archive(book,q):
    field=archive_field(book,q)
    a=book.get(field)
    return bool(a or (field=='making' and q.get('job'))) and (not a or a.get('phase') in ('render','ready'))
def archive(book,q,action,expected=None,reason=''):
    yt.require(can_archive(book,q),'No unsent job can be archived.')
    archive_target(book,q,action,field=archive_field(book,q),expected=expected,reason=reason)
def archive_target(book,q,action,field,expected=None,reason=''):
    """Redo journal for independent queues. Never remove local media or touch an in-flight transfer."""
    from . import engine
    yt.require(action in ('skip','regenerate','quarantine') and field in ('active','making'),'Unknown queue action.')
    a=book.get(field)
    yt.require(not pub.load()['active'] and (not a or a.get('phase') in ('render','ready')),'Upload already started; checkpoint retained.')
    if field=='active':
        yt.require(a and not engine.SESSION.exists(),'An upload is pending. Cannot archive.')
    yt.require(expected is None or queue_token(book,q)==expected,'Queue changed. Refresh before skipping.')
    job=(a or {}).get('job') or (q.get('job') if field=='making' else None)
    yt.require(job is not None,'No matching job to archive.')
    owns_q=field=='making' or a and a.get('phase')=='render'
    if field=='making' and a and q.get('job') and q['job']!=job:
        raise yt.Problem('Production queue changed. Files retained.')
    mode=job['series'];next_mode=('mother' if mode=='country' else 'country') if action=='skip' else mode
    next_mode=selected_kind('country' if next_mode=='custom' else next_mode)
    record={k:job[k] for k in ('title','edition','series','topic','hook','body','digest','path','script','dry') if k in job}
    try:
        if job.get('script'):
            item=ap.read(ap.film.project_path(job['script']))
        elif job.get('path'):
            obj=ap.read(ap.film.project_path(job['path']))
            item=ap.read(ap.film.project_path(obj['captions']).parent/'story.json')
        else:item={}
        record.update({k:item[k] for k in ('subject','premise','conflict','resolution','setting','source','lines','title','edition','topic') if k in item})
    except (OSError,KeyError,TypeError,ValueError):pass
    record.update(action=action,reason=str(reason)[:300],at=time.time(),job=job,active=a)
    entry={'id':secrets.token_hex(16),'record':record,'field':field,'old_active':a,'old_job':q.get('job'),
           'next':new_writing_job(next_mode) if owns_q else q.get('job')}
    yt.require(not path('intelligent-journal.json').exists(),'Earlier archive incomplete. Restart to recover.')
    write('intelligent-journal.json',entry)
    recover_archive()
    ap.say('V2 ARCHIVED |',action,'| Original work and files retained')
def recover_archive():
    from . import engine
    journal=read('intelligent-journal.json',None)
    if not journal:return
    book=engine.load();q=ap.state()
    field=journal.get('field','active')
    yt.require(field in ('active','making') and book.get(field) in (journal['old_active'],None) and q.get('job') in (journal['old_job'],journal['next']),
               'Archive recovery needs review. Queue preserved.')
    log=read('intelligent-archive.json',{'retired':[]})
    if not any(x.get('archive_id')==journal['id'] for x in log['retired']):
        record=dict(journal['record'],archive_id=journal['id'])
        log['retired'].append(record);write('intelligent-archive.json',log)
    if book.get(field) is not None:
        book[field]=None;engine.save(book)
    if q.get('job')!=journal['next']:
        q['job']=journal['next'];ap.persist(q)
    path('intelligent-journal.json').unlink()
def approved(active):
    r=read('intelligent-approval.json',{})
    return r.get('digest')==active.get('job',{}).get('digest') and r.get('sha256')==active.get('sha256') and bool(active.get('sha256'))
def approve(active,expected):
    yt.require(active and active.get('phase')=='ready' and active['job']['digest']==expected and active.get('sha256'),'No matching rendered preview to approve.')
    from . import engine
    engine.check_local(active)
    write('intelligent-approval.json',{'digest':expected,'sha256':active['sha256'],'at':time.time()})
def dhaka_day():return pub.now().astimezone(yt.DHAKA).date()
class Hold(Exception):
    def __init__(self,reason,seconds=60):self.reason=reason;self.seconds=seconds
def check_horizon(slot):
    limit=settings()['max_days']
    if limit and slot.astimezone(yt.DHAKA).date()>dhaka_day()+dt.timedelta(days=limit-1):
        raise Hold('Schedule buffer full (next slot beyond '+str(limit)+' calendar days)',600)
def before_upload(active):
    ap.stop()
    if active.get('phase')!='ready':return
    cfg=settings()
    if cfg['pause_upload']:raise Hold('Uploads paused; completed videos held locally')
    if cfg['manual_review'] and not approved(active):raise Hold('Awaiting preview approval; file retained')
def daily_backup(force=False):
    if not force and not settings()['backup']:return
    day=dhaka_day().isoformat()
    if not force and read('intelligent-backup.json',{}).get('day')==day:return
    # One rolling JSON snapshot per Dhaka day, updated after verified uploads; secrets and media excluded.
    names=('queue.json','auto1080.json','publisher.json','studio-times.json','studio-login.json',
           'discovery-v3.json','youtube-upload-wait.json','intelligent-settings.json','intelligent-archive.json',
           'production-modes-wait.json','production-start-intent.json','production-settings.json','production-long.json','production-earn.json','production-rights.json','production-profiles.json')
    records={}
    for name in names:
        if name=='studio-login.json':continue
        p=path(name)
        if p.is_file():records[name]=ap.read(p)
    # actual 720 publisher file name varies; only its known metadata book, never its private token files
    if pub.LOG.parent==ap.DATA and pub.LOG.exists():records[pub.LOG.name]=ap.read(pub.LOG)
    folder=path('intelligent-backups');folder.mkdir(exist_ok=True)
    target=path('intelligent-backups/'+day+'.json')
    ap.save(target,{'day':day,'created':time.time(),'files':records})
    write('intelligent-backup.json',{'day':day,'path':str(target.relative_to(ap.ROOT))})
    ap.say('V2 BACKUP | Daily queue and receipt snapshot saved')
def audit_dir():
    p=path('intelligent-audits');p.mkdir(exist_ok=True);return p
def audit_path(kind,key):
    yt.require(kind in ('script','video','wait') and re.fullmatch('[a-f0-9]{64}',key),'Invalid audit identity.')
    return path('intelligent-audits/'+kind+'-'+key+'.json')
def latest_audit(job):
    if not job or not job.get('digest'):return read('intelligent-last-quality.json',None)
    p=audit_path('video',job['digest'])
    if p.is_file():return ap.read(p)
    return read('intelligent-last-quality.json',None)
def compact_review(x):
    if not isinstance(x,dict):return {}
    return {k:x[k] for k in ('status','checks','warnings','review','at','script_review','sha256','title') if k in x}
def summary_learning(rows,now=None):
    """Mature published videos only: measured comparison, not a promise of future views."""
    now=now or pub.now();groups={}
    for r in rows:
        if r.get('state')!='public' or r.get('series') not in ('mother','country'):continue
        try:age=(now-yt.timestamp(r['published'])).total_seconds()/86400
        except (TypeError,ValueError,KeyError):continue
        p=r.get('period') or {}
        v=p.get('views');ret=p.get('averageViewPercentage')
        if age<2 or age>28 or type(v) not in (int,float) or not math.isfinite(v) or v<0:continue
        group=groups.setdefault(r['series'],{'views_day':[],'retention':[],'engagement':[]})
        group['views_day'].append(v/age)
        if v>0 and all(type(p.get(x)) in (int,float) and math.isfinite(p[x]) and p[x]>=0 for x in ('likes','comments','shares')):
            group['engagement'].append(100*(p['likes']+p['comments']+p['shares'])/v)
        if type(ret) in (int,float) and math.isfinite(ret) and 0<=ret<=300:group['retention'].append(ret)
    result={}
    for k,g in groups.items():
        result[k]={'n':len(g['views_day']),'median_daily_views':round(statistics.median(g['views_day']),1),
                   'median_interactions_per_100_views':round(statistics.median(g['engagement']),2) if g['engagement'] else None,'retention_n':len(g['retention']),'median_retention':round(statistics.median(g['retention']),1) if g['retention'] else None}
    return result
def learning_from_report(report):
    if not report.get('advanced') or report.get('days')!=28:return None
    return {'updated':time.time(),'groups':summary_learning(report.get('videos',[])),'window':'28 reporting days; published 2–28 days ago'}
def update_learning():
    # Worker only, every 12 hours at most. Never required for production.
    if not settings()['learning']:return
    from . import insights
    if not insights.grant_path().exists():return
    old=read('intelligent-learning.json',{})
    if time.time()-old.get('attempt',0)<43200:return
    write('intelligent-learning.json',dict(old,attempt=time.time()))
    try:
        access,playlist,channel,advanced=insights.access_readonly()
        if not advanced:return
        _,rows=insights.channel_data(access,playlist,channel)
        first,last=insights.dates(28)
        top=insights.query(access,first,last,'video',('views','averageViewPercentage','likes','comments','shares'))
        lookup={r['video']:r for r in top}
        for v in rows:v['period']=lookup.get(v['id'])
        new=learning_from_report({'advanced':True,'days':28,'videos':rows})
        write('intelligent-learning.json',dict(new,attempt=time.time()))
        ap.say('V2 LEARNING | Private channel metrics refreshed')
    except Exception:
        ap.say('V2 LEARNING | Reports unavailable; original creative rotation continues')
def learning_prompt(mode):
    if mode=='custom' or not settings()['learning']:return ''
    r=read('intelligent-learning.json',{})
    if time.time()-r.get('updated',0)>172800:return ''
    k='country' if mode=='explainer' else 'mother'
    g=r.get('groups',{}).get(k,{})
    if g.get('n',0)<3 or g.get('retention_n',0)<3:return ''
    p=g['median_retention']
    recommendation=('Make the opening more immediate, show the main event in the first seconds, remove filler and give a visual payoff quickly.'
                    if p<65 else 'Keep a clear opening and a steady visual payoff; experiment with fresh pacing and staging rather than repeating any story.')
    return '\nMeasured private channel context: median average-viewed '+str(p)+'% across '+str(g['retention_n'])+' mature '+k+' videos. '+recommendation+' Consider the category median views per day and interactions per 100 views as additional context: '+str(g['median_daily_views'])+' and '+str(g.get('median_interactions_per_100_views'))+'. These are descriptive, not a prediction. Never repeat prior concepts or alter factual claims.\n'
def seo(story,desc):
    # Accurate category tags, no trending or misleading keyword stuffing.
    tags=['3D animation','animated shorts']
    if story['series']=='custom':
        tags+=['fictional story' if story.get('custom_style')=='fiction' else 'educational animation']
        hashes='#Shorts #Animation'
    elif story['series']=='mother':
        tags+=['mother and child','emotional storytelling','fictional story']
        hashes='#Shorts #AnimatedStory #FamilyStory'
    else:
        tags+=['educational animation','country facts']
        if isinstance(story.get('country'),str):tags.append(story['country'][:50])
        hashes='#Shorts #DidYouKnow #Animation'
    subject=story.get('subject','')
    if isinstance(subject,str) and 3<=len(subject)<=60 and re.fullmatch(r'[A-Za-z0-9 ,\-]+',subject):tags.append(subject)
    return desc+'\n\n'+hashes,tags
