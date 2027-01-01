"""Your Emotion 3D. Standard Python, Node and FFmpeg. All renders stay local."""
from pathlib import Path
import soundtrack
import series
import argparse, json, os, re, shutil, subprocess as sp, sys, time, uuid
from datetime import datetime
ROOT = Path(__file__).resolve().parent
OUT = ROOT / "output"
TOOLS = ROOT / "tools"
TEMP = ROOT / "work"
FPS = 24
ACTIONS = {
    "kept_coin":(0,96,9), "together":(0,96,10), "hands_close":(0,96,11), "child_note":(0,96,12),
    "hide_coin": (0, 76, 0), "limp_home": (77, 152, 0), "save_coin": (153, 231, 0),
    "coin_detail": (0, 36, 0), "mother_worries": (34, 76, 0),
    "rain_walk": (77, 111, 0), "torn_boot": (119, 152, 0),
    "coin_falls": (174, 210, 0), "mother_smiles": (207, 231, 0),
    "say_adult_man": (0,76,5), "say_adult_woman": (0,76,6),
    "say_elderly_man": (0,76,7), "say_elderly_woman": (0,76,8),
    "gift_box": (0, 76, 1), "new_boots": (77, 152, 2),
    "thank_you": (0, 76, 3), "hopeful_walk": (77, 152, 4),
}
from explainers import SHOTS
ACTIONS.update({key:(0,96,mode) for key,(mode,desc) in SHOTS.items()})
from ye_fresh import EMOTION_SHOTS
import ye_dynamic as dyn
ACTIONS.update({key:(0,96,mode) for key,(mode,desc) in EMOTION_SHOTS.items()})

ACTIONS.update(dyn.ACTIONS)

def pixel_worker(seq,profile=None):
    check(profile in (None,'smart-v4'),'Unknown renderer profile.')
    if any(frame[1]>=200 for frame in seq):
        check(all(frame[1]>=200 for frame in seq),'Dynamic and static shot formats cannot be mixed.')
        return 'src/pixels_smart.cjs' if profile=='smart-v4' else 'src/pixels_dynamic.cjs'
    check(profile is None,'Smart renderer requires dynamic scenes.')
    return 'src/pixels_unique.cjs' if any(frame[1]>=50 for frame in seq) else 'src/pixels.cjs'


def say(*args): print(*args,flush=True)
def check(ok,msg):
    if not ok: raise ValueError(msg)
def read(path): return json.loads(path.read_text(encoding="utf-8-sig"))
def write(path,data): path.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
def project_path(value):
    p=(ROOT/value).resolve()
    check(p.is_relative_to(ROOT) and p.is_file(),f"Expected a file inside this project: {value}")
    return p
def works(ff):
    if not ff: return False
    try:
        sp.run([str(ff),'-nostdin','-loglevel','error','-f','lavfi','-i','color=s=90x160:d=0.1',
                '-vf','ass=assets/test.ass:fontsdir=assets/fonts','-frames:v','1','-c:v','libx264','-f','null','-'],
                cwd=ROOT,stdout=sp.DEVNULL,stderr=sp.DEVNULL,check=True,timeout=18)
        return True
    except (OSError,sp.SubprocessError):return False

def find_ffmpeg():
    candidates=[shutil.which("ffmpeg"),*sorted(TOOLS.glob('ffmpeg-win/imageio_ffmpeg/binaries/ffmpeg*.exe'))]
    for c in candidates:
        if works(c):return str(c)
    check(os.name=='nt' and sys.maxsize>2**32,"A 64-bit Windows Python or an FFmpeg build with libass and x264 is required.")
    say('Getting the verified FFmpeg wheel onto the project drive (about 31 MB)...')
    req=TEMP/'ffmpeg.txt'
    req.write_text('imageio-ffmpeg==0.6.0 --hash=sha256:02fa47c83703c37df6bfe4896aab339013f62bf02c5ebf2dce6da56af04ffc0a\n',encoding='ascii')
    dest=TOOLS/'ffmpeg-win'
    cmd=[sys.executable,'-m','pip','install','--disable-pip-version-check','--no-cache-dir',
         '--no-warn-script-location','--only-binary=:all:','--no-deps','--require-hashes','--target',str(dest),
         '--upgrade','-r',str(req)]
    sp.run(cmd,check=True,cwd=ROOT)
    for c in dest.glob('imageio_ffmpeg/binaries/ffmpeg*.exe'):
        if works(c):return str(c)
    raise RuntimeError('Unable to use FFmpeg with x264 and ASS captions.')
