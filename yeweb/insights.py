"""Private channel insights. Isolated read-only OAuth grant, no publishing changes.
Data is kept in RAM only and fetched with an explicit refresh / bounded cache.
"""
from datetime import datetime,timedelta,timezone,date
from pathlib import Path
import csv,io,json,math,re,threading,time
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,build_opener
from urllib.error import HTTPError,URLError
import http.client
import autopilot as ap
import ye_youtube as yt
import ye_publish as pub
from . import accounts,oauth,engine

SCOPE='https://www.googleapis.com/auth/yt-analytics.readonly'
SCOPES=(yt.SCOPE,SCOPE)
REPORTS='https://youtubeanalytics.googleapis.com/v2/reports'
BULK='https://youtubereporting.googleapis.com/v1'
REACH='channel_reach_basic_a1'
NAME='Your Emotion Studio - reach'
ID=re.compile(r'[A-Za-z0-9_-]{11}\Z')
RID=re.compile(r'[A-Za-z0-9_-]{1,200}\Z')
METRICS=('views','engagedViews','estimatedMinutesWatched','averageViewDuration','averageViewPercentage',
         'likes','comments','shares','subscribersGained','subscribersLost')
UTC=timezone.utc
PT=timezone(timedelta(hours=-8))
TTL=600
REFRESH_MIN=60

def grant_path():
    return engine.plain(pub.PRIVATE/'youtube-analytics.dpapi')

def validate_token(result,refresh=False):
    scope=result.get('scope',' '.join(SCOPES) if refresh else '')
    yt.require(result.get('access_token') and result.get('token_type','').lower()=='bearer'
               and isinstance(scope,str) and set(scope.split())==set(SCOPES),
               'Grant the two read-only Analytics permissions. Upload authorization is unchanged.')
    return result['access_token']

def connect():
    expected=accounts.stored_id()
    source=accounts.CONNECT if accounts.CONNECT.exists() else accounts.private()/'youtube-readonly.dpapi'
    base=yt.stored(engine.plain(source))
    expected=expected or base.get('channel_id')
    yt.require(isinstance(expected,str) and re.fullmatch(r'UC[A-Za-z0-9_-]{22}',expected),'Connect the correct YouTube channel first.')
    client=yt.client_data(base)
    result=oauth.browser_login(client,SCOPES,analytics=True)
    access=validate_token(result)
    yt.require(result.get('refresh_token'),'Google did not return offline Analytics access. Try connecting again.')
    yt.account(access,expected)
    # Test Analytics access before keeping the separate grant.
    first,last=dates(7)
    query(access,first,last,'',('views',))
    yt.save_binding(grant_path(),dict(client=client,channel_id=expected,handle=yt.HANDLE,
                                    scopes=list(SCOPES),refresh_token=result['refresh_token']))

def basic_access():
    # Prefer the older read-only grant. Fall back to the existing publishing
    # connection only if that grant was absent or expired; never use write APIs.
    original=engine.plain(pub.PRIVATE/'youtube-readonly.dpapi')
    if original.exists():
        try:
            g=yt.stored(original)
            expected=g['channel_id']
            yt.require(g.get('scope')==yt.SCOPE and re.fullmatch(r'UC[A-Za-z0-9_-]{22}',expected),'Invalid read-only connection.')
            result=yt.request(yt.TOKEN,form={**yt.client_data(g),'grant_type':'refresh_token','refresh_token':g['refresh_token']})
            scope=result.get('scope',yt.SCOPE)
            yt.require(result.get('access_token') and result.get('token_type','').lower()=='bearer' and set(scope.split())=={yt.SCOPE},'Invalid read-only token.')
            access=result['access_token'];playlist=yt.account(access,expected)
            if result.get('refresh_token'):yt.save_binding(original,dict(g,refresh_token=result['refresh_token']))
            return access,playlist,expected
        except (yt.Problem,ValueError,OSError,KeyError,TypeError):pass
    return accounts.authorize()

