"""Local-only catalogue and playback of complete renderer outputs. Never modify the queue."""
import hashlib
import os
from pathlib import Path
import re
import stat

import autopilot as ap
from ye_youtube import Problem, require, display
from . import engine

MAX_PREVIEW = 256 * 1024**2
ID_RE = re.compile(r'[0-9a-f]{64}')
# All entries come from the fixed, top-level output directory, not client paths.
def file_identity(s):
    require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and s.st_size > 0
            and not getattr(s,'st_file_attributes',0) & 0x400,'Not an ordinary completed MP4.')
    return (str(s.st_dev), str(s.st_ino), s.st_size, s.st_mtime_ns)

def entry(path):
    root = engine.plain(ap.ROOT/'output')
    require(path.parent == root and path.suffix.lower()=='.mp4'
            and not path.name.lower().endswith('.tmp.mp4'),'Not a completed output.')
    engine.plain(path)
    identity = file_identity(path.lstat())
    report_path=engine.plain(path.with_suffix('.json'))
    report_stat=report_path.lstat()
    require(stat.S_ISREG(report_stat.st_mode) and report_stat.st_nlink==1 and 0<report_stat.st_size<=2*1024**2,
            'No completed render report.')
    report=ap.read(report_path)
    require(isinstance(report,dict) and type(report.get('frames')) is int and report['frames']>0
            and isinstance(report.get('title'),str) and bool(report['title'].strip()),'Invalid render report.')
    # Normal renders record their final absolute MP4 path. Landscape renders use their own fixed name + format.
    if 'file' in report:
        require(isinstance(report['file'],str) and Path(report['file']).name==path.name
                and type(report.get('width')) is int and type(report.get('height')) is int
                and type(report.get('fps')) is int and 0<report['fps']<=120,'Invalid completed render report.')
        fps=report['fps']
        resolution=f"{report['width']} × {report['height']}"
    else:
        require(re.fullmatch(r'Your-Emotion-Landscape-[A-Za-z0-9_-]+\.mp4',path.name) and
                report.get('format')=='1920x1080, 24 fps' and isinstance(report.get('chapters'),list)
                and ID_RE.fullmatch(str(report.get('sha256',''))),'Invalid landscape render report.')
        fps=24;resolution='1920 × 1080'
    media_id=hashlib.sha256(repr((path.name,identity)).encode('utf-8')).hexdigest()
    row={'id':media_id,'title':display(report['title']),'file':ap.relative(path),'frames':report['frames'],
         'seconds':round(report['frames']/fps,1),'resolution':resolution,'bytes':identity[2],
         'inline':identity[2]<=MAX_PREVIEW,'mtime_ns':identity[3]}
    return row,identity

def catalogue():
    root=engine.plain(ap.ROOT/'output')
    if not root.is_dir():return []
    entries=[]
    for path in root.iterdir():
        if path.suffix.lower()!='.mp4':continue
        try:
            row,_=entry(path);entries.append(row)
        except (Problem,OSError,ValueError,TypeError,KeyError):continue
    return sorted(entries,key=lambda x:(x['mtime_ns'],x['file']),reverse=True)

def resolve(media_id):
    require(isinstance(media_id,str) and ID_RE.fullmatch(media_id),'Invalid local video selection.')
    root=engine.plain(ap.ROOT/'output')
    if root.is_dir():
        for path in root.iterdir():
            if path.suffix.lower()!='.mp4':continue
            try:row,identity=entry(path)
            except (Problem,OSError,ValueError,TypeError,KeyError):continue
            if row['id']==media_id:return path,row,identity
    raise Problem('Local video is no longer available. It may have already been uploaded and deleted.')

def read_video(media_id):
    path,row,identity=resolve(media_id)
    require(row['inline'],'This video is too large for the inline preview. Use the Windows player.')
    try:
        engine.plain(path)
        # Keep the handle open only for the local read, never throughout playback.
        fd=os.open(path,os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0))
        with os.fdopen(fd,'rb') as stream:
            require(file_identity(os.fstat(stream.fileno()))==identity,'Local video changed. Refresh the list.')
            data=stream.read(identity[2]+1)
            require(len(data)==identity[2] and file_identity(os.fstat(stream.fileno()))==identity,
                    'Local video changed. Refresh the list.')
        return data
    except OSError:
        raise Problem('Local video is unavailable or being finalized. Refresh the list.') from None

def open_native(media_id):
    require(os.name=='nt','Windows media player is available on your PC.')
    path,_,identity=resolve(media_id)
    try:
        require(file_identity(engine.plain(path).lstat())==identity,'Local video changed. Refresh the list.')
        os.startfile(str(path),'open')
    except OSError:
        raise Problem('Local player could not open the video. It may have been uploaded and deleted.') from None