def setup():
    for folder in [TEMP,TOOLS,OUT]:folder.mkdir(exist_ok=True)
    os.environ.update({k:str(TEMP) for k in ('TEMP','TMP','TMPDIR')})
    os.environ['PIP_CACHE_DIR']=str(TOOLS/'pip-cache')
    node=shutil.which("node")
    check(node,"Node.js was not found. Use the PowerShell session where npm is available.")
    version=sp.check_output([node,'--version'],text=True).strip()
    say("Node",version,"| CPU renderer | 24 fps")
    check(int(version.lstrip('v').split('.')[0])>=18,'This project needs Node.js 18 or higher.')
    for f in ('src/pixels.cjs','src/film.wasm','assets/test.ass','assets/fonts/Poppins_700Bold.ttf'):project_path(f)
    ff=find_ffmpeg()
    say('FFmpeg:',ff)
    return node,ff

def schedule(shots):
    check(isinstance(shots,list) and 1<=len(shots)<=100,"Expected 1-100 shots.")
    seq=[]
    for shot in shots:
        a,n=shot['action'],shot['frames']
        check(a in ACTIONS,f"Unknown action {a}")
        check(type(n)==int and 1<=n<=720 and len(seq)+n<=FPS*300,'Invalid shot length or project too long.')
        lo,hi,v=ACTIONS[a]
        poses=shot.get('poses')
        if poses:
            check(len(poses)==n and all(len(p)==3 and all(isinstance(x,(float,int)) and 0<=x<=1 for x in p) for p in poses),
                  'Invalid mouth timeline.')
        if v>=200:
            data=dyn.encode(shot.get('scene'),shot.get('speaker','narrator'))
            seq.extend([[lo+(hi-lo)*i/max(n-1,1),v]+(list(poses[i]) if poses else [0,0,0])+[data] for i in range(n)])
        else:
            seq.extend([[lo+(hi-lo)*i/max(n-1,1),v]+(list(poses[i]) if poses else []) for i in range(n)])
    return seq
def verify(ff,path,expected):
    desc=sp.run([ff,'-hide_banner','-nostdin','-i',str(path)],capture_output=True,encoding='utf8',errors='replace').stderr
    check('Audio: aac' in desc and 'Video: h264' in desc,'Missing H.264 or AAC track.')
    info=sp.run([ff,'-nostdin','-v','error','-xerror','-i',str(path),'-map','0:v:0','-map','0:a:0',
                 '-progress','pipe:1','-nostats','-f','null','-'],stdout=sp.PIPE,text=True,check=True)
    nums=re.findall(r'^frame=\s*(\d+)',info.stdout,re.M)
    check(nums and int(nums[-1])==expected,'Incomplete render detected. No final file was published.')
