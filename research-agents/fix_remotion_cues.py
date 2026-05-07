import json

# Adjust cues based on the slight changes in the VO recording
cues = [
    {"phrase": "200 people", "type": "TextCard", "props": {"text": "200 PEOPLE"}},
    {"phrase": "pilot who flew the plane", "type": "Gallery", "props": {"images": "reddit"}},
    {"phrase": "laboratory in connecticut", "type": "Image", "props": {"src": "vintage_lab_panel.png"}},
    {"phrase": "65 percent", "type": "TextCard", "props": {"text": "65%", "color": "red"}},
    {"phrase": "65 to 10", "type": "TextCard", "props": {"text": "65% -> 10%"}},
    {"phrase": "jeffrey epsteins manhattan", "type": "Image", "props": {"src": "manhattan_townhouse_night.png"}},
    {"phrase": "less wexner", "type": "Parallax", "props": {"fg": "wexner_cutout.png", "bg": "ambient_boardroom.png"}},
    {"phrase": "jane does", "type": "TextCard", "props": {"text": "JANE DOE"}},
    {"phrase": "quit their job to run a website", "type": "TextCard", "props": {"text": "FULL TIME. NO SALARY."}},
    {"phrase": "25 people", "type": "TextCard", "props": {"text": "25 PEOPLE"}},
    {"phrase": "bill clinton and donald trump", "type": "Parallax", "props": {"fg1": "clinton_cutout.png", "fg2": "trump_cutout.png", "bg": "flight_logs.png"}},
    {"phrase": "hannah arendt", "type": "Image", "props": {"src": "hannah_arendt_vintage.png"}},
    {"phrase": "the banality of evil", "type": "TextCard", "props": {"text": "THE BANALITY OF EVIL"}},
    {"phrase": "put down their fork", "type": "Image", "props": {"src": "empty_dinner_chair.png"}},
    {"phrase": "what are you continuing right now", "type": "TextCard", "props": {"text": "WHAT ARE YOU CONTINUING RIGHT NOW?"}}
]

with open('output/production/assets/audio/timestamps.json', 'r') as f:
    data = json.load(f)

# normalize text logic
import re
def normalize(text): return re.sub(r'[^a-zA-Z0-9]', '', text).lower()

words = []
for segment in data.get('segments', []):
    for w in segment.get('words', []):
        words.append({'text': normalize(w['text']), 'start': w['start'], 'end': w['end']})

def find_time(phrase, start=0):
    pw = [normalize(w) for w in phrase.split()]
    for i in range(start, len(words) - len(pw) + 1):
        if all(words[i+j]['text'] == pw[j] for j in range(len(pw))):
            return words[i]['start'], i + len(pw)
    return None, start

scenes = []
last_idx = 0
for cue in cues:
    t, new_idx = find_time(cue['phrase'], last_idx)
    if t is not None:
        c = cue.copy()
        c['timestamp_sec'] = t
        scenes.append(c)
        last_idx = new_idx
    else:
        print(f"FAILED TO MATCH: {cue['phrase']}")

with open('output/production/assets/audio/edit_map.json', 'w') as f:
    json.dump(scenes, f, indent=2)
print("Remotion mappings fixed and synced to exact audio!")
