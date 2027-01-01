"""Resumable 24 fps 3D rendering. Each completed shot is encoded once."""
import hashlib
import json
import os
import subprocess as sp
import time
import uuid
from pathlib import Path

import render as film

def save(path, data):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with temp.open('x',encoding='utf8') as stream:
            json.dump(data,stream,indent=2,ensure_ascii=False,allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)

def checksum(file):
    with file.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def ready(path):
    record=path.with_suffix('.ok')
    if not path.is_file() or not record.is_file():
        return False
    return film.read(record)==checksum(path)

def one_shot(folder,part,seq,first,subs,node,ff,width,workers,interrupt=None,profile=None):
    from yeweb import adaptive
    flags=adaptive.priority()
    plan=folder/'timeline.json'
    save(plan,seq)
    tmp=folder/('encoding-'+uuid.uuid4().hex[:10]+'.mp4')
    # The caption clock must stay on the complete timeline even if a previous shot was cached.
    vf=(f'scale={width}:{width*16//9}:flags=lanczos:out_color_matrix=bt709,format=yuv420p,'
        f'hqdn3d=3:2:2:2,setpts=PTS+{first},ass={subs}:fontsdir=assets/fonts,setpts=PTS-STARTPTS')
    cmd=[ff,'-loglevel','error','-nostdin','-n','-threads','2','-f','rawvideo','-pixel_format','rgb24',
         '-video_size',f'{width}x{width*16//9}','-framerate','24','-i','pipe:0','-map','0:v:0','-vf',vf,
         '-an','-c:v','libx264','-bf','0','-preset','fast','-threads',str(min(workers,4)),'-crf','18',
         '-maxrate','12M','-bufsize','24M','-pix_fmt','yuv420p','-colorspace','bt709',
         '-color_trc','bt709','-color_primaries','bt709','-video_track_timescale','24000',
         '-movie_timescale','24000','-stats_period','60','-progress','pipe:1','-nostats',str(tmp)]
    producer=encoder=None
    try:
        args=[node,film.pixel_worker(seq,profile),str(width),str(workers),str(plan)]
        env=os.environ.copy()
        if env.get('YE_LIVE_SESSION') and width==1080:
            args[1:1]=['--require',str(film.ROOT/'src'/'live_capture.cjs')]
            env.update(YE_LIVE_RENDER=folder.name,YE_LIVE_FIRST=str(first))
        producer=sp.Popen(args,cwd=film.ROOT,stdout=sp.PIPE,stderr=sp.PIPE,creationflags=flags,env=env)
        encoder=sp.Popen(cmd,cwd=film.ROOT,stdin=producer.stdout,stdout=sp.PIPE,creationflags=flags)
        producer.stdout.close()
        for raw in producer.stderr:
            if interrupt:interrupt()
            line=raw.decode('utf8','replace').strip()
            if line.startswith('FRAME '):
                film.say('  Frame',str(int(line[6:])+first))
            else:
                film.say(line)
        summary=encoder.communicate()[0].decode('utf8','replace').splitlines()
        counts=[int(v.partition('=')[2]) for v in summary if v.startswith('frame=')]
        if producer.wait() or encoder.returncode or not counts or counts[-1]!=len(seq):
            raise RuntimeError('Shot interrupted. Completed shots remain in the local cache.')
        os.replace(tmp,part)
        save(part.with_suffix('.ok'),checksum(part))
    finally:
        for obj in (producer,encoder):
            if obj is not None and obj.poll() is None:
                obj.kill()
                obj.wait()
        tmp.unlink(missing_ok=True)