def render(story,node,ff,width,jobs,folder):
    seq=schedule(story['shots'])
    name=story['id']
    check(re.fullmatch('[a-z0-9][a-z0-9-]{0,58}',name),'Use a short lowercase project ID.')
    audio=project_path(story['audio'])
    subs=project_path(story['captions']).relative_to(ROOT).as_posix()
    check(re.fullmatch(r'[a-zA-Z0-9._/-]+\.ass',subs),'Please use a plain caption file path.')
    plan=folder/'sequence.json'
    write(plan,seq)
    dest=OUT/(name+'-'+str(width)+'x'+str(width*16//9)+'-'+folder.name+'.mp4')
    partial=folder/'render.mp4'
    h=width*16//9
    duration=len(seq)/FPS
    say(f"RENDER START | {width}x{h} | {duration:.2f}s | {len(seq)} frames | {jobs} workers")
    start=time.monotonic()
    vf=(f"scale={width}:{h}:flags=lanczos:out_color_matrix=bt709,format=yuv420p,"
        f"hqdn3d=3:2:2:2,ass={subs}:fontsdir=assets/fonts")
    cmd=[ff,'-loglevel','error','-nostdin','-n','-threads','2','-f','rawvideo','-pixel_format','rgb24',
         '-video_size',f'{width}x{h}','-framerate',str(FPS),'-i','pipe:0','-i',str(audio),'-vf',vf,
         '-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','fast','-threads',str(min(jobs,4)),
         '-crf','18','-maxrate','8M','-bufsize','14M','-pix_fmt','yuv420p','-colorspace','bt709',
         '-color_trc','bt709','-color_primaries','bt709']
    if audio==ROOT/'assets'/'leo.m4a':cmd+=['-c:a','copy']
    else:cmd+=['-af','apad','-c:a','aac','-b:a','192k']
    cmd+=['-metadata','title='+story['title'],'-movflags','+faststart','-t',f'{duration:.7f}',str(partial)]
    prod=sp.Popen([node,pixel_worker(seq,story.get("render_profile")),str(width),str(jobs),str(plan)],cwd=ROOT,stdout=sp.PIPE,stderr=sp.PIPE)
    enc=None
    try:
        enc=sp.Popen(cmd,cwd=ROOT,stdin=prod.stdout)
        prod.stdout.close()
        for msg in prod.stderr:
            line=msg.decode('utf-8','replace').strip()
            if line.startswith('FRAME '):
                n=int(line[6:])
                sec=time.monotonic()-start
                eta=f" | ~{sec*(len(seq)-n)/n:.0f}s left" if n>=12 else ''
                say(f"{n}/{len(seq)} frames | {n/len(seq):.0%} | {sec:.1f}s"+eta)
            else:say(line)
        a=prod.wait()
        b=enc.wait()
        check(a==0 and b==0,f'Render stopped. Node exit {a}, FFmpeg exit {b}.')
    finally:
        for process in (prod,enc):
            if process and process.poll() is None:
                process.kill()
                process.wait()
    verify(ff,partial,len(seq))
    partial.rename(dest)
    report={'title':story['title'],'file':str(dest),'width':width,'height':h,'fps':FPS,
            'frames':len(seq),'seconds':duration,'render_time':round(time.monotonic()-start,2)}
    for key in ('topic','source','sound','series','edition'):
        if story.get(key):report[key]=story[key]
    report['project']=(folder/'project.json').relative_to(ROOT).as_posix()
    report['cast']=[{'speaker':s['speaker'],'voice':s.get('voice')} for s in story['shots'] if 'speaker' in s]
    write(dest.with_suffix('.json'),report)
    say(f"RENDER TIME: {report['render_time']} seconds")
    say('VIDEO READY:',dest)
    return dest

def previous_video(value):
    if value=='latest':
        files=sorted(OUT.glob('*.mp4'),key=lambda p:p.stat().st_mtime_ns,reverse=True)
    else:
        f=project_path(value)
        check(f.suffix.lower()=='.mp4' and f.parent==OUT,'Use the original MP4 from this project output folder.')
        files=[f]
    for f in files:
        try:
            video=project_path(f)
            report=read(project_path(video.with_suffix('.json')))
            project=read(project_path(report['project']))
            if project['audio']=='assets/leo.m4a':
                if value=='latest':continue
                raise ValueError('Leo already has a mixed soundtrack. Choose a generated story.')
            count=len(schedule(project['shots']))
            check(report['frames']==count and report['fps']==FPS,'Video report timing differs from the project.')
            project_path(project.get('audio_dry') or project['audio'])
            return video,report,project
        except (TypeError,KeyError,ValueError,OSError):
            if value!='latest':raise
    raise ValueError('No story MP4 with its report, project and voice track found. Try --listen or render a story first.')

def remix(value,preset,ff,folder):
    src,report,story=previous_video(value)
    say('VIDEO SOURCE:',src)
    story=soundtrack.apply(story,preset or 'off',ff,ROOT,folder)
    audio=project_path(story['audio'])
    write(folder/'project.json',story)
    partial=folder/'render.mp4'
    dest=OUT/('remix-'+folder.name+'.mp4')
    started=time.monotonic()
    cmd=[ff,'-nostdin','-n','-v','error','-i',str(src),'-i',str(audio),
         '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k',
         '-movflags','+faststart',str(partial)]
    sp.run(cmd,check=True)
    verify(ff,partial,report['frames'])
    partial.rename(dest)
    report.update(file=str(dest),sound=story['sound'],remixed_from=src.name,
                  project=(folder/'project.json').relative_to(ROOT).as_posix(),
                  render_time=round(time.monotonic()-started,2))
    write(dest.with_suffix('.json'),report)
    say('VIDEO READY:',dest)
    return dest

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--width',type=int,choices=[270,360,540,720,1080],default=1080)
    parser.add_argument('--workers',type=int,choices=range(1,9),default=max(1,min(4,(os.cpu_count() or 4)-1)))
    parser.add_argument('--listen',action='store_true',help='Play the mixed soundtrack without rendering video. Defaults to the snow story.')
    parser.add_argument('--sound',choices=soundtrack.PRESETS,help='Background sound. Public edition defaults to off; music assets are not bundled. Saved mixes are reused.')
    parser.add_argument('--no-open',action='store_true')
    parser.add_argument('--mode',choices=['auto','explainer','mother','family'],default='auto',help='New stories alternate between a country fact and a fictional story about Mom.')
    arg=parser.add_mutually_exclusive_group()
    arg.add_argument('--pair',action='store_true',help='Render the two included Shorts locally, skipping completed copies at this size and mix.')
    arg.add_argument('--story',help='Story JSON path inside the project')
    arg.add_argument('--new',action='store_true',help='Write a new English micro-story with your logged-in Codex CLI')
    arg.add_argument('--remix',nargs='?',const='latest',metavar='MP4',help='Use the latest compatible MP4 or name one from output. Keep the video stream unchanged.')
    arg.add_argument('--check',action='store_true')
    arg.add_argument('--voices',action='store_true',help='Play a five-speaker sound check without rendering')
    args=parser.parse_args()
    if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(errors='replace')
    if args.listen and (args.check or args.voices or args.remix):
        parser.error('Use --listen with a story, --new or on its own.')
    if args.voices:
        import cast_engine
        cast_engine.preview(not args.no_open)
        return
    node=None
    if args.listen or args.remix:
        for f in (TEMP,TOOLS,OUT):f.mkdir(parents=True,exist_ok=True)
        os.environ.update({k:str(TEMP) for k in ('TEMP','TMP','TMPDIR')})
        os.environ['PIP_CACHE_DIR']=str(TOOLS/'pip-cache')
        ff=find_ffmpeg()
    else:node,ff=setup()
    if args.check:
        schedule([{'action':'hide_coin','frames':1}])
        say('SETUP READY')
        return
    if args.pair:
        import storymaker
        completed=[]
        for i,relative in enumerate(series.PAIR,1):
            script=storymaker.validate(read(project_path(relative)),list(ACTIONS))
            series.validate(script, 'explainer' if i==1 else 'mother',script.get('topic'))
            say(f'[{i}/2]',script['title'])
            if script.get('source'):say('SOURCE:',script['source'])
            existing=None if args.listen else series.previous(ROOT,script['edition'],args.width,args.sound)
            if existing:
                say('ALREADY READY:',existing)
                completed.append(existing)
                continue
            args.story=relative
            completed.append(produce(args,node,ff))
        say('STORY PAIR AUDIO READY' if args.listen else 'STORY PAIR COMPLETE')
        for path in completed:say('  ',path)
        if not args.no_open and os.name=='nt':
            try:os.startfile(str(completed[0]))
            except OSError:say('Open the files above in your player.')
        return
    produce(args,node,ff)

def produce(args,node,ff):
    folder=TEMP/(datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:6])
    folder.mkdir()
    if args.remix:
        dest=remix(args.remix,args.sound,ff,folder)
        if not args.no_open and os.name=='nt':
            try:os.startfile(str(dest))
            except OSError:say('Open the MP4 above in your player.')
        return
    if args.new:
        import cast_engine
        cast_engine.config()
        cast_engine.runtime()
        import storymaker
        mode=series.next_mode(ROOT) if args.mode=='auto' else args.mode
        say('STORY TYPE:', 'country' if mode=='explainer' else mode)
        story=storymaker.generate(folder,ROOT,ff,list(ACTIONS),mode)
    else:
        story=read(project_path(args.story or "stories/moms-coin.json"))
        if 'lines' in story:
            import storymaker
            story=storymaker.narrate(story,folder,ROOT,ff,list(ACTIONS))
    schedule(story['shots'])
    story=soundtrack.apply(story,args.sound,ff,ROOT,folder)
    write(folder/'project.json',story)
    if args.listen:
        dest=project_path(story['audio'])
        check(dest.suffix.lower() in ('.wav','.m4a','.mp3','.aac','.flac','.ogg'),'Expected a local audio file.')
        say('AUDIO READY:',dest)
        say('REUSE FOR VIDEO: python .\\render.py --story "'+str((folder/'project.json').relative_to(ROOT))+'" --width '+str(args.width))
    else:
        dest=render(story,node,ff,args.width,args.workers,folder)
    if args.pair:return dest
    if not args.no_open and os.name=='nt':
        try:os.startfile(str(dest))
        except OSError: say('Open the file above in your player.')
if __name__=='__main__':
    try:main()
    except KeyboardInterrupt:sys.exit("Stopped. Earlier renders are unchanged.")
    except (OSError,KeyError,ValueError,TypeError,RuntimeError,sp.SubprocessError) as exc:
        sys.exit(f'SETUP OR RENDER STOPPED: {exc}')
