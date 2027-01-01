"""Read-only Codex writer for the Story Pair project. No fallback provider."""
import datetime as dt
import json, os, re, secrets, shutil, subprocess as sp, time
from pathlib import Path
import cast_engine as ce
import easy_english as easy
import explainers as ex
import series
import ye_fresh as fresh
import ye_dynamic as dyn
from storymaker import save, load, validate

class Limited(RuntimeError):
    def __init__(self, seconds):
        self.seconds = seconds
        super().__init__('Codex reported a usage limit')

def retry_after(text, now=None):
    now = time.time() if now is None else now
    text = text.lower().replace('’', "'")
    # Accept explicit machine-readable deadlines. Don't infer a timezone from a bare clock.
    deadlines = []
    for t in re.findall(r'''(?:resets?_?at|reset_timestamp|retry_at|resets? at|try again at)["' :]+(\d{10,13})\b''',text):
        stamp = int(t)
        if stamp >= 10**12: stamp /= 1000
        if stamp > now: deadlines.append(stamp - now)
    for t in re.findall(r'''(?:resets?_?at|retry_at|resets? at|try again at)["' :]+(\d{4}-\d\d-\d\d[t ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:z|[+-]\d\d:\d\d))''', text):
        try:
            stamp = dt.datetime.fromisoformat(t.upper().replace('Z','+00:00')).timestamp()
            if stamp > now: deadlines.append(stamp - now)
        except ValueError: pass
    for t in re.findall(r'''(?:retry[_-]after(?:_seconds)?|resets?_in_seconds)["' :=]+(\d+)\b''',text):
        deadlines.append(int(t))
    for phrase in re.findall(r'(?:try again in|resets? in|retry in|wait for)\s+([^\n.,;]{1,72})',text):
        units = {'s':1,'m':60,'h':3600,'d':86400}
        seconds = sum(int(n)*units[u] for n,u in re.findall(r'(\d+)\s*([smhd])(?:econds?|ecs?|inutes?|ins?|ours?|rs?|ays?)?\b',phrase))
        if seconds: deadlines.append(seconds)
    return max(60, int(max(deadlines))+10) if deadlines else None

def failure(result):
    messages = []
    for line in result.stdout.decode('utf-8','replace').splitlines():
        try:
            obj=json.loads(line)
        except ValueError:
            if line.lower().startswith(('error','codex error')):messages.append(line)
            continue
        if isinstance(obj,dict) and obj.get('type') in ('error','turn.failed','thread.failed'):
            messages.append(json.dumps(obj,ensure_ascii=False))
    messages.append(result.stderr.decode('utf-8','replace')[-6000:])
    text='\n'.join(messages)
    if re.search(r'not logged in|authentication failed|login required|unauthorized|insufficient_quota|payment required|invalid_api_key|workspace_disabled|approval request failed',text,re.I):
        raise RuntimeError('Codex login, workspace, billing or approval error. Check the CLI. No automatic retry.')
    if re.search(r'usage[_ -]?limit[_ -]?(?:exceeded|reached)|(?:weekly|daily|codex|usage) limit (?:will )?resets?\b|hit (?:your |the |a )?(?:codex )?(?:usage |rate )?limit|reached (?:your |the )?(?:codex )?(?:usage |rate )?limit|rate[_ -]?limit(?:ed|[_ -](?:exceeded|reached))|too many requests|\b(?:http(?: status)?|status)[: =]+429\b|out of (?:codex )?(?:usage|credits)|weekly limit reached',text,re.I):
        raise Limited(retry_after(text))
    if re.search(r'connection (?:refused|reset|timed out)|network error|failed to connect|dns error|temporarily unavailable|stream disconnected|transport error',text,re.I):
        raise dyn.Retry('Codex connection interrupted. Waiting before retry.',300)
    raise RuntimeError('Codex returned no usable story (exit '+str(result.returncode)+'). Check connectivity and login. No automatic retry.')