def access_readonly():
    """Reuse the original upload *connection* only for Data API reads when no analytics grant."""
    if not grant_path().exists():
        return (*basic_access(),False)
    grant=yt.stored(grant_path())
    expected=accounts.stored_id()
    if not expected and accounts.CONNECT.exists():expected=yt.stored(engine.plain(accounts.CONNECT))['channel_id']
    yt.require(expected and grant.get('channel_id')==expected and grant.get('scopes')==list(SCOPES)
               and grant.get('handle')==yt.HANDLE,'Analytics authorization does not match the connected channel. Reconnect Analytics.')
    result=yt.request(yt.TOKEN,form={**yt.client_data(grant),'grant_type':'refresh_token','refresh_token':grant['refresh_token']})
    access=validate_token(result,True)
    playlist=yt.account(access,expected)
    if result.get('refresh_token'):yt.save_binding(grant_path(),dict(grant,refresh_token=result['refresh_token']))
    return access,playlist,expected,True

class ReportError(yt.Problem):
    pass

def request(path,access,params=None,data=None,raw=False):
    # Only exact Google report hosts. Returned download URLs cannot forward credentials elsewhere.
    u=urlsplit(path)
    yt.require(u.scheme=='https' and u.netloc in ('youtubeanalytics.googleapis.com','youtubereporting.googleapis.com')
               and (path==REPORTS or (u.netloc=='youtubereporting.googleapis.com' and
               (u.path.startswith('/v1/') or u.path.startswith('/download/v1/')))), 'Unexpected Google report URL.')
    if params:path+=('?' if not u.query else '&')+urlencode(params)
    headers={'Authorization':'Bearer '+access,'Accept':'text/csv' if raw else 'application/json','Accept-Encoding':'identity'}
    if data is not None:headers['Content-Type']='application/json'
    req=Request(path,headers=headers,data=json.dumps(data).encode() if data is not None else None)
    limit=16*1024**2 if raw else 4*1024**2
    try:
        with build_opener(yt.NoRedirect()).open(req,timeout=35) as response:buf=response.read(limit+1)
    except HTTPError as exc:
        code=exc.code
        exc.close()
        if code==401:raise ReportError('Analytics authorization expired. Reconnect Analytics.') from None
        if code==403:raise ReportError('Google denied report access. Enable the required API and check the Analytics read-only permission or quota.') from None
        if code==429:raise ReportError('Google reporting rate limit. Wait before refreshing again.') from None
        raise ReportError('Google reports returned HTTP '+str(code)+'.') from None
    except (URLError,OSError,TimeoutError,http.client.HTTPException):
        raise ReportError('Google report connection unavailable. Refresh later.') from None
    yt.require(len(buf)<=limit,'Report exceeds the local response limit.')
    if raw:return buf
    doc=json.loads(buf)
    yt.require(type(doc)==dict,'Unexpected Google report response.')
    return doc

def dates(days,now=None):
    yt.require(type(days)==int and days in (7,28,90),'Choose 7, 28 or 90 days.')
    today=(now or datetime.now(UTC)).astimezone(PT).date()
    end=today-timedelta(days=1)
    return (end-timedelta(days=days-1)).isoformat(),end.isoformat()

def numeric(v):
    if v is None or type(v)==bool:return None
    try:
        f=float(v)
        if not math.isfinite(f) or f<0:return None
        return int(f) if f.is_integer() else round(f,5)
    except (ValueError,TypeError,OverflowError):return None

def count(v):
    if type(v)==int and v>=0:return v
    if isinstance(v,str) and re.fullmatch(r'\d{1,18}',v):return int(v)
    return None

