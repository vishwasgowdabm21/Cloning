import json
import re

def normalize(text):
    return re.sub(r'[^a-zA-Z0-9]', '', text).lower()

def create_timeline():
    # Load whisper output
    try:
        with open('output/production/assets/audio/timestamps.json', 'r') as f:
            data = json.load(f)
    except FileNotFoundError:
        print("waiting for timestamps...")
        return

    words = []
    for segment in data.get('segments', []):
        for w in segment.get('words', []):
            words.append({
                'text': normalize(w['text']),
                'start': w['start'],
                'end': w['end']
            })

    def find_time_for_phrase(phrase, start_index=0):
        phrase_words = [normalize(w) for w in phrase.split()]
        for i in range(start_index, len(words) - len(phrase_words) + 1):
            match = True
            for j, pw in enumerate(phrase_words):
                if words[i+j]['text'] != pw:
                    match = False
                    break
            if match:
                return words[i]['start'], i + len(phrase_words)
        return None, start_index

    scenes = []

    # Map visual events to phrases
    cues = [
        {"phrase": "Two hundred people", "type": "TextCard", "props": {"text": "200 PEOPLE"}},
        {"phrase": "He needed the pilot", "type": "Gallery", "props": {"images": "reddit"}},
        {"phrase": "laboratory in Connecticut", "type": "Image", "props": {"src": "vintage_lab_panel.png"}},
        {"phrase": "Sixty-five percent", "type": "TextCard", "props": {"text": "65%", "color": "red"}},
        {"phrase": "Sixty-five to ten", "type": "TextCard", "props": {"text": "65% -> 10%"}},
        {"phrase": "It's 2011. Jeffrey Epstein's Manhattan", "type": "Image", "props": {"src": "manhattan_townhouse_night.png"}},
        {"phrase": "Les Wexner", "type": "Parallax", "props": {"fg": "wexner_cutout.png", "bg": "ambient_boardroom.png"}},
        {"phrase": "Trick two euphemistic language", "type": "TextCard", "props": {"text": "JANE DOE"}},
        {"phrase": "quit their job to run a website", "type": "TextCard", "props": {"text": "FULL TIME. NO SALARY."}},
        {"phrase": "found twenty-five people who posted", "type": "TextCard", "props": {"text": "25 PEOPLE"}},
        {"phrase": "Both Bill Clinton and Donald Trump", "type": "Parallax", "props": {"fg1": "clinton_cutout.png", "fg2": "trump_cutout.png", "bg": "flight_logs.png"}},
        {"phrase": "Hannah Arendt", "type": "Image", "props": {"src": "hannah_arendt_vintage.png"}},
        {"phrase": "the banality of evil", "type": "TextCard", "props": {"text": "THE BANALITY OF EVIL"}},
        {"phrase": "One visible no changed", "type": "Image", "props": {"src": "empty_dinner_chair.png"}},
        {"phrase": "What are you continuing right now", "type": "TextCard", "props": {"text": "WHAT ARE YOU CONTINUING RIGHT NOW?"}}
    ]

    last_idx = 0
    for cue in cues:
        t, new_idx = find_time_for_phrase(cue['phrase'], last_idx)
        if t is not None:
            cues_out = cue.copy()
            cues_out['timestamp_sec'] = t
            scenes.append(cues_out)
            last_idx = new_idx
        else:
            print(f"Phrase not found: {cue['phrase']}")

    with open('output/production/edit_map.json', 'w') as f:
        json.dump(scenes, f, indent=2)

    print("Edit map created!")

if __name__ == '__main__':
    create_timeline()
