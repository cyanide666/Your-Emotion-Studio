"""Offline tests for the community edition. All state lives in a temporary copy."""
import json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

class PublicRelease(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.repo=Path(cls.tmp.name)/'release'
        shutil.copytree(ROOT, cls.repo, ignore=shutil.ignore_patterns(
            '.git','.venv','__pycache__','private','work','output','tools','autopilot-data',
            'backups','channel-profile.json','voices','soundtrack','tests'))
        (cls.repo/'autopilot-data').mkdir()
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def run_code(self,code):
        p=subprocess.run([sys.executable,'-B','-c',code],cwd=self.repo,capture_output=True,text=True,timeout=180)
        self.assertEqual(p.returncode,0,p.stdout+'\n'+p.stderr)
        return p.stdout
    def test_01_fresh_profile(self):
        self.run_code("""
from channel_config import read,validate,FILE
import json
assert read() is None
import ye_youtube as yt
assert yt.HANDLE == ''
profile={'title':'Demo & <Studio>','handle':'@demo_channel','port':8765,'child':False,'zone':'UTC'}
assert validate(profile)==profile
for handle in ['https://example.org','@x','@how<script>']:
    try:validate(dict(profile,handle=handle))
    except ValueError:pass
    else:raise AssertionError('Invalid handle accepted.')
FILE.write_text(json.dumps(profile),encoding='utf8')
""")
    def test_02_channel_binding(self):
        self.run_code("""
from unittest.mock import patch
import ye_youtube as yt
from yeweb import accounts
assert yt.TARGET=='Demo & <Studio>' and yt.HANDLE=='@demo_channel'
assert yt.ZONE_NAME=='UTC'
cid='UC'+'x'*22
record={'id':cid,'snippet':{'title':yt.TARGET,'customUrl':yt.HANDLE},'contentDetails':{'relatedPlaylists':{'uploads':'UU'+'x'*22}}}
with patch.object(yt,'request',return_value={'items':[record]}):
    assert yt.account('fake',cid)=='UU'+'x'*22
    try:yt.account('fake','UC'+'z'*22)
    except yt.Problem:pass
    else:raise AssertionError('Wrong channel ID accepted.')
    record['snippet']['customUrl']='@different'
    try:yt.account('fake',cid)
    except yt.Problem:pass
    else:raise AssertionError('Wrong channel handle accepted.')
try:accounts.authorize()
except yt.Problem:pass
else:raise AssertionError('Missing credentials accepted.')
""")
    def test_03_defaults_and_schedule(self):
        self.run_code("""
from yeweb import intelligence as v2,calendar,production
from datetime import datetime,timezone
assert v2.settings()['manual_review'] and v2.settings()['max_days']==7
assert not production.settings()['ai_music']
active={'phase':'ready','sha256':'fake','job':{'digest':'fake'}}
try:v2.before_upload(active)
except v2.Hold as e:assert 'approval' in e.reason
else:raise AssertionError('Approval was not required.')
assert calendar.times()==['06:00']
now=datetime(2027,1,1,5,0,tzinfo=timezone.utc)
slots=calendar.upcoming(set(),['06:00','18:30'],now,3)
assert [s.isoformat() for s in slots]==['2027-01-01T06:00:00+00:00','2027-01-01T18:30:00+00:00','2027-01-02T06:00:00+00:00']
assert calendar.upcoming({slots[0]},['06:00','18:30'],now,1)[0]==slots[1]
""")
    def test_04_dashboard(self):
        self.run_code("""
import json,threading,urllib.request,urllib.error
import ye_studio
server=ye_studio.Host(port=0)
thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
try:
    base='http://'+server.authority
    html=urllib.request.urlopen(base+'/').read().decode()
    assert '@demo_channel' in html and '__CHANNEL_HANDLE__' not in html
    assert ' · UTC' in html and 'Asia/Dhaka' not in html
    assert urllib.request.urlopen(base+'/assets/mark.svg').status==200
    headers={'Origin':base,'X-Studio':ye_studio.KEY,'Content-Type':'application/json'}
    def post(headers):
        return urllib.request.urlopen(urllib.request.Request(base+'/api/status',data=b'{}',headers=headers),timeout=12)
    try:post(dict(headers,Origin='https://example.org'))
    except urllib.error.HTTPError as err:assert err.code==403
    else:raise AssertionError('Unexpected Origin accepted.')
    result=json.load(post(headers));assert result['times']==['06:00'],result
finally:server.shutdown();server.server_close()
""")
    @unittest.skipUnless(shutil.which('node') and shutil.which('ffmpeg'),'Node and FFmpeg required for render smoke test')
    def test_05_render(self):
        self.run_code("""
import wave,render
node,ff=render.setup()
folder=render.TEMP/'smoke-test';folder.mkdir()
audio=folder/'silence.wav'
with wave.open(str(audio),'wb') as w:
    w.setparams((1,2,48000,0,'NONE','not compressed'))
    w.writeframes(b'\\x00\\x00'*24000)
story={'id':'public-smoke','title':'Technical smoke test','audio':'work/smoke-test/silence.wav','captions':'assets/test.ass','shots':[{'action':'hide_coin','frames':12}]}
result=render.render(story,node,ff,270,1,folder)
assert result.is_file() and result.stat().st_size>1000
render.verify(ff,result,12)
""")

if __name__=='__main__':unittest.main()