def parse_report(data,dimension,metrics):
    cols=[h.get('name') for h in data.get('columnHeaders',[]) if isinstance(h,dict)]
    want=([dimension] if dimension else [])+list(metrics)
    if not cols and not data.get('rows'):return []
    if cols!=want:
        # Google can choose a different ordering. Validate by name, never position alone.
        yt.require(len(cols)==len(want) and set(cols)==set(want),'Unexpected report columns.')
    rows=[]
    for row in data.get('rows',[]) or []:
        yt.require(type(row)==list and len(row)==len(cols),'Invalid report row.')
        vals=dict(zip(cols,row))
        result={k:numeric(vals[k]) for k in metrics}
        if dimension:
            if dimension=='elapsedVideoTimeRatio':
                value=numeric(vals[dimension])
                yt.require(value is not None and value<=1,'Invalid retention interval.')
                result[dimension]=value
            else:
                yt.require(type(vals[dimension])==str and len(vals[dimension])<256,'Invalid report dimension.')
                result[dimension]=vals[dimension]
        rows.append(result)
    return rows

def query(access,first,last,dimension,metrics=METRICS,video=None):
    args={'ids':'channel==MINE','startDate':first,'endDate':last,'metrics':','.join(metrics)}
    if dimension:args['dimensions']=dimension
    if dimension=='video':args.update(sort='-views',maxResults=200)
    if dimension=='day':args['sort']='day'
    if video:
        yt.require(ID.fullmatch(video),'Invalid video ID.')
        args['filters']='video=='+video
    return parse_report(request(REPORTS,access,args),dimension,metrics)

def local_series():
    """Only classify titles with a local job record; don't infer the topic from a title."""
    types={}
    projects={}
    for p in sorted((ap.ROOT/'work').glob('*/story.json')):
        try:
            s=ap.read(p)
            if s.get('series') in ('mother','country','custom'):projects[s.get('edition')]=s['series']
        except (OSError,ValueError,AttributeError,TypeError,KeyError):continue
    older=pub.load()
    for r in [*older['receipts'],*engine.load()['receipts']]:
        series=r.get('series') or projects.get(r.get('edition'))
        if series in ('mother','country','custom') and ID.fullmatch(str(r.get('id',''))):types[r['id']]=series
    return types

def channel_data(access,playlist,channel):
    result=yt.request(yt.CHANNELS,access=access,params=dict(part='snippet,statistics',id=channel,
                  fields='items(id,snippet(title,customUrl),statistics(viewCount,subscriberCount,hiddenSubscriberCount,videoCount))'))
    rows=result.get('items',[])
    yt.require(len(rows)==1 and rows[0].get('id')==channel,'Channel statistics did not match.')
    ch=rows[0].get('statistics',{})
    stats=dict(views=count(ch.get('viewCount')),subscribers=None if ch.get('hiddenSubscriberCount') else count(ch.get('subscriberCount')),
               public_count=count(ch.get('videoCount')))
    page=None;pages=set();seen=set();videos={};missing=0
    kinds=local_series()
    # At most 10,000 uploads per refresh, consistent with the existing Studio scheduler.
    while True:
        params=dict(part='contentDetails',playlistId=playlist,maxResults=50,fields='nextPageToken,items(contentDetails/videoId)')
        if page:params['pageToken']=page
        data=yt.request(yt.PLAYLIST,access=access,params=params)
        ids={x['contentDetails']['videoId'] for x in data.get('items',[])}-seen
        yt.require(all(isinstance(i,str) and ID.fullmatch(i) for i in ids),'Invalid upload reference.')
        if ids:
            res=yt.request(yt.VIDEOS,access=access,params=dict(part='snippet,status,statistics,contentDetails',id=','.join(sorted(ids)),
                fields='items(id,snippet(channelId,title,publishedAt),status(privacyStatus,publishAt,uploadStatus),statistics(viewCount,likeCount,commentCount),contentDetails(duration))'))
            seen.update(ids)
            found=set()
            for r in res.get('items',[]):
                vid=r['id'];s=r['snippet'];st=r['status'];n=r.get('statistics',{})
                yt.require(vid in ids and vid not in found and s['channelId']==channel,'A video does not belong to the selected channel.')
                found.add(vid)
                privacy=st.get('privacyStatus')
                scheduled=privacy=='private' and st.get('publishAt')
                state='scheduled' if scheduled else privacy if privacy in ('public','private','unlisted') else 'unknown'
                upload=st.get('uploadStatus')
                if upload in ('failed','rejected','deleted'):state='failed'
                elif upload=='uploaded':state='processing'
                videos[vid]=dict(id=vid,title=yt.display(s.get('title','Untitled')),
                    state=state,published=st.get('publishAt') if scheduled else s.get('publishedAt'),
                    series=kinds.get(vid,'other'),duration=r.get('contentDetails',{}).get('duration'),
                    views=count(n.get('viewCount')),likes=count(n.get('likeCount')),comments=count(n.get('commentCount')))
            missing+=len(ids-found)
        page=data.get('nextPageToken')
        if not page:break
        yt.require(page not in pages and len(pages)<199,'Channel is too large for one local scan. No partial total reported.')
        pages.add(page)
    totals={s:sum(r['state']==s for r in videos.values()) for s in ('public','scheduled','private','unlisted','processing','failed','unknown')}
    stats.update(total=len(videos),playlist_count=len(seen),missing=missing,states=totals)
    return stats,list(videos.values())

