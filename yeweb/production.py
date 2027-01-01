"""Additive production controls; no change to Shorts scheduling or accounts."""
import collections, copy, hashlib, math, os, re, time, ctypes
import autopilot as ap
import ye_youtube as yt
from . import intelligence as v2

DEFAULT={'continuity':True,'cinema':True,'foley':True,'ai_music':False,'hooks':True,'trends':True,
         'strict_rights':False,'performance':'balanced','region':'US','startup':False}
def settings():
    data=v2.read('production-settings.json',{})
    yt.require(type(data)==dict and set(data)<=set(DEFAULT),'Invalid production settings.')
    d=dict(DEFAULT,**data)
    yt.require(all(type(d[k])==bool for k,v in DEFAULT.items() if type(v)==bool),'Invalid toggle.')
    yt.require(d['performance'] in ('quiet','balanced','fast') and d['region'] in ('US','BD','PH','IN','GB','CA'),'Invalid production options.')
    return d

def save_settings(d):
    yt.require(type(d)==dict and set(d)==set(DEFAULT)-{'startup'},'Invalid production options.')
    yt.require(all(type(d[k])==bool for k,v in DEFAULT.items() if type(v)==bool and k!='startup'),'Invalid toggle.')
    yt.require(d['performance'] in ('quiet','balanced','fast') and d['region'] in ('US','BD','PH','IN','GB','CA'),'Invalid production options.')
    yt.require(not d['ai_music'],'Music is not included in the public release.')
    v2.write('production-settings.json',dict(d,startup=settings()['startup']))

def clamp(x,l,h):return round(max(l,min(h,x)),3)

def direct(raw,config=None):
    """Pin look by role, improve speaking shot focus, avoid repeated camera moves.
    Only operates on new drafts. Input and adjusted scene both undergo existing schema validation."""
    from ye_dynamic import encode
    d=copy.deepcopy(raw);cfg=config or settings();look={};prior=None
    for b in d['lines']:
        scene=b['scene'];encode(scene,b['speaker'])
        for a in scene['actors']:
            if cfg['continuity']:
                a['outfit'],a['size']=look.setdefault(a['role'],(a['outfit'],a['size']))
        c=scene['camera']
        if cfg['cinema']:
            # If speaker is near the edge or the original view is too tight, shift towards face.
            speaker=next((a for a in scene['actors'] if a['role']==b['speaker']),None)
            if speaker:
                x=speaker['x']; y=speaker['y']+speaker['size']*(1.57 if speaker['pose'] in ('sit','kneel') else 2.05)
                if abs(x-c['x'])>c['width']*.26:c['x']=clamp(.25*c['x']+.75*x,-4,4)
                if c['width']<=2.5 and abs(y-c['y'])>.45:c['y']=clamp(.3*c['y']+.7*y,.1,3.9)
            if prior and c['move']==prior['move'] and abs(c['angle']-prior['angle'])<9 and abs(c['width']-prior['width'])<.4:
                c['move']='static' if c['move']!='static' else 'dolly_in'
            prior=dict(c)
        encode(scene,b['speaker'])
    return d

CATEGORY={'1':'Film and animation','2':'Vehicles','10':'Music','15':'Pets and animals','17':'Sports',
          '19':'Travel and events','20':'Gaming','22':'People and blogs','23':'Comedy','24':'Entertainment',
          '25':'News','26':'How-to and style','27':'Education','28':'Science and technology','29':'Nonprofits'}
RELEVANT={'1','15','19','22','26','27','28','29'}
def refresh_trends(force=False):
    """Retrieve only broad category counts from official mostPopular chart; never reuse titles."""
    cfg=settings()
    old=v2.read('production-trends.json',{})
    if old.get('region')==cfg['region'] and time.time()-old.get('attempt',0)<(300 if force else 86400):return old
    record={'region':cfg['region'],'attempt':time.time(),'status':'unavailable','categories':[]}
    # Save cooldown before network request; a crash cannot create a busy-loop.
    v2.write('production-trends.json',record)
    try:
        from . import accounts
        access,_,_=accounts.authorize()
        doc=yt.request(yt.VIDEOS,access=access,params={'chart':'mostPopular','regionCode':cfg['region'],
                      'part':'snippet','maxResults':50,'fields':'items(snippet/categoryId)'})
        counts=collections.Counter(i.get('snippet',{}).get('categoryId') for i in doc.get('items',[]))
        record.update(status='ok',categories=[{'id':k,'name':CATEGORY.get(k,'Other'),'count':v}
                      for k,v in counts.most_common() if isinstance(k,str) and k in CATEGORY],
                      updated=time.time())
    except Exception:
        # Optional signal does not interfere with the normal publishing flow.
        record['status']='unavailable'
    v2.write('production-trends.json',record)
    ap.say('V3 TREND |',record['region'],'|',record['status'])
    return record

