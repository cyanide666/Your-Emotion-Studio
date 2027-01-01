"""Per-install identity. No owner details or credentials in the distribution."""
from pathlib import Path
import json,re
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parent
FILE=ROOT/'channel-profile.json'
def validate(d):
    if type(d)!=dict or set(d)!={'title','handle','port','child','zone'}:raise ValueError('Invalid local channel profile.')
    title=d['title'];handle=d['handle']
    if not isinstance(title,str) or not 1<=len(title)<=100 or title.strip()!=title or not all(c.isprintable() for c in title):raise ValueError('Enter the exact YouTube channel title.')
    if not isinstance(handle,str) or not re.fullmatch(r'@[A-Za-z0-9_.-]{3,30}',handle):raise ValueError('Enter an ASCII YouTube @handle.')
    if d['child'] is not False or type(d['port'])!=int or not 8765<=d['port']<=8799:raise ValueError('Invalid local profile port.')
    if not isinstance(d['zone'],str) or not re.fullmatch(r'[A-Za-z0-9_+/-]{1,80}',d['zone']):raise ValueError('Use an IANA timezone such as Asia/Dhaka or UTC.')
    ZoneInfo(d['zone'])
    return dict(d)
def read():
    if not FILE.exists():return None
    if FILE.resolve()!=FILE or FILE.is_symlink() or FILE.stat().st_size>4096:raise ValueError('Invalid profile file.')
    return validate(json.loads(FILE.read_text(encoding='utf-8-sig')))
def configured():
    d=read()
    if d is None:raise RuntimeError('Run Setup-Your-Emotion.cmd first to select your channel.')
    return d