def video_report(vid,days):
    first,last=dates(days)
    access,playlist,channel,advanced=access_readonly()
    yt.require(advanced,'Connect Analytics first.')
    row=yt.request(yt.VIDEOS,access=access,params={'part':'snippet','id':vid,'fields':'items(id,snippet(channelId))'}).get('items',[])
    yt.require(len(row)==1 and row[0]['id']==vid and row[0]['snippet']['channelId']==channel,'Video does not belong to this channel.')
    result={'id':vid,'days':days,'updated':time.time(),'sections':{},'errors':[]}
    for name,dim,metrics in (
        ('summary','',METRICS),('trend','day',('views','engagedViews','estimatedMinutesWatched','subscribersGained','subscribersLost')),
        ('traffic','insightTrafficSourceType',('views','engagedViews')),('countries','country',('views',)),
        ('retention','elapsedVideoTimeRatio',('audienceWatchRatio','relativeRetentionPerformance'))):
        try:result['sections'][name]=query(access,first,last,dim,metrics,video=vid)
        except (yt.Problem,ValueError,KeyError,TypeError) as exc:
            result['errors'].append(name+': '+(str(exc) if isinstance(exc,yt.Problem) else 'Report unavailable.'))
    return result

def pages(access,path,field,params=None):
    p=dict(params or {},pageSize=50);out=[];seen=set()
    for _ in range(30):
        obj=request(path,access,p)
        out.extend(obj.get(field,[]) or [])
        token=obj.get('nextPageToken')
        if not token:return out
        yt.require(token not in seen,'Repeated report page.')
        seen.add(token);p['pageToken']=token
    raise ReportError('Too many reporting jobs or files for this refresh.')

def find_reach(access,create=False):
    jobs=pages(access,BULK+'/jobs','jobs')
    for j in jobs:
        if j.get('reportTypeId')==REACH and not j.get('expireTime'):
            yt.require(RID.fullmatch(str(j.get('id',''))),'Invalid report job identifier.')
            return j['id']
    if not create:return None
    # An explicit button click is required to create a job; never delete or replace one.
    j=request(BULK+'/jobs',access,data={'reportTypeId':REACH,'name':NAME})
    yt.require(j.get('reportTypeId')==REACH and RID.fullmatch(str(j.get('id',''))),'Google did not confirm the reach reporting job.')
    return j['id']

def csv_date(v):
    if re.fullmatch(r'\d{8}',v):v=v[:4]+'-'+v[4:6]+'-'+v[6:]
    return date.fromisoformat(v).isoformat()