def render_cached(story,path,job,ff,node,workers,space,stop):
    from yeweb import adaptive
    width=1080
    height=1920
    new_frames=0;reused_frames=0;worker_peak=0
    start=time.monotonic()
    seq=film.schedule(story['shots'])
    total=len(seq)
    captions=film.project_path(story['captions'])
    subs=captions.relative_to(film.ROOT).as_posix()
    audio=film.project_path(story['audio'])
    code=job['digest'][:20]
    folder=film.TEMP/'autopilot'/'shots1080'/code
    if folder.resolve()!=folder or not folder.is_relative_to(film.ROOT):
        raise RuntimeError('Invalid render cache path.')
    folder.mkdir(exist_ok=True,parents=True)
    dest=film.OUT/(story['series']+'-1080x1920-ye-'+code+'.mp4')
    report_path=dest.with_suffix('.json')
    plan=folder/'concat.txt'
    started=folder/'started.json'
    if dest.resolve()!=dest or report_path.resolve()!=report_path or started.resolve()!=started:
        raise RuntimeError('Redirected output. Stopping.')
    if not started.exists():
        if dest.exists() or report_path.exists():
            raise RuntimeError('Existing output found. Review the MP4 and JSON first.')
        save(started,job['digest'])
    if film.read(started)!=job['digest']:
        raise RuntimeError('The render folder is already allocated.')
    parts=[]
    from yeweb import live
    live.emit('RENDER',code)
    film.say(f"RENDER | {width}x{height} | {total} frames | {len(story['shots'])} shots")
    if not dest.exists():
        first=0
        for i,shot in enumerate(story['shots'],1):
            stop()
            space()
            part=folder/('s%03d.mp4'%i)
            parts.append(part)
            n=shot['frames']
            film.say(f"Shot {i}/{len(story['shots'])} | {shot['action']} | frames {first+1}-{first+n}")
            if part.resolve()!=part or part.with_suffix('.ok').resolve()!=part.with_suffix('.ok'):
                raise RuntimeError('Redirected shot.')
            if ready(part):
                reused_frames+=n
                film.say('  REUSED')
            else:
                count=adaptive.before_shot(workers,stop)
                worker_peak=max(worker_peak,count)
                film.say("PC AUTO |",count,"workers | native 1080p")
                one_shot(folder,part,seq[first:first+n],first,subs,node,ff,width,count,
                         lambda:stop() if (film.ROOT/'autopilot-data'/'emergency.request').exists() else None,story.get("render_profile"))
                new_frames+=n
                film.say(f'SHOT VERIFIED | {i}/{len(story["shots"])} | {first+n} frames')
            first+=n
        stop()
        space()
        film.say('FINALIZING VIDEO | Joining shots, audio and checking final MP4')
        plan.write_text(''.join("file '"+p.name+"'\nduration %.9f\n"%(s['frames']/24)
                                  for p,s in zip(parts,story['shots'],strict=True)),encoding='ascii')
        tmp=folder/('joining-'+uuid.uuid4().hex[:10]+'.mp4')
        try:
            sp.run([ff,'-nostdin','-v','error','-n','-f','concat','-safe','1','-i',str(plan),
                    '-i',str(audio),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k',
                    '-metadata','title='+story['title'],'-movflags','+faststart','-video_track_timescale','24000',
                    '-movie_timescale','24000',str(tmp)],check=True,cwd=film.ROOT)
            film.verify(ff,tmp,total)
            if dest.exists():
                raise RuntimeError('Destination appeared while joining. Preserved both inputs.')
            tmp.rename(dest)
        finally:
            tmp.unlink(missing_ok=True)
    else:
        film.say('Checking previously joined MP4...')
        film.verify(ff,dest,total)
    report={'title':story['title'],'file':str(dest),'width':width,'height':height,'fps':24,'frames':total,
            'seconds':total/24,'render_time':round(time.monotonic()-start,2),'autopilot_digest':job['digest'],
            'project':path.relative_to(film.ROOT).as_posix(),
            'cast':[{'speaker':s.get('speaker'),'voice':s.get('voice')} for s in story['shots']]}
    if story.get('render_profile'):
        report.update(render_profile=story['render_profile'],new_frames=new_frames,reused_frames=reused_frames,worker_peak=worker_peak)
    for k in ('topic','source','sound','series','edition'):
        if story.get(k): report[k]=story[k]
    if report_path.exists():
        if film.read(report_path).get('autopilot_digest')!=job['digest']:
            raise RuntimeError('Unrelated output report. Preserved.')
    else:
        save(report_path,report)
    film.say('VIDEO READY:',dest)
    return dest

def release(digest):
    # Only remove our intermediate shot files after a verified movie and durable receipt.
    folder=film.TEMP/'autopilot'/'shots1080'/digest[:20]
    if folder.resolve()!=folder or not folder.is_relative_to(film.ROOT):return
    try:
        if not (folder/'started.json').is_file() or film.read(folder/'started.json')!=digest:
            return
        for p in folder.iterdir():
            if p.name in ('timeline.json','concat.txt','started.json') or (
                    len(p.stem)==4 and p.stem[0]=='s' and p.stem[1:].isdigit() and p.suffix in ('.ok','.mp4')):
                p.unlink(missing_ok=True)
        if not any(folder.iterdir()):folder.rmdir()
    except (OSError, ValueError):
        film.say('Some shot cache files were retained.')
