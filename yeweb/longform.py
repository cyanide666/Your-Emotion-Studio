"""Separate resumable landscape anthology export. Never touches the Shorts queue or uploader."""
import hashlib,json,os,re,sys,time,uuid,subprocess as sp,shutil
from pathlib import Path
import autopilot as ap
import ye_youtube as yt
from . import intelligence as v2, production, foley, quality, adaptive
from .engine import plain
import ye_shots1080 as shots

def state():return v2.read('production-long.json',{})
def write(s):v2.write('production-long.json',s)
def status():
    s=state()
    return {k:s.get(k) for k in ('id','state','count','chapter','stage','completed','output','error','title','frames','started')} if s else {}
def path(value):return plain(ap.ROOT/value)
def fresh_folder(prefix):
    d=plain(ap.film.TEMP/(prefix+'-'+uuid.uuid4().hex[:12]));d.mkdir(parents=True);return d
def new(count,mode):
    yt.require(type(count)==int and count in (4,6,8) and mode in ('mother','country','alternate'),'Choose 4, 6 or 8 fresh mini-stories.')
    last=state()
    yt.require(not last or last.get('state')=='complete','A landscape export is pending; resume it first.')
    s=dict(id=uuid.uuid4().hex[:16],state='pending',count=count,mode=mode,chapter=1,
           completed=[],stage='writing',started=time.time())
    write(s);return s

def wide_captions(src,dest):
    # Real new landscape composition, not central cropping or pillarboxing.
    # Convert the source ASS to 1920x1080 with smaller centered bottom-safe subtitles.
    content=src.read_text(encoding='utf-8-sig').replace('PlayResX: 1080','PlayResX: 1920').replace('PlayResY: 1920','PlayResY: 1080')
    content=re.sub(r'\\pos\(540,\d+\)',r'\\pos(960,925)',content)
    content=re.sub(r'\\fs(\d+)(?!\d)',lambda m:r'\fs'+str(max(30,min(72,round(int(m[1])*.60)))),content)
    content=content.replace('Style: Pop,Poppins,148','Style: Pop,Poppins,72')
    dest.write_text(content,encoding='utf8')

