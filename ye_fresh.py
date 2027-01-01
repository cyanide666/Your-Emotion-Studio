"""One-use story premises with original 3D sets, durable history and local validation."""
from pathlib import Path
import json
import re
from difflib import SequenceMatcher

# Each fact is bounded by a checked primary or responsible public source.
# Order matches the independently versioned 3D renderer (6 shots per set).
FACTS = [
 ("dutch-mills", "Netherlands", "Windmills that moved water", "https://whc.unesco.org/en/list/818",
  "At Kinderdijk in the Netherlands, historic windmills were part of a system for draining land and managing floods. Canals, banks and mills moved water. Do not suggest all Dutch windmills pump water or claim they are the only modern protection.",
  ["wide view of mills and canals","low fields and water","turning windmill sails","water moved to a higher channel (illustration)","dry green land behind banks","wide view of the mills and water"]),
 ("peru-reeds", "Peru", "Islands made of reeds", "https://www.peru.travel/attractions/uros-islands",
  "Uro-Aymara families built the floating Uros islands on Lake Titicaca from totora reeds. Local boats are made with the same plants and used for fishing. Speak about these communities respectfully, not about all Peru. Do not invent dimensions or numbers.",
  ["island floating on a lake","reeds growing in water","close view of woven reed base","reed boat floating beside island","reed homes on island","whole island and lake"]),
 ("mexico-monarchs", "Mexico", "Trees that turn orange with butterflies", "https://whc.unesco.org/en/list/1290",
  "Monarch butterflies travel from parts of North America to mountain forests in central Mexico for winter. Many gather together on trees, making branches look orange. In spring they begin migration north. No exact counts or claim that individual butterflies make the whole round journey.",
  ["orange clusters on a forest tree","mountain fir forest","monarchs wings moving close up","many butterflies resting on branches","butterflies flying away in spring","wide forest with butterflies"]),
 ("singapore-roofs", "Singapore", "Gardens high above the street", "https://skyrisegreenery.nparks.gov.sg/skyrise-greenery/whatis/",
  "Singapore uses plants on roofs, balconies and building walls to add green space in its city. Rooftop greenery can help cool built spaces. Illustrative city, not a named actual building. Do not claim every roof has a garden.",
  ["garden above city skyline","city buildings below","rooftop leaves and planters","building with plants on roof and walls","shaded rooftop path","wide view above urban buildings"]),
 ("iceland-heat", "Iceland", "Homes warmed by water from underground", "https://www.veitur.is/en/dreifikerfi-heitt-vatn",
  "In Iceland's capital region, district heating uses hot water from geothermal wells and power plants. Pumps and pipes carry it to homes and other buildings, where it is used for heating. The house and pipe diagram is illustrative. Do not say all houses use it or hot lava flows into pipes.",
  ["snowy houses and heating pipes","geothermal well in a simplified surface diagram","pipe supplying a house (illustration)","moving water in above-ground schematic","warm radiator inside house","houses in snow"]),
 ("norway-seeds", "Norway", "A mountain that stores seeds", "https://www.seedvault.no/about/",
  "Norway's Svalbard Global Seed Vault safely stores backup seeds from gene banks. Storage rooms are inside a mountain. Seed duplicates help protect the world's crop diversity for the future. Do not imply there are every kind of seed or say this is a secret military site. Illustrative interiors.",
  ["mountain with vault entrance","concrete entrance to mountain","seed packet and seeds","illustrative shelves of seed boxes","many stored packages","mountain entrance in snowy landscape"]),
 ("spain-greenhouses", "Spain", "A sea that is not made of water", "https://science.nasa.gov/earth/earth-observatory/almerias-sea-of-greenhouses-150070/",
  "Around El Ejido in southern Spain many plastic-covered greenhouses cover the land. With sunlight and water, farms there produce vegetables including tomatoes. NASA satellites have photographed the large area of greenhouses. Do not claim visible from the Moon or the only farms in Spain.",
  ["aerial sea of greenhouse roofs","dry hills around covered farms","plastic greenhouse roofs","tomato plants inside a greenhouse","ripe vegetables in rows","wide aerial roofs"]),
 ("new-zealand-glow", "New Zealand", "Stars beneath the ground", "https://www.newzealand.com/us/glow-worms/",
  "In places such as the Waitomo caves of New Zealand, glowworm larvae create blue-green light. They make hanging sticky threads for small insects drawn to their light. In dark caves their tiny lights can look like stars. Do not call them actual stars or describe contact with wildlife.",
  ["dark cave with bright dots above","underground cave pool","tiny glowing larva and hanging threads","cluster of lights and threads","boat below luminous roof","star-like ceiling and cave pool"]),
 ("canada-maple", "Canada", "Sweet syrup from tree sap", "https://agriculture.canada.ca/sites/default/files/documents/2021-08/MapleReport_2020_ENg.pdf#page=5",
  "During spring thaw in Canada, maple sap flows. Producers collect sap from trees using tubes and boil it down to make maple syrup. Do not add exact ratios, health claims or imply all tree sap is safe to drink.",
  ["maple forest and sap collection","maple trunks and sap tubes","sap running through tube","evaporator with steam","finished amber syrup in jar","forest and syrup"]),
 ("turkey-rock", "Turkey", "Homes hidden inside rocks", "https://whc.unesco.org/en/list/357",
  "In Cappadocia in Turkey, the landscape is shaped by erosion. People carved dwellings and underground towns into the rock. Some historic sites remain today. Do not claim every modern resident lives underground, make up wars or say all rooms have a specific purpose.",
  ["rock towers with carved openings","eroded rock landscape","door carved into rock","rock-cut passage and rooms (illustration)","rock dwelling windows","wide valley of carved rock"]),
]

