"""Separate local channel workspaces. Copy only program and explicitly shared generic assets.
No existing grant, journal, upload, work, cache, profile or existing OAuth binding is copied."""
import hashlib, os, re, shutil, sys, time, socket, subprocess as sp
from pathlib import Path
import autopilot as ap
import ye_youtube as yt
from .engine import plain
from . import intelligence as v2
from . import calendar

PROFILE_FILE='channel-profile.json'
from channel_config import configured
def read_profile():return configured()
def registered():return []
def create(*args,**kwargs):
    raise yt.Problem('Use a separate clean checkout and first-time setup for another channel.')
def launch(*args,**kwargs):
    raise yt.Problem('Open the other installation using its own launcher.')
def startup_path():
    yt.require(os.name=='nt' and os.environ.get('APPDATA'),'Windows user Startup is unavailable.')
    base=Path(os.environ['APPDATA'])/'Microsoft'/'Windows'/'Start Menu'/'Programs'/'Startup'
    yt.require(base.is_dir(),'Windows Startup folder unavailable.')
    # A tiny launcher on the system drive; all queues, output, and program remain on the project drive.
    return plain(base/('Your-Emotion-'+hashlib.sha256(str(ap.ROOT).casefold().encode()).hexdigest()[:12]+'.cmd'))

def launcher():
    p=str(ap.ROOT);py=str(Path(sys.executable).resolve())
    yt.require(not any(c in p+py for c in '%!\r\n"'),'Unsupported Windows launcher path.')
    return ('@echo off\r\nsetlocal\r\ncd /d "'+p+'"\r\n"'+py+'" -u "'+p+'\\ye_studio.py" --autostart\r\n').encode('utf-8')

def startup(enable):
    from . import production
    yt.require(type(enable)==bool,'Invalid startup toggle.')
    p=startup_path();data=launcher()
    if p.exists():yt.require(p.read_bytes()==data,'Existing startup file differs. No changes made.')
    if enable:
        if not p.exists():
            with p.open('xb') as f:f.write(data)
    else:p.unlink(missing_ok=True)
    v2.write('production-settings.json',dict(production.settings(),startup=enable))

def intent(running,mode='both'):
    yt.require(mode in ('make','release','both'),'Unknown startup mode.')
    v2.write('production-start-intent.json',{'running':bool(running),'at':time.time(),'mode':mode})
def resume_mode():
    mode=v2.read('production-start-intent.json',{}).get('mode','both')
    return mode if mode in ('make','release','both') else 'both'
def wants_resume():
    from . import production
    return production.settings()['startup'] and v2.read('production-start-intent.json',{}).get('running') is True
