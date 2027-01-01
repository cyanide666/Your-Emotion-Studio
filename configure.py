"""Interactive configuration for a fresh Windows checkout. No OAuth until Studio."""
import json,socket
from pathlib import Path
from channel_config import ROOT,FILE,validate,read
def main():
    old=read()
    if old:
        print('Existing channel settings retained:',old['handle'])
        return
    # Refuse to bind a new channel to existing private or production state.
    for name in ('private','autopilot-data','output','work'):
        p=ROOT/name
        if p.exists() and any(p.iterdir()):
            raise RuntimeError('Nonempty local state; use a new checkout, not an existing project.')
    print('Your Emotion Studio | First-time configuration')
    title=input('Exact YouTube channel title: ').strip()
    handle=input('YouTube @handle: ').strip()
    if not handle.startswith('@'):handle='@'+handle
    zone=input('IANA time zone [Asia/Dhaka]: ').strip() or 'Asia/Dhaka'
    for port in range(8765,8800):
        with socket.socket() as s:
            if s.connect_ex(('127.0.0.1',port))!=0:break
    else:raise RuntimeError('No local Studio port available.')
    profile=validate(dict(title=title,handle=handle,port=port,child=False,zone=zone))
    with FILE.open('x',encoding='utf8') as f:json.dump(profile,f,ensure_ascii=False,indent=2)
    print('Channel configured:',handle,'|',zone)
if __name__=='__main__':main()
