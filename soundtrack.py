"""Stereo music and camera-linked effects for Your Emotion 3D. Standard Python and FFmpeg."""
from pathlib import Path
import json
import math
import re
import subprocess as sp
import wave

VERSION=1
RATE=48000
PRESETS=('auto','soft','effects','music','off')
RAIL={'night_train','empty_seats','train_windows','station_pass','train_wheels','night_aerial','morning_train','rail_snow'}
PASS={'slide_wide','slide_start','slide_follow','gate_down','gate_up','red_car','pass_aerial','road_buried','plow','look_up','snow_check','red_light'}
RAIN={'torn_boot','rain_walk','limp_home'}
# Number of samples in each prepared, loopable FLAC.
LOOPS={'home':1336800,'journey':1920000,'wind':446400,'train':540960,'rain':413760}
TRAIN_LEVEL={'night_train':0,'empty_seats':-6,'train_windows':-4,'station_pass':-1,'rail_snow':-16,
             'train_wheels':1,'night_aerial':-5,'morning_train':-1}

RAIL.update(['turtle_close', 'train_stop', 'turtle_walk', 'track_switch', 'signal_red', 'rescue_ditch', 'turtle_drop', 'lift_turtle', 'train_go', 'turtle_safe'])
TRAIN_LEVEL.update({'train_stop':-3,'train_go':0})

def project_file(root,relative):
    p=(root/relative).resolve()
    if not p.is_relative_to(root) or not p.is_file():
        raise ValueError('Missing project file: '+str(relative))
    return p

def plan(story,preset):
    shots=story['shots']
    actions=[s['action'] for s in shots]
    fps=24
    total=sum(s['frames'] for s in shots)/fps
    if total<=0 or total>300:raise ValueError('Unexpected duration for sound mix.')
    train=bool(set(actions)&RAIL)
    mountain=bool(set(actions)&PASS)
    track='journey' if train or mountain else 'home'
    cues=[]
    def put(name,t,length,gain=0,offset=0,fade=.15,tail=.25):
        start=max(0,t)
        length=min(t+length,total)-start
        if length<.02:return
        cues.append(dict(name=name,start=round(start*RATE),length=round(length*RATE),
            gain=gain,offset=round((offset+start-t)*RATE),fade=round(min(fade,length*.4)*RATE),
            tail=round(min(tail,length*.45)*RATE)))
    if preset in ('music','auto','soft'):
        # The two halves of the score have different instrumentation.
        put(track,0,total,0,20 if train and not mountain else 0,.28,1.15)
    if preset in ('effects','auto','soft'):
        if mountain or train:put('wind',0,total,-6 if train else 0,0,.18,.62)
        frame=0
        for index,shot in enumerate(shots):
            a=shot['action']
            d=shot['frames']/fps
            t=frame/fps
            frame+=shot['frames']
            if a in TRAIN_LEVEL:
                # Use a continuous source time even when the camera changes.
                put('train',t-.095,d+.19,TRAIN_LEVEL[a],(t+2.35)%11.27,.20,.20)
            if a in RAIN:put('rain',t-.1,d+.22,-1,t%8.62,.24,.32)
            if a in ('red_car','pass_aerial','plow','gate_up','gate_down'):
                left=.29 if a=='gate_up' else 0
                right=.68 if a=='gate_down' else 1
                put('car',t+d*left,min(5.7,d*(right-left)+.08),-4 if a=='pass_aerial' else 0,.02,.25,.34)
            if a in ('gate_down','gate_up'):
                impact=t+d*(.706 if a=='gate_down' else .473)
                put('gate',impact-.423,1.25,-4,0,.03,.19)
            if a in ('slide_start','slide_follow','slide_wide','plow'):
                if a=='slide_start' and index+1<len(actions) and actions[index+1]=='slide_follow':
                    put('snow',t,min(5.12,d+.48),-4,.06,.15,.62)
                elif a=='plow':
                    put('snow',t,min(3,d),-9,1.61,.16,.35)
                else:
                    # Put the low impact near the front edge reaching the road.
                    impact=t+min(2.75,.66*d)
                    put('snow',impact-1.14,min(5.1,t+d+.62-impact+1.14),0,0,.16,.52)
            if a=='kept_coin' and index==0:put('coin',t+.045,1.3,-10,0,.025,.2)
            if a in ('save_coin','coin_falls'):
                when=.68 if a=='save_coin' else .55
                put('coin',t+d*when-.217,1.31,-6,0,.025,.2)
    return total,cues

def measure(ff,dry):
    r=sp.run([ff,'-nostdin','-nostats','-hide_banner','-i',str(dry),'-vn','-af',
        'aformat=channel_layouts=stereo,ebur128=framelog=verbose','-f','null','-'],
        capture_output=True,encoding='utf8',errors='replace',check=True)
    levels=re.findall(r'\bI:\s+(-?\d+(?:\.\d+)?)\s+LUFS',r.stderr)
    if not levels:return 0.
    loud=float(levels[-1])
    if loud<-55:return 0.
    return round(max(-9.,min(9.,-16.5-loud)),3)