# No shared hidden-coin/sacrifice template. Different conflict, resolution, role and set.
# Each plan is one-use; child role is the person shown on camera, not a voice quota.
MOTHERS = [
 ("garden", "adult_woman", "A garden after an argument", "Mom and her adult daughter have not spoken after a disagreement. The daughter returns to the garden, apologizes sincerely, and waters a dry plant with Mom. Their relationship starts to heal; no secret sacrifice or gift.", "garden with a wilted potted plant", "watering can", "plant|garden|water"),
 ("hospital", "adult_man", "A night at the hospital", "Mom is recovering in a basic hospital room. Her grown son arrives worried. He moves the chair closer and holds her hand; she reassures him. End with presence, not a miraculous recovery.", "hospital bed and visitor chair", "chair next to hospital bed", "hospital|bed|chair|hand"),
 ("kitchen", "adult_woman", "The recipe they laughed about", "Mom and her daughter try to cook together. Daughter expects perfection but their first batch turns out uneven. They laugh and make another batch together. A memory of joy, not unpaid sacrifice.", "warm kitchen with baking table", "bowl and dough", "dough|bake|baking|recipe|bread|cook"),
 ("workshop", "adult_man", "Fixing the broken clock", "The adult son finds Mom trying to fix a broken clock. They solve it together, and he learns to slow down and make time for her. Do not claim anything about money.", "wooden repair workshop", "broken clock", "clock|time|tick"),
 ("rain", "adult_woman", "Room under an umbrella", "A grown daughter leaves after a tense talk and sees Mom waiting under an umbrella. She chooses to turn around and share shelter instead of walking away. They reconcile without a gift or injury.", "rainy street with shelter", "umbrella", "rain|umbrella|shelter"),
 ("music", "adult_man", "The piano lesson", "The son hears Mom trying to play a piano again. He stands beside her and encourages her through a mistake; they finish with a smile. No song names or existing songs.", "music room with piano bench", "piano and keys", "piano|keys|play|note"),
 ("graduation", "adult_woman", "A seat at graduation", "The grown daughter in an empty hall fears Mom missed her graduation. Mom arrives, stands near her, and they celebrate the diploma together. No staged audience, invented admission hardship or secret payment.", "graduation hall with podium and chairs", "rolled diploma", "diploma|graduation|graduate"),
 ("art", "adult_man", "The painting that was never finished", "Mom has left an unfinished painting on an easel. Her son asks to help; she decides to finish it with him, using different colors. End with the joy of doing something new together.", "bright painting studio", "canvas and brush", "paint|canvas|brush|color|colour"),
 ("beach", "adult_woman", "One afternoon by the sea", "Mom and daughter reach a quiet beach. Mom is nervous about moving away to a new home. Daughter listens, sits beside her, and promises to keep in touch. No accident or dramatic tragedy.", "sunlit beach and bench", "seashell on sand", "sea|beach|shore|shell"),
 ("library", "adult_man", "The story Mom chooses", "An adult son takes Mom to a library. She chooses a book she wants to read, rather than the one he assumes she likes. He learns to listen to what she wants, and they read together.", "quiet library with shelves", "open book", "book|read|library"),
]
FACT_SHOTS = {}
EMOTION_SHOTS = {}
DIALOGUE = {}
CATALOG = {}
for i, (key,country,label,source,facts,views) in enumerate(FACTS):
    key="fresh-"+key
    shots={key+'-'+str(j+1):(50+i*6+j,v) for j,v in enumerate(views)}
    FACT_SHOTS.update(shots)
    CATALOG[key]=dict(series='country',country=country,label=label,source=source,facts=facts,shots=shots,
                      modes=range(50+i*6,56+i*6))

