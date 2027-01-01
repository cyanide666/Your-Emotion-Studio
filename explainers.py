"""Shot catalogue and source notes for the English explainer mode."""
import json
SHOTS={
 'turtle_close':(40, 'tiny turtle walking by a rail'),
 'train_stop':(41, 'a train brakes near a red light'),
 'turtle_walk':(42, 'a turtle between the rails from above'),
 'track_switch':(43, 'a turtle approaches the point where the track splits'),
 'signal_red':(44, 'a bright red signal close up'),
 'rescue_ditch':(45, 'an empty rescue ditch under the tracks seen from above'),
 'turtle_drop':(46, 'a turtle slips gently into the ditch'),
 'lift_turtle':(47, 'a gloved hand picks up the turtle'),
 'train_go':(48, 'a train passes a green light'),
 'turtle_safe':(49, 'close up of the rescued turtle in a glove'),
 'slide_wide':(20,'an avalanche rushing toward a closed road, teaser'),
 'slide_start':(21,'snow starting to slide high on a mountain'),
 'slide_follow':(22,'follow the snow downhill'),
 'gate_down':(23,'a red car stops as a barrier drops'),
 'gate_up':(24,'the gate opens and the red car drives through'),
 'red_car':(25,'track a red car with luggage on its roof'),
 'pass_aerial':(26,'traffic beneath steep slopes'),
 'road_buried':(27,'fallen snow covers an empty highway'),
 'plow':(28,'a plow clears snow from the highway'),
 'look_up':(29,'look up the slope'),
 'snow_check':(30,'a ruler and the layers of a snowpack'),
 'red_light':(31,'closed traffic barrier, red light'),
 'night_train':(32,'train headlights in the snow at night'),
 'empty_seats':(33,'empty train seats seen through a lit window'),
 'train_windows':(34,'tracking shot along illuminated train windows'),
 'station_pass':(35,'night train passes lamps without stopping'),
 'rail_snow':(36,'snow accumulates on the rails'),
 'train_wheels':(37,'train wheels passing over the snowy rails'),
 'night_aerial':(38,'overhead shot of the moving train at night'),
 'morning_train':(39,'train running in daylight')
}
TOPICS={
 'turtles':dict(modes=range(40,50),source='https://goodlifeaward.env.go.jp/report/264/',
 facts="""In Nara, Japan, turtles sometimes walked along a railway. Some became trapped
where the tracks split. The moving rails could no longer switch, so the signals stayed red
and trains had to wait. Fences did not solve this. Workers put U-shaped ditches under the
rails before the split. Turtles fell into them and workers could lift them out safely.
Ten turtles were saved between April and August 2015. Show this as a past event.
The ditch was a place to pick them up. Never describe a tunnel they walked through.
Use no other facts or numbers. No harm on screen."""),
 'avalanche':dict(modes=range(20,32),source='https://www.canada.ca/en/department-national-defence/services/operations/military-operations/current-operations/operation-palaci.html',
 facts="""Rogers Pass, British Columbia, Canada. A highway and a railway cross the mountains.
A large natural slide could block them. Parks Canada scientists track snow conditions.
Before a controlled release, crews close BOTH routes to traffic. Teams deliberately trigger
smaller avalanches to reduce the risk of a bigger one later. Crews clear fallen snow
before reopening. No technical instructions. Show the paradox in the first shot.
If showing the slide before closure, treat that shot as a flash-forward.
Follow a car, the stop light, or the snow itself. Finish by paying off the opening image."""),
 'ghost-train':dict(modes=range(32,40),source='https://www.networkrail.co.uk/rail-travel/delays-explained/snow-and-ice/',
 facts="""Britain. During winter weather, empty passenger trains can run at night to help
keep the tracks clear of snow and ice. These are nicknamed ghost trains.
Carrying no passengers does not mean no driver. Never claim that all lines are cleared
or that trains run every night. Use the empty seats, railway tracks or headlights as a
visual clue, then show why that journey helps passengers the next morning.""")
}
from ye_fresh import FACT_SHOTS, CATALOG
SHOTS.update(FACT_SHOTS)
TOPICS.update({key:dict(modes=spec["modes"],source=spec["source"],facts=spec["facts"])
               for key,spec in CATALOG.items() if spec["series"]=="country"})

def brief(root):
    # Count completed jobs only. A failed generation or render does not consume a topic.
    from series import completed
    latest={}
    seen=set()
    for path,item in completed(root):
        edition=item.get('edition',path.name)
        topic=item.get('topic')
        if not isinstance(edition,str) or edition in seen or not isinstance(topic,str) or topic not in TOPICS:continue
        seen.add(edition)
        latest[topic]=len(seen)
    key=min(TOPICS,key=lambda t:latest.get(t,0))
    spec=TOPICS[key]
    visuals={k:d for k,(m,d) in SHOTS.items() if m in spec['modes']}
    return key,visuals,spec
def prompt(visuals,spec,last):
    return """Write a fresh original English 3D explainer Short for a general audience. JSON only.
Give it a specific, curiosity-driven title and 7-12 lines of 2-9 words each. No word longer than 14 characters.
Each line has speaker, action, text. Begin immediately with something puzzling on screen.
Let viewers predict what happens, show the real danger or problem, and reveal how the solution works.
End with a callback that changes the meaning of the first shot. Short sentences. No generic intro, outro,
fictional backstory, moral, invented quotes, brand names, stage directions, or requests to subscribe.
Use the smallest cast the story needs. The narrator alone is usually best.
If a viewer question genuinely sharpens the puzzle, give it to an optional off-screen voice
(adult_man, adult_woman, elderly_man, elderly_woman). Keep one consistent voice per person.
No cast quotas. Never attribute a made-up line to a real person. No speech labels in text.
Use only these supplied facts, with a new angle. No tools or web calls. No added claims, dates or numbers.
"""+spec['facts']+"\nEach action must match the words. Use at least five different shots. Available shots "+json.dumps(visuals)+"\nAvoid these previous titles and hooks "+json.dumps(last,ensure_ascii=False)