def mix(ff,root,work,story,preset,*,demo=False):
    """Render the bed against the original dry audio. Do not stack prior mixes."""
    if preset not in PRESETS:raise ValueError('Unknown sound option.')
    total,events=plan(story,preset)
    samples=round(total*RATE)
    dry=None if demo else project_file(root,story.get('audio_dry') or story['audio'])
    if preset=='off' or not events:
        return dry
    if dry and dry.suffix.lower() not in ('.wav','.m4a','.aac','.mp3','.ogg','.flac'):
        raise ValueError('Expected a local voice recording.')
    gain=measure(ff,dry) if dry else 0.
    args=[ff,'-nostdin','-hide_banner','-loglevel','error','-n','-filter_complex_threads','2']
    graph=[]
    if dry:
        args+=['-i',str(dry)]
        graph.append('[0:a:0]aresample=48000,aformat=channel_layouts=stereo:sample_fmts=fltp,'
                     f'apad=whole_len={samples},atrim=end_sample={samples},asetpts=N/SR/TB,volume={gain}dB,asplit=2[voice][sc]')
    # Reusing a single decoded FLAC per source keeps long projects within Windows command limits.
    paths=sorted({e['name'] for e in events})
    for ix,key in enumerate(paths,start=int(dry is not None)):
        args+=['-i',str(project_file(root,'assets/soundtrack/'+key+'.flac'))]
        uses=[i for i,e in enumerate(events) if e['name']==key]
        labels=''.join('[in%d]'%i for i in uses)
        graph.append(f'[{ix}:a:0]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,asplit={len(uses)}'+labels)
    for i,e in enumerate(events):
        key=e['name']
        length=e['length']
        offset=e['offset']
        loop=f"aloop=loop=-1:size={LOOPS[key]}," if key in LOOPS else ""
        graph.append(f"[in{i}]"+loop+f"atrim=start_sample={offset}:end_sample={offset+length},"
                     f"asetpts=N/SR/TB,volume={e['gain']}dB,afade=t=in:ss=0:ns={e['fade']},"
                     f"afade=t=out:ss={length-e['tail']}:ns={e['tail']},adelay={e['start']}S:all=1[c{i}]")
    labels=''.join(f'[c{i}]' for i in range(len(events)))
    bed_db=-5 if preset=='soft' else 0
    if demo:bed_db+=5
    graph.append(labels+f'amix=inputs={len(events)}:normalize=0:duration=longest,'
                 f'apad=whole_len={samples},atrim=end_sample={samples},asetpts=N/SR/TB,'
                 f'volume={bed_db}dB,afade=t=out:ss={max(0,samples-11040)}:ns={min(samples,11040)}[bed]')
    if dry:
        # Match block sizes on both inputs so the detector always sees the full release.
        graph.append('[sc]apad=pad_len=4800,asetnsamples=n=480:p=1[key]')
        graph.append('[bed]apad=pad_len=4800,asetnsamples=n=480:p=1[padbed]')
        graph.append('[padbed][key]sidechaincompress=threshold=0.036:ratio=2.4:attack=10:release=440:knee=3:mix=0.93[under]')
        graph.append('[voice][under]amix=inputs=2:normalize=0:duration=first[all]')
    graph.append(('[all]' if dry else '[bed]')+
        f'alimiter=limit=0.84:attack=5:release=85:level=0:latency=1,apad=whole_len={samples},atrim=end_sample={samples}[main]')
    recipe=work/'mix-filter.txt'
    recipe.write_text(';\n'.join(graph),encoding='ascii')
    dest=work/'soundtrack.wav'
    graph_text=recipe.read_text(encoding='ascii')
    if len(graph_text)>24000:raise ValueError('Sound filter too long; shorten the story.')
    args+=['-filter_complex',graph_text,'-map','[main]','-c:a','pcm_s16le','-ar','48000','-ac','2',str(dest)]
    sp.run(args,check=True,timeout=210)
    with wave.open(str(dest),'rb') as w:
        if (w.getframerate(),w.getnchannels(),w.getnframes())!=(RATE,2,samples):
            raise ValueError('Unexpected soundtrack duration or channel count.')
    (work/'soundtrack.json').write_text(json.dumps({'version':VERSION,'preset':preset,'voice_gain_db':gain,
        'sample_rate':RATE,'seconds':total,'events':events},indent=2),encoding='utf8')
    return dest

def apply(story,preset,ff,root,work):
    story=story.copy()
    if story['audio']=='assets/leo.m4a':
        print('Leo already has music and effects. Keeping its original audio.')
        return story
    active=preset or story.get('sound','off')
    if preset is None and story.get('sound_version')==VERSION and (root/story['audio']).is_file():
        print('AUDIO: reusing the saved mix',flush=True)
        return story
    if active not in PRESETS:raise ValueError('Unknown mix setting.')
    story['audio_dry']=story.get('audio_dry') or story['audio']
    if active=='off':
        story['audio']=story['audio_dry']
    else:
        print('MIXING SOUND:',active,flush=True)
        dest=mix(ff,root,work,story,active)
        story['audio']=dest.relative_to(root).as_posix()
    story.update(sound=active,sound_version=VERSION)
    return story