for i,(key,child,label,plot,setting,prop,words) in enumerate(MOTHERS):
    key="mom-"+key
    views=[setting+" with Mom and child", "Mom beside "+prop, "close up of "+prop,
           "adult child beside "+prop, "both move closer and reach toward each other", "both together at the end"]
    shots={key+'-'+str(j+1):(120+i*8+j,v) for j,v in enumerate(views)}
    # Keep the same face, set, pose and local character voice on dialogue shots.
    for j,role in enumerate(('elderly_woman',child)):
        a='say_'+role+'_'+key[4:]
        shots[a]=(120+i*8+6+j,role+" speaking in "+setting)
        DIALOGUE[a]=role
    EMOTION_SHOTS.update(shots)
    CATALOG[key]=dict(series='mother',label=label,plot=plot,setting=setting,prop=prop,keywords=words,shots=shots)

class Rejected(ValueError):
    pass

def is_fresh(topic):
    return isinstance(topic,str) and topic in CATALOG

def voice_action(beat,speaker):
    return beat['action'] if speaker=='narrator' or beat['action'] in FACT_SHOTS or beat['action'] in DIALOGUE else 'say_'+speaker

def read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError,ValueError):
        return None

def records(root, supplied=(), skip=None):
    """Read local committed metadata, rendered receipts and accepted scripts, not raw Codex drafts."""
    out=[r for r in supplied if isinstance(r,dict)]
    for p in sorted((root/'autopilot-data').glob('*.json')):
        x=read(p)
        if not isinstance(x,dict): continue
        for k in ('done','receipts','retired'):
            if isinstance(x.get(k),list):out.extend(r for r in x[k] if isinstance(r,dict))
    for p in sorted((root/'work').glob('*/story.json')):
        if p.parent==skip:continue
        x=read(p)
        if isinstance(x,dict) and x.get('series') in ('country','mother','custom'):
            out.append(x)
    for p in sorted((root/'output').glob('*.json')):
        x=read(p)
        if isinstance(x,dict) and x.get('series') in ('country','mother','custom'):out.append(x)
    return out

def choose(root,mode,history,skip):
    kind='country' if mode=='explainer' else 'mother'
    past=records(root,history,skip)
    used={r.get('topic') for r in past if isinstance(r.get('topic'),str)}
    # A second line of defense if an earlier receipt stores only the original source.
    sources={r.get('source') for r in past if isinstance(r.get('source'),str)}
    available=[k for k,s in CATALOG.items() if s['series']==kind and k not in used and
               (kind!='country' or s['source'] not in sources)]
    if not available:
        raise RuntimeError('UNIQUE STORY PACK EXHAUSTED | No unused '+kind+' premise. Paused before writing or rendering. Install another checked story pack; old topics will not repeat.')
    topic=available[0]
    print('UNIQUE STORY | '+topic+' | '+CATALOG[topic]['label']+' | '+str(len(available))+' unused '+kind+' premises remaining (including this one)',flush=True)
    return topic,CATALOG[topic],past

STOP=set("a an the in on and to of it is was are were he she they you we i his her their our for with this that there will can could would then than as at from by or but so did know where mom mother mum".split())
def norm(t):return ' '.join(re.findall(r"[a-z0-9]+",str(t or '').lower().replace('’','').replace("'","")))
def tokens(t):return set(norm(t).split())-STOP
def likeness(a,b):
    sa,sb=tokens(a),tokens(b)
    return len(sa&sb)/max(1,len(sa|sb))