def render_chapter(obj,project,folder,node,ff):
    import copy
    layouts=copy.deepcopy(obj['shots'])
    for shot in layouts:
        if 'scene' in shot:
            cam=shot['scene']['camera']
            # Preserve the vertical framing; modest tighter horizontal composition for wide shots.
            cam['width']=max(1.1,round(cam['width']*.88,3))
    seq=ap.film.schedule(layouts)
    yt.require(all(f[1]>=200 for f in seq),'Landscape requires the dynamic story engine.')
    (folder/'shots').mkdir(exist_ok=True)
    folder=folder/'shots'
    cap=folder/'landscape.ass'
    if not cap.exists():wide_captions(ap.film.project_path(obj['captions']),cap)
    captions=ap.relative(cap)
    total=len(seq);first=0
    ap.say(f'RENDER | 1920x1080 | {total} frames | {len(obj["shots"])} shots')
    parts=[]
    for i,shot in enumerate(obj['shots'],1):
        ap.stop();ap.space()
        n=shot['frames'];part=folder/f's{i:03}.mp4';parts.append(part)
        ap.say(f'Shot {i}/{len(obj["shots"])} | {shot["action"]} | frames {first+1}-{first+n}')
        if shots.ready(part):ap.say('  REUSED')
        else:
            plan=folder/'timeline.json';ap.save(plan,seq[first:first+n])
            tmp=folder/(uuid.uuid4().hex+'.mp4');pro=enc=None
            workers=adaptive.before_shot()
            ap.say("PC AUTO |",workers,"workers | native landscape")
            try:
                pro=sp.Popen([node,'src/pixels_wide.cjs','1920',str(workers),str(plan)],cwd=ap.ROOT,stdout=sp.PIPE,stderr=sp.PIPE,creationflags=adaptive.priority())
                vf=f'scale=1920:1080:out_color_matrix=bt709,format=yuv420p,hqdn3d=3:2:2:2,setpts=PTS+{first},ass={captions}:fontsdir=assets/fonts,setpts=PTS-STARTPTS'
                enc=sp.Popen([ff,'-v','error','-nostdin','-n','-f','rawvideo','-pixel_format','rgb24','-video_size','1920x1080','-framerate','24','-i','pipe:0','-vf',vf,'-an','-c:v','libx264','-preset','fast','-bf','0','-threads',str(min(workers,4)),'-crf','18','-maxrate','12M','-bufsize','24M','-pix_fmt','yuv420p','-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709','-video_track_timescale','24000','-movie_timescale','24000','-progress','pipe:1','-nostats',str(tmp)],cwd=ap.ROOT,stdin=pro.stdout,stdout=sp.PIPE,creationflags=adaptive.priority())
                pro.stdout.close()
                for raw in pro.stderr:
                    line=raw.decode('utf8','replace').strip()
                    if line.startswith('FRAME '):ap.say('  Frame',first+int(line[6:]));ap.stop()
                progress=enc.communicate()[0].decode('utf8','replace')
                counts=re.findall(r'^frame=(\d+)$',progress,re.M)
                yt.require(pro.wait()==0 and enc.returncode==0 and counts and int(counts[-1])==n,'Landscape shot failed; cached shots retained.')
                os.replace(tmp,part);shots.save(part.with_suffix('.ok'),ap.checksum(part))
            finally:
                for p in (pro,enc):
                    if p is not None and p.poll() is None:p.kill();p.wait()
                tmp.unlink(missing_ok=True)
            ap.say(f'SHOT VERIFIED | {i}/{len(obj["shots"])} | {first+n} frames')
        first+=n
    ap.stop();dest=folder/'chapter.mp4'
    plan=folder/'concat.txt'
    plan.write_text(''.join("file '"+p.name+"'\nduration %.9f\n"%(shot['frames']/24) for p,shot in zip(parts,obj['shots'],strict=True)),encoding='ascii')
    if not dest.exists():
        tmp=folder/'join.tmp.mp4';tmp.unlink(missing_ok=True)
        sp.run([ff,'-v','error','-nostdin','-n','-f','concat','-safe','1','-i',str(plan),'-i',str(ap.film.project_path(obj['audio'])),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',str(tmp)],check=True)
        ap.film.verify(ff,tmp,total);os.replace(tmp,dest)
    ap.film.verify(ff,dest,total)
    # Check actual landscape stream and sample every scene for nonblank graphics.
    info=sp.run([ff,'-hide_banner','-nostdin','-i',str(dest)],capture_output=True,encoding='utf8',errors='replace').stderr
    yt.require(re.search(r'Video: h264[^\r\n]*\b1920x1080\b',info),'Expected true landscape output.')
    first=0
    for shot in obj['shots']:
        raw=sp.check_output([ff,'-v','error','-nostdin','-ss',str((first+shot['frames']//2)/24),'-i',str(dest),'-frames:v','1','-vf','scale=96:54,format=gray','-f','rawvideo','pipe:1'])
        yt.require(len(raw)==96*54 and max(raw)-min(raw)>10,'Landscape frame missing or flat.')
        first+=shot['frames']
    return dest,total

def render_join(s,ff):
    dest=plain(ap.film.OUT/('Your-Emotion-Landscape-'+s['id']+'.mp4'))
    plan=plain(ap.film.TEMP/('landscape-'+s['id']+'.txt'))
    entries=[]
    for rec in s['completed']:
        f=path(rec['file'])
        yt.require(f.is_file() and ap.checksum(f)==rec['sha256'],'Chapter cache changed; export preserved.')
        entries.append("file '"+ap.relative(f).removeprefix('work/')+"'\nduration %.9f\n"%(rec['frames']/24))
    plan.write_text(''.join(entries),encoding='ascii')
    if not dest.exists():
        tmp=dest.with_suffix('.tmp.mp4');tmp.unlink(missing_ok=True)
        # Re-encode only audio for gap-free concatenation, identical landscape video streams.
        sp.run([ff,'-v','error','-nostdin','-n','-f','concat','-safe','1','-i',str(plan),'-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',str(tmp)],check=True)
        ap.film.verify(ff,tmp,sum(c['frames'] for c in s['completed']));os.replace(tmp,dest)
    total=sum(c['frames'] for c in s['completed'])
    ap.film.verify(ff,dest,total)
    s.update(state='complete',stage='complete',output=ap.relative(dest),frames=total,error='')
    write(s)
    ap.save(dest.with_suffix('.json'),{'title':'Your Emotion — Original animated anthology','format':'1920x1080, 24 fps',
                                      'chapters':s['completed'],'frames':total,'sha256':ap.checksum(dest),'upload':'manual only'})
    ap.say('V3 LANDSCAPE READY |',dest.name,'|',round(total/24,1),'seconds | Local export only')

def run():
    from . import accounts
    import soundtrack, storymaker as sm
    import ye_writer as writer, ye_dynamic as dyn
    accounts.use_selected()
    s=state()
    yt.require(s and s['state']!='complete','No pending landscape export.')
    ap.settings();node,ff=ap.film.setup();s.update(state='running',error='');write(s)
    while s['chapter']<=s['count']:
        ap.stop();ap.space()
        chapter=s['chapter'];mode=s['mode']
        if mode=='alternate':mode='country' if chapter%2 else 'mother'
        ap.say('V3 LANDSCAPE | Chapter',chapter,'/',s['count'],'|',s['stage'])
        if s['stage']=='writing':
            until=s.get('until',0)
            if until>time.time():ap.wait(until)
            folder=fresh_folder('long-story')
            try:
                script=writer.generate(folder,ap.ROOT,list(ap.film.ACTIONS),'explainer' if mode=='country' else 'mother',ap.history(ap.state()))
                quality.script_check(script,folder)
            except (writer.Limited,dyn.Retry) as e:
                s['until']=time.time()+(e.seconds or 900);write(s);continue
            except ap.fresh.Rejected:
                s['until']=time.time()+90;write(s);continue
            ap.save(folder/'story.json',script)
            s.update(stage='script',script=ap.relative(folder/'story.json'),title=script['title'],until=0);write(s)
        if s['stage']=='script':
            ap.stop();folder=fresh_folder('long-voice')
            script=ap.read(path(s['script']))
            obj=sm.narrate(script,folder,ap.ROOT,ff,list(ap.film.ACTIONS))
            ap.save(folder/'dry.json',obj);s.update(stage='mix',dry=ap.relative(folder/'dry.json'));write(s)
        if s['stage']=='mix':
            ap.stop();folder=fresh_folder('long-film')
            from . import disclosure
            cfg=production.settings()
            obj=disclosure.mix_shorts(ap.read(path(s['dry'])),folder,ff,ai_music=cfg['ai_music'],use_foley=cfg['foley'])
            p=folder/'project.json';ap.save(p,obj)
            _,job=ap.inspect_project(p);quality.preflight(job)
            s.update(stage='render',project=ap.relative(p),job=job);write(s)
        if s['stage']=='render':
            ap.stop()
            p=path(s['project']);obj,job=ap.inspect_project(p)
            yt.require(job==s['job'],'Saved landscape project changed.')
            file,n=render_chapter(obj,p,p.parent,node,ff)
            s['completed'].append({'title':s['title'],'file':ap.relative(file),'sha256':ap.checksum(file),'frames':n,'story':s['script'],'series':mode})
            s['chapter']+=1;s['stage']='writing'
            for key in ('script','dry','project','job','title'):s.pop(key,None)
            write(s)
    ap.stop();render_join(s,ff)

def main():
    s=state()
    try:
        with ap.exclusive():
            run()
    except ap.StopRequested:
        s=state();s.update(state='paused',error='Stopped at a saved checkpoint');write(s);ap.say('STOPPED | Landscape checkpoint saved.')
    except Exception as e:
        s=state();s.update(state='paused',error='Landscape export paused; check local logs and connections.');write(s)
        ap.say('PAUSED | Landscape export: '+type(e).__name__);sys.exit(2)

if __name__=='__main__':main()