def dynamic_generate(folder,root,mode,history,*,retry_feedback=None,topic=None,style='fiction'):
    cli=Path(os.environ.get('APPDATA',''))/'npm'/'codex.cmd'
    codex=str(cli) if cli.is_file() else shutil.which('codex')
    if not codex:raise RuntimeError("Codex CLI not found.")
    env=os.environ.copy()
    for key in ['OPENAI_API_KEY','CODEX_API_KEY','OPENAI_BASE_URL','AZURE_OPENAI_API_KEY']:
        env.pop(key,None)
    status=sp.run([codex,'login','status'],capture_output=True,cwd=folder,env=env,timeout=25)
    if status.returncode or b'logged in using chatgpt' not in (status.stderr+status.stdout).lower():
        raise RuntimeError('ChatGPT login was not confirmed. No script request sent.')
    past=dyn.history(root,history,folder)
    prompt,country,docs=dyn.design_prompt(mode,past,root,topic=topic,style=style)
    from yeweb import intelligence as v2
    prompt+=v2.learning_prompt(mode)
    from yeweb import production
    prompt+=production.prompt(mode)
    from yeweb import adaptive
    prompt+=adaptive.prompt(mode)
    prompt+='\nDirector: vary character blocking and depth, create a clear first visual action, purposeful camera movement and a distinct closing image. Use original props, continuity of actor outfits, and active gestures tied to the story. Give the title a specific truthful hook, without clickbait.\n'
    prompt+=dyn.draft_constraints(retry_feedback)
    save(folder/'schema.json',dyn.obj_schema())
    # Keep the raw response separate: only the validated script is counted as accepted.
    print('DYNAMIC WRITER | Original story + custom 3D geometry + animation',flush=True)
    cmd=[codex,'exec','--json','--ephemeral','--sandbox','read-only','--skip-git-repo-check',
         '--output-schema','schema.json','-o','draft.json','-']
    try:
        from yeweb import live
        result=live.writer_run(cmd,cwd=folder,env=env,input=(prompt+easy.STYLE).encode('utf-8'),timeout=660)
    except sp.TimeoutExpired as exc:
        raise dyn.Retry('Story/scene generation timed out. Retrying automatically.',600) from exc
    if result.returncode or not (folder/'draft.json').is_file():failure(result)
    try:
        if (folder/'draft.json').stat().st_size>512*1024:raise ValueError('Story draft is too large.')
        raw,repaired=dyn.repair_draft(load(folder/'draft.json'))
        if repaired:
            print(f'DRAFT CORRECTED | Setting shortened from {repaired[0]} to {repaired[1]} characters (location metadata only)',flush=True)
        raw=production.direct(raw)
        script=dyn.accept(raw,folder,mode,country,docs,past,topic=topic,style=style)
        v2.write('production-last-director.json',{'title':script['title'],'shots':len(script['lines']),'roles':sorted({a['role'] for b in script['lines'] for a in b['scene']['actors']}),'at':time.time()})
        print('V3 DIRECTOR | New scene continuity and camera plan verified',flush=True)

    except (ValueError,KeyError,TypeError,OverflowError,RecursionError) as exc:
        raise fresh.Rejected(str(exc)) from exc
    print('DYNAMIC STORY READY |',script['title'],'|',script['subject'],flush=True)
    print('NEW 3D SCENES |',len(script['lines']),'custom layouts | no fixed episode library',flush=True)
    if script.get('source'):print('SOURCE:',script['source'],flush=True)
    return script

def generate(folder,root,actions,mode,history,*,retry_feedback=None,topic=None,style='fiction'):
    if mode in ('explainer','mother','custom'):
        return dynamic_generate(folder,root,mode,history,retry_feedback=retry_feedback,topic=topic,style=style)
    topic=None
    if mode in ('explainer','mother'):
        topic,spec,past=fresh.choose(root,mode,history,folder)
        actions=list(spec['shots'])
        if spec.get('source'): print('SOURCE:',spec['source'],flush=True)
    elif mode=='family':
        actions=[a for a in actions if a not in ex.SHOTS and a not in fresh.EMOTION_SHOTS]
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
    last=[(r.get('title',''),r.get('hook','')) for r in history[-12:] if isinstance(r,dict)]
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
    if topic:prompt=fresh.prompt(topic,spec,past)
    prompt+=easy.STYLE
    print('Writing one story with your existing Codex allowance...',flush=True)
    cmd=[codex,'exec','--json','--ephemeral','--sandbox','read-only','--skip-git-repo-check',
         '--output-schema','schema.json','-o','story.json','-']
    from yeweb import live
    result=live.writer_run(cmd,cwd=folder,env=env,input=prompt.encode('utf-8'),timeout=360)
    if result.returncode or not (folder/'story.json').is_file():
        failure(result)
    script=load(folder/'story.json')
    # Never accept model-supplied file references or instructions to run an action.
    if (not isinstance(script,dict) or set(script)!={'title','lines'} or not isinstance(script['lines'],list)
        or any(not isinstance(b,dict) or set(b)!={'speaker','action','text'} for b in script['lines'])):
        raise ValueError('Unexpected fields in the story. Check '+str(folder))
    try:
        validate(script,actions)
        if any('speaker' not in line for line in script['lines']):
            raise ValueError('Missing speaker in generated script.')
        if topic:
            script.update(series=spec['series'],edition=folder.name,topic=topic)
            if spec.get('source'):script['source']=spec['source']
        series.validate(script,mode,topic)
        if topic:fresh.validate_plan(script,topic,past)
    except ValueError as exc:
        raise fresh.Rejected(str(exc)) from exc
    flagged=easy.review(script['lines'])
    if topic:flagged=[n for n in flagged if n!=1]
    if flagged:
        print('English review | Check the wording on line(s)',', '.join(map(str,flagged)),flush=True)
    return script