def parse_reach(raw,channel,expected_day):
    rows={}
    required={'date','channel_id','video_id','video_thumbnail_impressions','video_thumbnail_impressions_ctr'}
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    yt.require(required.issubset(reader.fieldnames or []),'Unexpected reach report CSV columns.')
    for r in reader:
        vid=r['video_id']
        if not vid and not r.get('channel_id'):continue
        yt.require(r.get('channel_id')==channel and csv_date(r['date'])==expected_day,'Reach report does not match this channel/date.')
        if not vid:continue  # deleted resources cannot be linked to current videos
        yt.require(ID.fullmatch(vid) and vid not in rows,'Invalid or duplicate reach video row.')
        imp=count(r['video_thumbnail_impressions']);ctr=numeric(r['video_thumbnail_impressions_ctr'])
        yt.require(imp is not None,'Invalid impression count.')
        # The API defines CTR as clicks / impressions. If a value outside that range
        # arrives, don't guess its unit. Show impressions and mark CTR unavailable.
        rows[vid]=(imp,ctr if ctr is not None and 0<=ctr<=1 else None)
    return rows

def reach_report(access,channel,first,last,cache,create=False):
    job=find_reach(access,create)
    if not job:return dict(state='not_enabled',days=0,rows={})
    entries=pages(access,BULK+'/jobs/'+job+'/reports','reports')
    daily={}
    for r in entries:
        try:
            # Reports cover one Pacific day. Google's RFC3339 time may be UTC.
            start=datetime.fromisoformat(r['startTime'].replace('Z','+00:00'))
            day=start.astimezone(UTC).date().isoformat()
            if first<=day<=last and (day not in daily or r['createTime']>daily[day]['createTime']):daily[day]=r
        except (ValueError,TypeError,KeyError):continue
    totals={};coverage=[]
    for day,r in sorted(daily.items()):
        key=(channel,job,day,r['id'])
        if key not in cache:
            raw=request(r['downloadUrl'],access,raw=True)
            cache[key]=parse_reach(raw,channel,day)
        coverage.append(day)
        for vid,(imp,ctr) in cache[key].items():
            item=totals.setdefault(vid,[0,0.,0])
            item[0]+=imp
            if ctr is not None:
                item[1]+=imp*ctr;item[2]+=imp
    rows={vid:dict(impressions=x[0],ctr=round(100*x[1]/x[0],3) if x[0] and x[0]==x[2] else None) for vid,x in totals.items()}
    # Cache only current daily reports; no report payloads persisted to disk.
    for key in list(cache):
        if key[0]!=channel or key[1]!=job or key[2]<(date.today()-timedelta(days=100)).isoformat() or (key[2] in daily and key[3]!=daily[key[2]]['id']):cache.pop(key,None)
    return dict(state='ready' if coverage else 'waiting',days=len(coverage),first=coverage[0] if coverage else None,
                last=coverage[-1] if coverage else None,rows=rows)

def build_report(days,cache,notify=lambda _:None):
    first,last=dates(days);errors=[]
    try:
        access,playlist,channel,advanced=access_readonly()
    except (yt.Problem,ValueError,OSError,KeyError,TypeError):
        if not grant_path().exists():raise
        # The independent upload connection still works even if Analytics expires.
        errors.append('Analytics grant unavailable. Reconnect Analytics; basic channel counts still work.')
        access,playlist,channel=basic_access();advanced=False
    notify('Reading channel videos and statistics…')
    stats,videos=channel_data(access,playlist,channel)
    out=dict(channel=stats,videos=videos,advanced=advanced,days=days,first=first,last=last,updated=time.time(),
             errors=errors,sections={},reach={'state':'not_connected','days':0,'rows':{}})
    if not advanced:return out
    specs=[('summary','',METRICS),('trend','day',('views','engagedViews','estimatedMinutesWatched','subscribersGained','subscribersLost')),
           ('top','video',METRICS),('countries','country',('views','estimatedMinutesWatched')),
           ('traffic','insightTrafficSourceType',('views','engagedViews')),
           ('ages','ageGroup',('viewerPercentage',)),('gender','gender',('viewerPercentage',))]
    notify('Reading watch time, retention and audience reports…')
    for name,dim,metrics in specs:
        try:
            rows=query(access,first,last,dim,metrics)
            out['sections'][name]=rows
        except (yt.Problem,ValueError,KeyError,TypeError) as exc:
            errors.append(name+': '+(str(exc) if isinstance(exc,yt.Problem) else 'Report unavailable.'))
    # Preserve all current uploads in the table; top period rows are not lifetime totals.
    if 'top' in out['sections']:
        lookup={r['video']:r for r in out['sections']['top']}
        for v in videos:
            v['period']=lookup.get(v['id'])
    notify('Checking thumbnail reach reports…')
    try:out['reach']=reach_report(access,channel,first,last,cache)
    except (yt.Problem,ValueError,KeyError,TypeError,UnicodeError) as exc:
        out['reach']['state']='unavailable'
        errors.append('Reach: '+(str(exc) if isinstance(exc,yt.Problem) else 'Report unavailable.'))
    for v in videos:v['reach']=out['reach']['rows'].get(v['id'])
    # Avoid duplicating potentially large maps in the response.
    out['reach'].pop('rows',None)
    return out

