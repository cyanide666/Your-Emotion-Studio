"""Shared writing directions and speech timing for local English stories."""
import re

STYLE = """
Write for people who are learning English. Aim for A2 spoken English.
Use warm, natural adult speech. Imagine telling one friend who can hear you only once.
Keep the title simple. Open with a clear question or something the viewer can see.
Use one idea per line. Aim for 3 to 8 words per line. Allow up to 9 if needed.
Use complete, natural sentences. A short answer can stand alone. Finish each line with . ? or !
Keep the words you say and the words on screen identical.
Use words people hear every day. Prefer 'start' to 'trigger', 'help' to 'assist',
'workers' to 'personnel', 'at night' to 'overnight' and 'gets worse' to 'intensifies'.
Use a concrete example in place of jargon. Explain a necessary unfamiliar word right away.
Avoid slang, idioms, wordplay, filler, acronyms and long strings of place names.
Say who does what. Keep 'it', 'he', 'she' and 'they' clear. Use 'so' or 'because' to show why.
Use normal punctuation for breathing. Never add pause notes, tags or speaker names to text.
Keep each fact accurate. Never turn 'can' into 'will' or a possible benefit into a promise.
Before returning JSON, quietly read each line aloud to yourself and simplify anything
hard to follow on the first listen. Check word count, meaning and visual match.
"""

def review(lines):
    # A local advisory only. No automatic rewriting of supplied text or extra Codex call.
    flagged=[]
    long_words=re.compile(r'\b(?:commence|utilize|subsequently|precipitation|approximately|'
                          r'deliberately|proceed|initiate|facilitate|accumulate|personnel|'
                          r'mitigate|intensifies|consequently|infrastructure|simultaneously)\b',re.I)
    for i,beat in enumerate(lines,1):
        t=beat['text'].strip()
        if len(t.split())>9 or long_words.search(t) or t.endswith((',',':',';')):
            flagged.append(i)
    return flagged

def gap(lines,i,role):
    # Pad after synthesized audio. Actual time rounds up to a whole animation frame.
    line=lines[i]
    if 'wav' in line:return .17
    if i==len(lines)-1:return .35
    if line['text'].rstrip().endswith('?'):return .44
    if role(lines[i+1])!=role(line):return .34
    return .26
