"""Slot-based scheduling. Times in local UI are always Asia/Dhaka."""
from datetime import datetime,timedelta,timezone
import re
import autopilot as ap
import ye_youtube as yt
import ye_publish as pub
from ye_youtube import require,Problem

FILE=ap.DATA/'studio-times.json'
ZONE=yt.DHAKA

def clean(values):
    require(isinstance(values,list) and 1<=len(values)<=4,'Choose one to four times.')
    require(all(isinstance(x,str) and re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',x) for x in values),
            'Use 24-hour times like 06:00.')
    require(len(set(values))==len(values),'Every time must be different.')
    return sorted(values)

def times():
    return clean(ap.read(FILE)['times']) if FILE.exists() else ['06:00']

def put(values):
    values=clean(values)
    require(not FILE.is_symlink() and FILE.resolve().parent==ap.DATA,'Check schedule folder.')
    ap.save(FILE,{'times':values,'zone':yt.ZONE_NAME})
    return values

def minute(t):
    return t.astimezone(ZONE).replace(second=0,microsecond=0)

def reserved(rows):
    return {minute(yt.timestamp(row['slot'])) for row in rows if row.get('slot')}

def upcoming(busy,values,now,count=1):
    values=clean(values)
    threshold=(now+pub.LEAD).astimezone(ZONE)
    used={}
    for t in busy:
        t=minute(t)
        used.setdefault(t.date(),set()).add(t)
    found=[]
    for delta in range(len(used)+count+2):
        day=threshold+timedelta(days=delta)
        seats=used.setdefault(day.date(),set())
        for v in values:
            if len(seats)>=len(values):break
            h,m=map(int,v.split(':'))
            slot=day.replace(hour=h,minute=m,second=0,microsecond=0)
            if slot<=threshold or slot in seats:continue
            found.append(slot)
            seats.add(slot)
            if len(found)>=count:return found
    raise Problem('No available slot. Check the schedule.')

def same_day_full(stamp,busy):
    here=minute(stamp)
    return here in busy or len({minute(t) for t in busy if minute(t).date()==here.date()})>=len(times())

def receipts(book):
    older=pub.load()
    return older['receipts']+book['receipts']+older.get('retired',[])

def inventory(access,playlist,expected,title=None,details=None):
    page=None
    pages=set()
    seen=set()
    busy=set()
    duplicate=False
    while True:
        params=dict(part='contentDetails',playlistId=playlist,maxResults=50,
                    fields='nextPageToken,items(contentDetails/videoId)')
        if page:params['pageToken']=page
        data=yt.request(yt.PLAYLIST,access=access,params=params)
        ids={el['contentDetails']['videoId'] for el in data.get('items',[])}-seen
        require(all(re.fullmatch(r'[A-Za-z0-9_-]{5,64}',x) for x in ids),'Unexpected video reference.')
        if ids:
            ans=yt.request(yt.VIDEOS,access=access,params=dict(part='snippet,status',id=','.join(sorted(ids)),
                       fields='items(id,snippet(channelId,title,publishedAt),status(privacyStatus,publishAt))'))
            rows=ans.get('items',[])
            require({row['id'] for row in rows}==ids,'Incomplete YouTube schedule. Check Studio.')
            for row in rows:
                snip,st=row['snippet'],row['status']
                require(snip['channelId']==expected,'Different channel. Stopped.')
                if title and yt.title_key(snip['title'])==yt.title_key(title):duplicate=True
                time=st.get('publishAt') or (snip['publishedAt'] if st['privacyStatus']=='public' else None)
                if time:
                    busy.add(minute(yt.timestamp(time)))
                    if details is not None:
                        state='scheduled' if st.get('privacyStatus')=='private' and st.get('publishAt') else 'public' if st.get('privacyStatus')=='public' else 'recorded'
                        details.append(dict(id=row['id'],title=yt.display(snip.get('title','Video')),slot=time,state=state))
            seen.update(ids)
        page=data.get('nextPageToken')
        if not page:return busy,duplicate,len(seen)
        require(page not in pages and len(pages)<199,'Large or repeating playlist. Schedule incomplete.')
        pages.add(page)

def choose(book,title):
    from .accounts import authorize
    require(not pub.load()['active'],'Pending 720p job. Check the original Publisher.')
    access,playlist,channel=authorize()
    busy,dup,n=inventory(access,playlist,channel,title)
    rows=receipts(book)
    require(not dup and not any(yt.title_key(x['title'])==yt.title_key(title) for x in rows),
            'Title already recorded. Check YouTube Studio.')
    ap.say('YOUTUBE VIDEOS CHECKED |',n)
    return access,channel,upcoming(busy|reserved(rows),times(),pub.now())[0]
