"""Offline tests: no model API, channel, OAuth or upload requests."""
import copy, json, os, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class CustomTopic(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.repo=Path(cls.tmp.name)/'release'
        shutil.copytree(ROOT,cls.repo,ignore=shutil.ignore_patterns('.git','.venv','__pycache__','private','work','output','tools','autopilot-data','backups','channel-profile.json','voices','soundtrack','tests'))
        (cls.repo/'autopilot-data').mkdir()
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def run_code(self,code):
        r=subprocess.run([sys.executable,'-B','-c',FIXTURE+code],cwd=self.repo,text=True,capture_output=True,timeout=160)
        self.assertEqual(r.returncode,0,r.stdout+'\n'+r.stderr)
    def test_settings(self):
        self.run_code("""
old={k:v for k,v in v2.DEFAULT.items() if k not in ('custom_topic','custom_style')}
old.update(mode='mother',max_days=0,manual_review=False,ai_review=False)
v2.write('intelligent-settings.json',old)
assert all(v2.settings()[k]==v for k,v in old.items())
cfg=dict(v2.settings(),mode='custom',custom_topic='Space adventure',custom_style='fiction')
v2.set_settings(cfg)
job=v2.new_writing_job(v2.selected_kind('mother'))
assert job['series']=='custom' and job['custom_topic']=='Space adventure'
v2.set_settings(dict(cfg,custom_topic='Friendship and trust'))
assert job['custom_topic']=='Space adventure'
assert v2.new_writing_job('custom')['custom_topic']=='Friendship and trust'
job.update(until=123456,tries=2,wait_reason='Codex limit',fresh_retries=9)
assert v2.refresh_custom_writing(job) and job['custom_topic']=='Friendship and trust'
assert job['until']==123456 and job['tries']==2 and job['wait_reason']=='Codex limit'
job['stage']='script'
v2.set_settings(cfg)
assert not v2.refresh_custom_writing(job) and job['custom_topic']=='Friendship and trust'
v2.set_settings(dict(cfg,custom_topic='Friendship and trust'))
for invalid in ('','x','a'*161,'<b>bad</b>','space\\nnew'):
    try:v2.set_settings(dict(cfg,custom_topic=invalid))
    except yt.Problem:pass
    else:raise AssertionError('invalid topic accepted')
assert v2.settings()['custom_topic']=='Friendship and trust'
assert v2.validated(dict(cfg,custom_topic='মহাকাশের গল্প'))['custom_topic']=='মহাকাশের গল্প'
""")
    def test_story_and_evidence(self):
        self.run_code("""
from unittest.mock import patch
from yeweb import quality,adaptive
import ye_publish as pub
from tempfile import TemporaryDirectory
p,_,docs=dyn.design_prompt('custom',[],ap.ROOT,topic='A garden friendship',style='fiction')
assert 'A garden friendship' in p and not docs and 'Fictional emotional mother story.' not in p
assert 'fictional mother story' not in adaptive.prompt('custom')
folder=ap.ROOT/'episode-a'
obj=dyn.accept(raw(),folder,'custom',None,[],[],topic='Garden friendship',style='fiction')
assert obj['series']=='custom' and dyn.is_dynamic(obj['topic'])
assert ap.identity(obj)['custom_topic']=='Garden friendship'
assert 'fictional animated story' in pub.description(obj)
assert quality.source(obj) is None
assert engine.output(dict(ap.identity(obj),digest='a'*64)).name.startswith('custom-1080')
try:dyn.accept(raw(),ap.ROOT/'episode-b','custom',None,[],[obj],topic='Garden friendship',style='fiction')
except fresh.Rejected:pass
else:raise AssertionError('duplicate accepted')
bad=raw();bad['source_id']=321
try:dyn.accept(bad,folder,'custom',None,[],[],topic='Garden friendship',style='fiction')
except fresh.Rejected:pass
else:raise AssertionError('fiction invented a factual source')
doc={'id':321,'title':'Garden plants','extract':'Garden plants can grow in many outdoor spaces. Garden plants include flowering plants, trees, shrubs, and other green plants.'}
with patch.object(dyn,'search_articles',return_value=[doc]) as search:
    prompt,country,docs=dyn.design_prompt('custom',[],ap.ROOT,topic='Garden plants',style='facts')
    assert docs==[doc] and 'Garden plants' in prompt and country is None
    assert search.call_args.kwargs['query']=='Garden plants'
fact=raw();fact['source_id']=321
saved=dyn.accept(fact,folder,'custom',None,[doc],[],topic='Garden plants',style='facts')
assert saved['source']=='https://en.wikipedia.org/?curid=321'
assert quality.source(saved)['extract']==doc['extract']
assert 'Source: https://en.wikipedia.org/' in pub.description(saved)
with patch.object(quality,'ai_review',return_value={'pass':True,'reason':'test fixture','issues':[]}) as review:
    v2.set_settings(dict(v2.settings(),ai_review=False))
    assert quality.script_check(saved,ap.ROOT/'audit')['status']=='passed'
    assert 'custom_topic' in review.call_args.args[1]
""")
    @unittest.skipUnless(shutil.which('node') and shutil.which('ffmpeg'),'Node and FFmpeg required')
    def test_narration_mix_and_render(self):
        self.run_code("""
from unittest.mock import patch
import wave, struct, math, render, storymaker
from yeweb import disclosure,quality
node,ff=render.setup()
draft=ap.folder()
story=dyn.accept(raw(),draft,'custom',None,[],[],topic='Garden friendship',style='fiction')
def test_voice(folder,script):
    # Synthetic speech-shaped test signal only; no production voice or music.
    for i in range(len(script['lines'])):
        with wave.open(str(folder/f'line-{i}.wav'),'wb') as w:
            w.setparams((1,2,48000,0,'NONE','not compressed'))
            w.writeframes(struct.pack('<24000h',*[int(1500*math.sin(t*.02)) for t in range(24000)]))
with patch.object(storymaker,'voices',side_effect=test_voice):
    dry=storymaker.narrate(story,draft,ap.ROOT,ff,list(render.ACTIONS))
assert dry['custom_topic']=='Garden friendship'
assert (draft/'words.ass').is_file() and 'Style: Pop,' in (draft/'words.ass').read_text()
mix=ap.folder()
obj=disclosure.mix_shorts(dry,mix,ff,ai_music=False,use_foley=False)
render.write(mix/'project.json',obj)
obj,item=ap.inspect_project(mix/'project.json')
assert item['custom_style']=='fiction'
assert item['custom_topic']=='Garden friendship'
assert engine.validate(item)['series']=='custom'
# Check actual dynamic WASM and captions with a tiny render; full video not sent.
short=dict(obj,shots=[dict(obj['shots'][0],frames=12)])
assert render.render(short,node,ff,270,1,mix).is_file()
""")
FIXTURE="""
import autopilot as ap
import ye_dynamic as dyn
import ye_fresh as fresh
import ye_youtube as yt
from yeweb import intelligence as v2, engine
def raw():
    lines=[]
    for i in range(7):
        objects=[dict(kind=k,x=float(j+i*.2),y=0,z=0,sx=.7,sy=.7,sz=.7,yaw=0,pitch=0,color='#ABCDEF',motion='still',amount=0) for j,k in enumerate(('flower','tree','bench'))]
        scene=dict(world='outdoor',ground='#77AA77',sky='#AACCEE',accent='#FFAA55',objects=objects,actors=[],
                   camera=dict(x=0,y=1,z=0,angle=i*10,height=1+i*.3,distance=6,width=3+i*.5,move='static'))
        lines.append(dict(speaker='narrator',text=['Two friends met near a garden.','They saw a plant.','The soil was dry.','One brought a cup.','Together they watered it.','A flower opened.','They smiled at the garden.'][i],scene=scene))
    return dict(title='A Garden Promise',premise='Two friends work together to care for a garden plant.',subject='Garden plants and friendship',setting='A public garden',conflict='A dry patch of soil',resolution='Friends work together to help',source_id=0,lines=lines)
"""
if __name__=='__main__':unittest.main()
