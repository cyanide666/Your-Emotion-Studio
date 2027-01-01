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

def one_shot(folder,part,seq,first,subs,node,ff,width,workers,profile=None):
    plan=folder/'timeline.json'
    save(plan,seq)
    tmp=folder/('encoding-'+uuid.uuid4().hex[:10]+'.mp4')
    # The caption clock must stay on the complete timeline even if a previous shot was cached.
    vf=(f'scale={width}:{width*16//9}:flags=lanczos:out_color_matrix=bt709,format=yuv420p,'
        f'hqdn3d=3:2:2:2,setpts=PTS+{first},ass={subs}:fontsdir=assets/fonts,setpts=PTS-STARTPTS')
    cmd=[ff,'-loglevel','error','-nostdin','-n','-threads','2','-f','rawvideo','-pixel_format','rgb24',
         '-video_size',f'{width}x{width*16//9}','-framerate','24','-i','pipe:0','-map','0:v:0','-vf',vf,
         '-an','-c:v','libx264','-bf','0','-preset','fast','-threads',str(min(workers,4)),'-crf','18',
         '-maxrate','8M','-bufsize','14M','-pix_fmt','yuv420p','-colorspace','bt709',
         '-color_trc','bt709','-color_primaries','bt709','-video_track_timescale','24000',
         '-movie_timescale','24000','-progress','pipe:1','-nostats',str(tmp)]
    producer=encoder=None
    try:
        producer=sp.Popen([node,film.pixel_worker(seq,profile),str(width),str(workers),str(plan)],
                          cwd=film.ROOT,stdout=sp.PIPE,stderr=sp.PIPE)
        encoder=sp.Popen(cmd,cwd=film.ROOT,stdin=producer.stdout,stdout=sp.PIPE)
        producer.stdout.close()
        for raw in producer.stderr:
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
    width=720
    height=1280
    start=time.monotonic()
    seq=film.schedule(story['shots'])
    total=len(seq)
    captions=film.project_path(story['captions'])
    subs=captions.relative_to(film.ROOT).as_posix()
    audio=film.project_path(story['audio'])
    code=job['digest'][:20]
    folder=film.TEMP/'autopilot'/'shots'/code
    folder.mkdir(exist_ok=True,parents=True)
    dest=film.OUT/(story['series']+'-720x1280-auto-'+code+'.mp4')
    report_path=dest.with_suffix('.json')
    plan=folder/'concat.txt'
    started=folder/'started.json'
    if not started.exists():
        if dest.exists() or report_path.exists():
            raise RuntimeError('Existing output found. Review the MP4 and JSON first.')
        save(started,job['digest'])
    if film.read(started)!=job['digest']:
        raise RuntimeError('The render folder is already allocated.')
    parts=[]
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
            if ready(part):
                film.say('  REUSED')
            else:
                one_shot(folder,part,seq[first:first+n],first,subs,node,ff,width,workers,story.get("render_profile"))
            first+=n
        stop()
        space()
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
    folder=film.TEMP/'autopilot'/'shots'/digest[:20]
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
