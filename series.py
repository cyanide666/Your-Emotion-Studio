"""Choose the next Short from finished renders only. All paths are local."""
import json
import re

PAIR = ('stories/japan-turtles.json', 'stories/moms-coin.json')
COUNTRIES = {'turtles': 'Japan', 'avalanche': 'Canada', 'ghost-train': 'Britain'}
from ye_fresh import CATALOG, is_fresh, validate_plan
COUNTRIES.update({k:v["country"] for k,v in CATALOG.items() if v["series"]=="country"})
OPEN = re.compile(r"^Did you know (?:that )?there(?:['’]s| is) a country where .+\?$", re.I)
MOM = re.compile(r"\b(?:mom|mother|mum|mama|mommy|mummy)\b", re.I)


def completed(root):
    entries = []
    for p in (root / 'output').glob('*.json'):
        try:
            video = p.with_suffix('.mp4')
            if not video.is_file() or not video.stat().st_size:
                continue
            item = json.loads(p.read_text(encoding='utf-8-sig'))
            if not isinstance(item, dict) or item.get('remixed_from'):
                continue
            if item.get('frames', 0) <= 0 or not str(item.get('file', '')).endswith(video.name):
                continue
            entries.append((video.stat().st_mtime_ns, video, item))
        except (OSError, ValueError, TypeError):
            continue
    for _, video, item in sorted(entries):
        yield video, item


def next_mode(root):
    last = None
    seen = set()
    for _, item in completed(root):
        edition = item.get('edition')
        if not isinstance(edition, str) or not edition or edition in seen:
            continue
        if item.get('series') in ('country', 'mother'):
            seen.add(edition)
            last = item['series']
    return 'mother' if last == 'country' else 'explainer'


def previous(root, edition, width, sound):
    for path, item in completed(root):
        if (item.get('edition') == edition and item.get('width') == width
                and item.get('sound') == (sound or 'auto')):
            return path
    return None


def directions(mode, topic):
    if mode == 'explainer':
        return """
The first line is the only exception to the short word limit. Write one 10-15 word question.
Start this question with the exact words "Did you know there's a country where " and end it
with a surprising fact and a question mark. The narrator asks it. Keep the country a surprise.
Name COUNTRY in the second spoken line. Make the connection to the first image clear.
Write in the past tense for the turtle rescue. Do not suggest that the trains hit turtles.
Keep the opening fresh by changing the detail after 'where'. No opening titles or greetings.
""".replace('COUNTRY', COUNTRIES[topic])
    if mode == 'mother':
        return """
This episode is a fictional story about a mother and her grown child. Start with an unusual
thing Mom did, or an unexpected question to her. Say Mom or mother in the first two lines.
Give her a choice. Let us learn what that choice cost her through one ordinary object.
Pay off the same object with a specific action in the final two lines. Avoid a moral or slogan.
Choose a fresh incident. Avoid replaying earlier plots including buying time with a coin.
Use at least one shot of the mother. Choose only the voices the story needs.
Extra narrator visuals include child_note (a letter with a family drawing), kept_coin (a coin on a letter), hands_close (mom and her adult
son touching hands at a kitchen table), together (mom and her adult son look up at each other).
Adult daughters appear only in dialogue shots. Never show the son for the daughter's lines.
Use 7-12 lines. Spoken dialogue is from the current day. Keep memories in narration.
"""
    return ''


def validate(script, mode, topic=None):
    import ye_dynamic as dyn
    if dyn.is_dynamic(topic):
        return dyn.validate_saved(script)
    if is_fresh(topic):
        validate_plan(script,topic)
    lines = script['lines']
    words = [x['text'].strip() for x in lines]
    if mode == 'explainer':
        country = COUNTRIES[topic]
        if (lines[0]['speaker'] != 'narrator' or not OPEN.fullmatch(words[0])
                or country.lower() in words[0].lower() or
                not re.search(r'\b' + country + r'\b', words[1], re.I)):
            raise ValueError('Use a Did you know country question, then name ' + country + ' in line 2.')
    elif mode == 'mother':
        if not 7 <= len(lines) <= 12 or not MOM.search(' '.join(words[:2])):
            raise ValueError('A mother story needs 7-12 beats and a clear introduction to Mom.')
        if is_fresh(topic):
            return
        mom_actions = {'hide_coin','coin_detail','mother_worries','mother_smiles','gift_box',
                       'thank_you','save_coin','coin_falls','hands_close','together'}
        if not any(b.get('speaker') == 'elderly_woman' or
                   (b.get('speaker') == 'narrator' and b['action'] in mom_actions) for b in lines):
            raise ValueError('The mother story needs a shot of Mom.')
