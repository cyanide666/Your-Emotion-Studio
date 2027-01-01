"""Opt-in story writer, five local Kokoro voices and automatic timing."""
import os, re, shutil, json, wave, subprocess as sp, secrets, math
from pathlib import Path
import cast_engine as ce
import explainers as ex
import easy_english as easy
import series
import ye_fresh as fresh
import ye_dynamic as dyn

def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
def validate(obj,actions):
    if not isinstance(obj,dict) or not isinstance(obj.get('title'),str) or not 2<=len(obj['title'].strip())<=90:
        raise ValueError('Expected a short title.')
    if any(ord(c)<32 for c in obj['title']):raise ValueError('Expected a single-line title.')
    if not isinstance(obj.get('lines'),list) or not 3<=len(obj['lines'])<=20:raise ValueError('Expected 3 to 20 story beats.')
    for beat in obj['lines']:
        if not isinstance(beat,dict) or beat.get('action') not in actions:raise ValueError('Unknown action in story.')
        role=ce.speaker(beat)
        if role=='narrator' and beat['action'].startswith('say_'):
            raise ValueError('Narration needs a visual action.')
        t=beat.get('text')
        if not isinstance(t,str) or not 1<=len(t.split())<=16 or max(map(len,t.split()))>14 or any(c in t for c in '{}\\<>\r\n\x00'):
            raise ValueError('Each line needs 1 to 16 short, plain English words.')
    return obj
def generate(folder,root,ff,actions,mode='explainer'):
    if mode in ('explainer','mother'):
        # Route interactive / one-off stories through the same one-use planner.
        import ye_writer
        script=ye_writer.generate(folder,root,actions,mode,[])
        return narrate(script,folder,root,ff,actions)
    topic=None
    if mode=='explainer':
        topic,visuals,spec=ex.brief(root)
        actions=list(visuals)
        print('TOPIC:',topic,'| Source:',spec['source'],flush=True)
    elif mode in ('family','mother'):
        actions=[a for a in actions if a not in ex.SHOTS]
    else:raise ValueError('Unknown story mode.')

    cli=Path(os.environ.get('APPDATA',''))/'npm'/'codex.cmd'
    codex=str(cli) if cli.is_file() else shutil.which('codex')
    if not codex:raise RuntimeError("Codex CLI not found. The default sample still works.")
    env=os.environ.copy()
    for key in ['OPENAI_API_KEY','CODEX_API_KEY','OPENAI_BASE_URL','AZURE_OPENAI_API_KEY']:
        env.pop(key,None)
    status=sp.run([codex,'login','status'],capture_output=True,cwd=folder,env=env,timeout=25)
    if status.returncode or b'logged in using chatgpt' not in (status.stderr+status.stdout).lower():
        raise RuntimeError('ChatGPT login was not confirmed. No script request sent.')
    schema={'type':'object','properties':{'title':{'type':'string'},'lines':{'type':'array','items':{
        'type':'object','properties':{'speaker':{'type':'string','enum':list(ce.CAST)},'action':{'type':'string','enum':actions},'text':{'type':'string'}},
        'required':['speaker','action','text'],'additionalProperties':False}}},'required':['title','lines'],'additionalProperties':False}
    save(folder/'schema.json',schema)
    last=[]
    for p in sorted((root/'work').glob('*/story.json'),reverse=True)[:10]:
        try:
            old=load(p)
            if isinstance(old.get('title'),str):
                last.append((old['title'],old['lines'][0]['text']))
        except (ValueError,OSError,TypeError,KeyError,IndexError,AttributeError):pass
    themes=['a quiet sacrifice','a present with a secret','the first paycheck','a promise kept after years',
            'a long walk to school','the first safe walk home','a thank you that took years','a mother who always said she had enough']
    prompt="""Write one original emotional English Short for Your Emotion, for adults. Only return valid JSON.
Write 7 to 10 short beats, each 3 to 9 words. Return only a title and lines with speaker, action and text.
Choose only the voices this story actually needs. Narrator alone, one voice, or natural dialogue are all valid.
Never add a line to include a voice. There is no minimum number of characters.
Tell a small family story with a concrete first-line hook, a turn, and a personal final line.
Use these exact speaker roles. The narrator describes events in third person. The adult son is adult_man,
his adult sister is adult_woman, their elderly father is elderly_man, their silver-haired mother is elderly_woman.
A character speaks ONLY their direct first-person dialogue. No quote marks, labels, narrator tags or directions.
Names like Michael and Bella are voice names. Do not mention them. No real people or existing fictional characters.
For dialogue set action to say_adult_man, say_adult_woman, say_elderly_man or say_elderly_woman matching speaker.
For narrator lines choose only an action from this list. Never give narration a say_ action.
hide_coin, mother_worries, coin_detail: mother hides a coin, glances aside or holds one.
save_coin, coin_falls, mother_smiles: mother saves a coin in a tin or smiles.
rain_walk, limp_home, torn_boot: son walks in rain or we see his broken boot.
gift_box: mother offers a red present. new_boots: son walks in new boots.
thank_you: mother holds an envelope with a heart. hopeful_walk: son smiles as he walks.
Only the mother and son appear in those actions. All dialogue is spoken in a kitchen. No other cast or sets.
Match the visuals to the plot, avoid repeated angles. No tools, calls to action or music.
Make this about """+secrets.choice(themes)+". Avoid these previous titles "+json.dumps(last)
    if topic:prompt=ex.prompt(visuals,spec,last)
    elif mode=='mother':
        prompt=prompt.replace('Write 7 to 10 short beats','Write 7 to 12 short beats')
    prompt+=easy.STYLE + series.directions(mode,topic)
    print('Writing one story with your existing Codex allowance...',flush=True)
    cmd=[codex,'exec','--ephemeral','--sandbox','read-only','--skip-git-repo-check',
         '--output-schema','schema.json','-o','story.json','-']
    result=sp.run(cmd,cwd=folder,env=env,input=prompt.encode('utf-8'),timeout=360)
    if result.returncode or not (folder/'story.json').is_file():
        raise RuntimeError('Codex did not finish. No automatic paid fallback or retry.')
    script=validate(load(folder/'story.json'),actions)
    if any('speaker' not in line for line in script['lines']):
        raise ValueError('Missing speaker in generated script.')
    series.validate(script,mode,topic)
    if mode in ('explainer','mother'):
        script.update(series='country' if topic else 'mother',edition=folder.name)
    if topic:
        if not 7<=len(script['lines'])<=12 or len({x['action'] for x in script['lines']})<5:
            raise ValueError('The explainer needs 7-12 beats and at least 5 distinct camera shots. Check '+str(folder))
        script.update(topic=topic,source=spec['source'])
    if script['title'].strip().casefold() in [t.strip().casefold() for t,h in last]:
        raise ValueError('Title already used. Stopped before rendering.')
    if script['lines'][0]['text'].strip().casefold() in [h.strip().casefold() for t,h in last if isinstance(h,str)]:
        raise ValueError('Opening line already used. Stopped before rendering.')
    flagged=easy.review(script['lines'])
    if topic:flagged=[n for n in flagged if n!=1]
    if flagged:
        print('English review | Check the wording on line(s)',', '.join(map(str,flagged)),flush=True)
    return narrate(script,folder,root,ff,actions)