class Insights:
    def __init__(self):
        self.lock=threading.RLock();self.task='';self.message='';self.error=''
        self.results={};self.last_attempt={};self.cache={};self.video_results={}
    def status(self,days,vid=None):
        dates(days)
        with self.lock:return dict(task=self.task,message=self.message,error=self.error,
            connected=grant_path().is_file(),report=self.results.get(days) if vid is None else self.video_results.get((vid,days)))
    def note(self,value):
        with self.lock:self.message=value
    def start(self,kind,days,force=False,vid=None):
        dates(days)
        with self.lock:
            yt.require(not self.task,'An Analytics request is already in progress.')
            now=time.time()
            if kind=='video':
                yt.require(isinstance(vid,str) and ID.fullmatch(vid),'Invalid video.')
                current=self.results.get(days)
                yt.require(current and current.get('advanced') and any(v['id']==vid for v in current['videos']),'Refresh connected channel data first.')
                old=self.video_results.get((vid,days))
                if old and now-old['updated']<TTL:return
                if now-self.last_attempt.get('video',0)<15:raise yt.Problem('Wait 15 seconds before requesting another video report.')
                self.last_attempt['video']=now
            if kind=='refresh':
                old=self.results.get(days)
                if old and not force and now-old['updated']<TTL:return
                if now-self.last_attempt.get(days,0)<(REFRESH_MIN if force else TTL):return
                self.last_attempt[days]=now
            self.task=kind;self.error='';self.message='Connecting to Google…'
        threading.Thread(target=self.run,args=(kind,days,vid),daemon=True).start()
    def run(self,kind,days,vid=None):
        try:
            if kind=='video':
                result=video_report(vid,days)
                with self.lock:
                    self.video_results[(vid,days)]=result
                    while len(self.video_results)>30:self.video_results.pop(next(iter(self.video_results)))
                self.note('Video report updated.')
                return
            if kind=='connect':
                connect()
                self.results.clear();self.cache.clear();self.video_results.clear()
            if kind=='reach':
                a,p,c,advanced=access_readonly()
                yt.require(advanced,'Connect Analytics first.')
                find_reach(a,True)
            if kind=='disconnect':
                grant_path().unlink(missing_ok=True);self.results.clear();self.cache.clear();self.video_results.clear()
                self.note('Local Analytics access removed. Manage the Google grant in your Google account.')
                return
            report=build_report(days,self.cache,self.note)
            with self.lock:self.results[days]=report
            self.note('Updated from Google.')
        except (yt.Problem,ValueError,OSError,KeyError,TypeError) as exc:
            with self.lock:self.error=str(exc) if isinstance(exc,yt.Problem) else 'Analytics refresh failed. Check connection and Google settings.'
        except Exception:
            with self.lock:self.error='Analytics refresh failed. Check the local setup.'
        finally:
            with self.lock:self.task=''
