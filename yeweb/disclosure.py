"""Shorts audio provenance and conservative altered-content disclosure."""
import re
import subprocess
import wave

VOICE_ORIGIN='local-kokoro-and-procedural-foley-v1'
def mix_shorts(project,folder,ff,*,ai_music,use_foley):
    # Lazy imports avoid a cycle through autopilot -> disclosure -> engine.
    import autopilot as ap
    import soundtrack
    obj=dict(project)
    if ai_music:
        obj=soundtrack.apply(obj,'auto',ff,ap.ROOT,folder)
        if use_foley:
            from . import foley
            obj=foley.apply(obj,folder)
        obj.update(ai_generated_music=True)
        obj.pop('audio_origin',None)
        return obj
    # Do not reuse any saved mixed soundtrack. This function is only called at
    # the existing dry-speech checkpoint, before a project is committed.
    audio=obj.get('audio')
    if not isinstance(audio,str) or not re.fullmatch(r'work/[a-zA-Z0-9_-]+/mix\.wav',audio):
        raise ValueError('Expected local dry Kokoro voice mix. Existing audio retained.')
    if obj.get('audio_dry') or obj.get('sound_version'):
        raise ValueError('Expected an unmixed speech checkpoint. Existing audio retained.')
    src=ap.film.project_path(audio)
    dest=folder/'voice-only.wav'
    ap.say('MIXING SOUND: local voice and procedural Foley (AI music off)')
    subprocess.run([ff,'-nostdin','-hide_banner','-loglevel','error','-n','-i',str(src),
                    '-vn','-c:a','pcm_s16le','-ar','48000','-ac','2',str(dest)],check=True,timeout=210)
    with wave.open(str(dest),'rb') as w:
        if (w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getnframes())!=(48000,2,2,sum(s['frames'] for s in obj['shots'])*2000):
            raise ValueError('Voice-only soundtrack timing differs from project.')
    obj.update(audio_dry=audio,audio=ap.relative(dest),sound='off',sound_version=soundtrack.VERSION)
    if use_foley:
        from . import foley
        obj=foley.apply(obj,folder)
    obj.update(audio_origin=VOICE_ORIGIN,ai_generated_music=False)
    # Existing rights register understands this recipe. All Foley is local
    # procedural non-musical synthesis and no score assets were loaded.
    ap.save(folder/'soundtrack.json',{'version':soundtrack.VERSION,'preset':'off',
            'sample_rate':48000,'seconds':sum(s['frames'] for s in obj['shots'])/24,
            'events':[],'origin':VOICE_ORIGIN})
    return obj

def eligible(project,actions):
    """Only classify known native cartoons with our own dry voice/Foley mix.
    This is provenance-based, not a universal media classifier."""
    p=project
    if not isinstance(p,dict) or p.get('series') not in ('mother','country'):return False
    if p.get('render_profile') not in (None,'smart-v4'):return False
    if any(p.get(k) is True for k in ('containsSyntheticMedia','realistic_ai','realistic_audio','ai_generated_music','requires_ai_disclosure')):return False
    if p.get('audio_origin')!=VOICE_ORIGIN or p.get('ai_generated_music') is not False or p.get('sound')!='off':return False
    shots=p.get('shots')
    if not isinstance(shots,list) or not shots:return False
    if not all(isinstance(s,dict) and isinstance(s.get('action'),str) and s['action'] in actions for s in shots):return False
    for key,pattern in (('audio',r'work/[a-zA-Z0-9_-]+/(?:voice-only|soundtrack-v3)\.wav'),
                        ('audio_dry',r'work/[a-zA-Z0-9_-]+/mix\.wav'),
                        ('captions',r'work/[a-zA-Z0-9_-]+/words\.ass')):
        if not isinstance(p.get(key),str) or not re.fullmatch(pattern,p[key]):return False
    return True