def prompt(mode):
    c=settings()
    lines=[]
    if c['continuity']:lines.append('Use a stable design for each recurring role throughout the episode: same outfit, scale, face and hair; gestures/mood can change. Preserve the positions of persistent props between cuts.')
    if c['cinema']:lines.append('Direct motivated shots: establish the location with visible action, show the reaction or hands in a closer view, vary depth and blocking, and finish on a memorable image. Make eye contact and gestures match the action; include readable faces and leave subtitle space. Avoid pointless camera movement.')
    if c['hooks']:lines.append('Editorial hook: make the first spoken words and first frame immediately show the specific puzzle, surprise, or conflict. Avoid generic intros, greetings and vague emotional claims; keep the title truthful and deliver its exact promise. Do not copy popular titles or plots.')
    signal=v2.read('production-trends.json',{})
    if c['trends'] and signal.get('status')=='ok' and signal.get('region')==c['region'] and time.time()-signal.get('updated',0)<172800:
        names=[CATEGORY[x['id']] for x in signal.get('categories',[]) if x.get('id') in RELEVANT][:3]
        if names:lines.append('Optional broad public-chart category signals (not specific topics or guaranteed reach): '+', '.join(names)+'. Use only if natural to the selected original story; independently ground facts in supplied evidence. Do not copy existing content.')
    return '\n'+'\n'.join(lines)+'\n'

def available_ram():
    if os.name=='nt':
        class MEMORY(ctypes.Structure):
            _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(k,ctypes.c_ulonglong) for k in ('total','available','page_total','page_avail','virtual_total','virtual_avail','ext')]
        x=MEMORY();x.length=ctypes.sizeof(x)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(x)):return x.available
    else:
        try:return os.sysconf('SC_AVPHYS_PAGES')*os.sysconf('SC_PAGE_SIZE')
        except (ValueError,OSError,AttributeError):pass
    return None

def workers(cpu=None,ram=None,mode=None):
    cpu=cpu or os.cpu_count() or 4;ram=available_ram() if ram is None else ram
    mode=mode or settings()['performance']
    budget=4 if ram is None else max(1,int((ram/2**30-1.5)/.45))
    # Each WASM worker has a private 1080p color/depth buffer. Keep room for FFmpeg and Windows.
    target={'quiet':max(1,min(2,cpu//3)),'balanced':max(1,min(4,cpu-1)),
            'fast':max(1,min(6,cpu-1))}[mode]
    return max(1,min(target,budget,8))

def earn_save(values):
    yt.require(type(values)==dict and set(values)=={'subscribers','hours','short_views'},'Invalid Earn values.')
    for k,v in values.items():yt.require(v is None or type(v)==int and 0<=v<=10**12,'Enter whole nonnegative numbers from Studio Earn, or leave blank.')
    v2.write('production-earn.json',dict(values,at=time.time(),source='User-entered Studio Earn'))

def earn_data():
    d=v2.read('production-earn.json',{})
    return {**{k:d.get(k) for k in ('subscribers','hours','short_views','at')},'source':'Studio Earn (manual snapshot)'}

def status():
    return {'settings':settings(),'trends':v2.read('production-trends.json',{}),'earn':earn_data(),
            'workers':workers(),'cpu':os.cpu_count() or 1,'ram':available_ram(),
            'director':v2.read('production-last-director.json',{}),'foley':v2.read('production-last-foley.json',{}),
            'rights':v2.read('production-last-rights.json',{})}