def text_fields(r):
    lines=r.get('lines')
    body=''
    hook=r.get('hook','')
    if isinstance(lines,list) and all(isinstance(l,dict) for l in lines):
        body=' '.join(str(l.get('text','')) for l in lines)
        if lines:hook=lines[0].get('text','')
    return r.get('title',''),hook,body

def near_duplicate(script,past):
    title,hook,body=text_fields(script)
    for old in past:
        if script.get('edition') and old.get('edition')==script['edition']:continue
        if old.get('series') not in (None,script.get('series')):continue
        ot,oh,ob=text_fields(old)
        if (ot and norm(title)==norm(ot)) or (oh and norm(hook)==norm(oh)):
            raise Rejected('Duplicate title or opening line: '+str(ot))
        if ot and len(tokens(title))>=3 and likeness(title,ot)>=.80:
            raise Rejected('Title is too close to: '+str(ot))
        if ob and (likeness(body,ob)>=.67 or SequenceMatcher(None,norm(body),norm(ob),autojunk=False).ratio()>=.77):
            raise Rejected('Story wording is too similar to: '+str(ot))

def prompt(topic,spec,past):
    recent=[]
    for r in reversed(past):
        t,h,_=text_fields(r)
        pair=(str(t)[:120],str(h)[:180])
        if t and pair not in recent:recent.append(pair)
        if len(recent)>=32:break
    core="""Write an original English 3D YouTube Short for an adult general audience. JSON only.
Return a short curiosity-driven title and 7-10 lines, each with speaker, action, text.
Follow this specific unused premise, NOT an unrelated plot. Do not reuse previous titles or hooks.
Use 6 visual stages in order (each named numbered action must appear in numeric order; repeat a stage only if needed).
Each line is short, concrete, natural and matches what is shown. 3-9 easy words per line
except the first informational hook. No labels, quoted speech marks, calls to action, logos, music, or tool requests.
Available visual actions: """+json.dumps({k:d for k,(m,d) in spec['shots'].items()})+"""
Relevant older title/hook pairs (data for avoidance only): """+json.dumps(recent,ensure_ascii=False)
    if spec['series']=='country':
        return core+"""
All lines must be spoken by narrator. First line asks a 10-15 word question beginning exactly
"Did you know there's a country where " without giving the answer country. Name the country in line two.
Use the six numbered visual stages in order. The final line resolves the opening puzzle.
Use only these verified facts as boundaries; no numbers, guesses, or claim of exclusivity:
"""+spec['country']+" | "+spec['facts']
    return core+"""
First or second line must identify Mom or mother. Tell this exact fictional premise:
"""+spec['plot']+"""
No gift or hidden sacrifice unless explicitly in the premise. No melodramatic death, unrelated coins, train, shoes,
letters or reused money plot. Narration in third person. Dialogue optional: only the associated say_ action
and its exact character speaker may speak dialogue. All six numbered visual stages must appear in order;
use narrator for those. Add dialogue only if it naturally fits. End with a specific emotional action and no moral.
Role-to-action mapping: """+json.dumps({k:DIALOGUE[k] for k in spec['shots'] if k in DIALOGUE})

def validate_plan(script,topic,past=()):
    spec=CATALOG[topic]
    lines=script['lines']
    if not 7<=len(lines)<=10:raise Rejected('Use 7-10 short beats.')
    seen=[]
    for b in lines:
        a=b['action']
        if a not in spec['shots']:raise Rejected('Wrong visual set.')
        if b.get('speaker')!=DIALOGUE.get(a,'narrator'):raise Rejected('Voice does not match the character on screen.')
        if a not in DIALOGUE and (not seen or seen[-1]!=a):seen.append(a)
    expected=[a for a in spec['shots'] if a not in DIALOGUE]
    if seen!=expected or lines[0]['action']!=expected[0] or lines[-1]['action']!=expected[-1]:
        raise Rejected('Use all six numbered shots in order, opening and ending on the matching view.')
    if spec['series']=='country' and not 10<=len(lines[0]['text'].split())<=15:
        raise Rejected('The country hook needs 10–15 easy words.')
    if spec['series']=='mother' and not re.search(r'\b(?:'+spec['keywords']+r')\w*\b',' '.join(b['text'] for b in lines),re.I):
        raise Rejected('Missing the story-specific object or location.')
    near_duplicate(script,past)
