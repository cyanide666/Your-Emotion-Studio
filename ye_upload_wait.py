"""Persistent channel upload-limit backoff shared by the CLI and Studio."""
import math
import time
from datetime import datetime
import autopilot as ap
import ye_youtube as yt

FILE=ap.DATA/'youtube-upload-wait.json'
WINDOW=24*60*60
REASON='uploadLimitExceeded'

def check_path():
    for p in (ap.DATA,FILE):
        if p.resolve()!=p or p.is_symlink():
            raise yt.Problem('Unexpected upload-wait path. Check local files.')

def until():
    check_path()
    if not FILE.exists():
        return 0.0
    data=ap.read(FILE)
    value=data.get('until') if isinstance(data,dict) else None
    yt.require(isinstance(data,dict) and data.get('reason')==REASON
               and type(value) in (float,int) and math.isfinite(value)
               and value>=0,'Invalid saved YouTube wait record. Check local files.')
    return value

def remember():
    check_path()
    value=max(until(),time.time()+WINDOW)
    ap.save(FILE,{'version':1,'reason':REASON,'until':value})
    return value

def seed():
    """Record a limit already reported to this user, once."""
    if not FILE.exists():
        return remember()
    return until()

def wait():
    target=until()
    if target>time.time():
        when=datetime.fromtimestamp(target,yt.DHAKA).strftime('%Y-%m-%d %H:%M:%S')
        ap.say('YOUTUBE LIMIT WAIT | Local MP4 retained | Next attempt',when,'configured local')
        ap.wait(target)

def limited(err):
    return isinstance(err,yt.Problem) and str(err).startswith('YouTube upload HTTP 400 (uploadLimitExceeded).')
