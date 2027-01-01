"""Local provenance/attestation desk, not copyright matching or Content ID."""
import re,time
import autopilot as ap
import ye_youtube as yt
from . import intelligence as v2, production

_HASH={}
def fingerprint(p):
    stat=p.stat();key=(str(p),stat.st_size,stat.st_mtime_ns,stat.st_ctime_ns)
    if key not in _HASH:_HASH[key]=ap.checksum(p)
    return _HASH[key]

def assets():
    paths=[ap.ROOT/'assets'/'fonts'/'Poppins_700Bold.ttf']
    paths.extend(sorted((ap.ROOT/'assets'/'soundtrack').glob('*.flac')))
    if (ap.ROOT/'assets'/'leo.m4a').is_file():paths.append(ap.ROOT/'assets'/'leo.m4a')
    from .engine import plain
    rows=[]
    for p in paths:
        plain(p)
        if p.is_file():rows.append({'name':ap.relative(p),'sha256':fingerprint(p),'type':'font' if p.suffix=='.ttf' else 'previous local audio'})
    # Local voice model and bank are outside this project in earlier approved installation.
    # Never expose absolute locations or transfer the actual model or voice bank.
    try:
        from cast_engine import config
        model,bank=config()
        for name,p in [('Kokoro model',model),('Kokoro voice bank',bank)]:
            rows.append({'name':name,'sha256':fingerprint(p),'type':'local voice asset'})
    except (OSError,RuntimeError,ValueError):pass
    return rows

def register():
    saved=v2.read('production-rights.json',{})
    return [dict(r,review=saved.get(r['name'],{}).get('note','') if saved.get(r['name'],{}).get('sha256')==r['sha256'] else '',
                 reviewed=saved.get(r['name'],{}).get('sha256')==r['sha256']) for r in assets()]

def attest(name,digest,note):
    yt.require(isinstance(note,str) and 8<=len(note.strip())<=300 and not any(ord(c)<32 for c in note),'Enter a short rights/license evidence note.')
    r=next((x for x in assets() if x['name']==name and x['sha256']==digest),None)
    yt.require(r is not None,'Asset changed; refresh the register.')
    old=v2.read('production-rights.json',{})
    old[name]={'sha256':digest,'note':note.strip(),'at':time.time()}
    v2.write('production-rights.json',old)

def audit(job):
    """Advisory unless strict mode explicitly enabled. Strict only gates unsent files."""
    obj=ap.read(ap.film.project_path(job['path']))
    p=ap.film.project_path(job['path']).parent
    rows=register();by={r['name']:r for r in rows}
    names={'assets/fonts/Poppins_700Bold.ttf','Kokoro model','Kokoro voice bank'}
    soundtrack=p/'soundtrack.json'
    if soundtrack.is_file():
        for x in ap.read(soundtrack).get('events',[]):
            n=x.get('name','')
            if re.fullmatch('[a-z_]+',n):names.add('assets/soundtrack/'+n+'.flac')
    else:
        # Older projects may lack a mix recipe; never claim they are cleared.
        names.add('Unrecorded soundtrack provenance')
    if obj.get('audio')=='assets/leo.m4a':names.add(obj['audio'])
    missing=sorted(n for n in names if not by.get(n,{}).get('reviewed'))
    result={'at':time.time(),'title':job.get('title',''),'digest':job.get('digest',''),
            'items':[by.get(n,{'name':n,'reviewed':False}) for n in sorted(names)],
            'unreviewed':missing,'status':'needs review' if missing else 'documented by owner',
            'note':'Not a copyright/Content ID match. User attestations are not legal clearance.'}
    ap.save(v2.audit_path('video',job['digest']).with_name('rights-'+job['digest']+'.json'),result)
    v2.write('production-last-rights.json',result)
    ap.say('V3 RIGHTS |',len(missing),'unreviewed local assets | not Content ID')
    if missing and production.settings()['strict_rights']:
        raise v2.Hold('Rights register needs owner review; local video retained',60)
    return result