def voices(folder,script):
    ce.prepare(folder,script)

def clock(t):
    n=round(100*t)
    return f'{n//360000}:{(n//6000)%60:02d}:{n//100%60:02d}.{n%100:02d}'
def narrate(script,folder,root,ff,actions):
    validate(script,actions)
    dynamic=dyn.is_dynamic(script.get('topic'))
    if dynamic:dyn.validate_saved(script)
    print('TITLE:',script['title'],flush=True)
    roles=list(dict.fromkeys(ce.speaker(beat) for beat in script['lines']))
    print('CAST:',', '.join(role+' = '+ce.CAST[role][0] for role in roles) if not any('wav' in b for b in script['lines']) else 'project recordings',flush=True)
    from yeweb import live
    live.script_event(script)
    live.emit('VOICE','plan',len(script['lines']))
    print('Preparing English narration and shot timing...',flush=True)
    save(folder/'story.json',script)
    for i,beat in enumerate(script['lines']):
        if 'wav' in beat:
            p=(root/beat['wav']).resolve()
            if not (p.is_relative_to(root) and p.suffix.lower()=='.wav' and p.is_file()):
                raise ValueError('Narration must be a project WAV.')
            shutil.copyfile(p,folder/f'line-{i}.wav')
    if any('wav' in b for b in script['lines']) and not all('wav' in b for b in script['lines']):
        raise ValueError('Use a recorded WAV for every line or leave all WAV fields out.')
    if not all('wav' in b for b in script['lines']):
        voices(folder,script)
    live.emit('VOICE','ready',len(script['lines']))
    # The clean community download has no personal sample subtitle file.
    template=root/'assets'/'leo.ass'
    if template.is_file():
        subs=template.read_text(encoding='utf8-sig').split('Dialogue:')[0]
    else:
        subs="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Pop,Poppins,120,&H00FFFFFF,&H00FFFFFF,&H00201B20,&H80000000,-1,0,0,0,100,100,0,0,1,8,3,5,32,32,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    shots=[]
    start=0
    with wave.open(str(folder/'mix.wav'),'wb') as track:
        track.setparams((1,2,48000,0,'NONE','not compressed'))
        for i,beat in enumerate(script['lines']):
            pcm=sp.check_output([ff,'-v','error','-nostdin','-i',str(folder/f'line-{i}.wav'),
                                '-vn','-ar','48000','-ac','1','-f','s16le','pipe:1'])
            dur=len(pcm)/96000
            if not .1<dur<12:raise ValueError('Unexpected speech duration. Use shorter lines.')
            n=max(36,math.ceil((dur+easy.gap(script["lines"],i,ce.speaker))*24))
            role=ce.speaker(beat)
            action=beat['action'] if dynamic else (fresh.voice_action(beat,role) if fresh.is_fresh(script.get('topic')) else (beat['action'] if role=='narrator' or beat['action'] in ex.SHOTS else 'say_'+role))
            shot={'action':action,'speaker':role,'voice':ce.CAST[role][1] if 'wav' not in beat else 'recording','frames':n}
            if dynamic:shot['scene']=beat['scene']
            if action.startswith('say_'):shot['poses']=ce.movement(folder,i,beat,n,pcm)
            shots.append(shot)
            live.emit('VOICE','timed',i+1)
            track.writeframesraw(pcm+b'\x00'*(n*4000-len(pcm)))
            words=beat['text'].split()
            if action in ex.SHOTS or (dynamic and script['series']=='country'):
                # Fit whole phrases to the animated shot. Speaker stays off screen.
                # Let the question unfold in two readable phrases without splitting the voice.
                groups=[(words,start,start+n)]
                if i==0 and series.OPEN.fullmatch(beat['text'].strip()):
                    split=next(j for j,w in enumerate(words) if w.casefold()=='where')
                    mid=start+round(min(n*.65,dur*24*(split+.1)/len(words)))
                    groups=[(words[:split],start,mid),(words[split:],mid,start+n)]
                for group,first,last_frame in groups:
                    lines=[]
                    while group:
                        segment=group.pop(0)
                        while group and len(segment)+len(group[0])<20:segment+=' '+group.pop(0)
                        lines.append(segment)
                    if len(lines)>1 and len(lines[-1])<=8:
                        before=lines[-2].split()
                        if len(before)>1 and len(before[-1])+len(lines[-1])<=19:
                            lines[-1]=before.pop()+' '+lines[-1]
                            lines[-2]=' '.join(before)
                    size=min(94,round(1660/max(map(len,lines))))
                    lines[-1]=r'{\1c&H4BD9FF&}'+lines[-1]
                    phrase=r'\N'.join(lines)
                    y=451 if action=='track_switch' else 1400
                    style=r'{\an5\pos(540,%d)\fs%d\bord8\shad4\fad(55,45)}'%(y,size)
                    subs+=f'Dialogue: 0,{clock(first/24)},{clock(last_frame/24)},Pop,,0,0,0,,{style}{phrase}\n'
                start+=n
                continue
            chunks=[]
            while words:
                segment=words.pop(0)
                if words and len(segment)+len(words[0])<=10:segment+=' '+words.pop(0)
                chunks.append(segment)
            weights=[max(2,len(x.replace(' ','')))**.78 for x in chunks]
            pointer=0.
            for j,w in enumerate(chunks):
                a=start/24+dur*pointer/sum(weights)
                pointer+=weights[j]
                b=start/24+dur*pointer/sum(weights)
                y=815 if action=='torn_boot' else (1320 if role!='narrator' else 1380)
                if action in ('hands_close','kept_coin','child_note'):y=470
                if action=='together':y=1440
                size=min(141,round(1350/len(w)))
                style=r'{\an5\pos(540,%d)\fs%d\fscx91\fscy91\t(0,75,\fscx100\fscy100)'%(y,size)
                if j==len(chunks)-1:style+=r'\1c&H4BD9FF&'
                subs+=f'Dialogue: 0,{clock(a)},{clock(b)},Pop,,0,0,0,,{style}}}{w}\n'
            start+=n
    (folder/'words.ass').write_text(subs,encoding='utf8')
    return {'id':{'mother':'mother','country':'country'}.get(script.get('series'),'story'),'title':script['title'],'shots':shots,
        **{k:script[k] for k in ('topic','source','series','edition','country','source_id','subject','premise','setting','conflict','resolution','custom_topic','custom_style') if k in script},
        'audio':(folder/'mix.wav').relative_to(root).as_posix(),'captions':(folder/'words.ass').relative_to(root).as_posix()}
