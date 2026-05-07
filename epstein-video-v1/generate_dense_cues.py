import json
import random
import os

# Load word timestamps
with open('/Users/akshaye/Documents/Claw Bot/epstein-video/src/assets/audio/timestamps.json', 'r') as f:
    ts_data = json.load(f)

# Collect available B-roll (Reddit images)
reddit_dir = "/Users/akshaye/Documents/Claw Bot/epstein-video/src/assets/reddit"
os.makedirs(reddit_dir, exist_ok=True)
# Fallback to the original output folder if we didn't copy properly
orig_reddit = "/Users/akshaye/Documents/Claw Bot/research-agents/output/Epstein Deep Scrape/images"
b_roll_files = [f for f in os.listdir(orig_reddit) if f.endswith(('.jpg', '.png', '.jpeg'))]

import shutil
for f in b_roll_files[:100]: # Copy top 100
    shutil.copy(os.path.join(orig_reddit, f), os.path.join(reddit_dir, f))

b_roll_pool = [f for f in b_roll_files[:100]]

# Key narrative events mapped manually:
key_cues = [
    {"time": 0.1, "type": "TextCard", "props": {"text": "200 PEOPLE", "subtext": "The Psychology of Looking Away"}},
    {"time": 12.0, "type": "TextCard", "props": {"text": "THEY KNEW."}},
    {"time": 26.0, "type": "TextCard", "props": {"text": "WHAT WAS WRONG WITH THE 200?"}},
    {"time": 63.5, "type": "Image", "props": {"src": "cocktail_party_crowd.png"}},
    {"time": 100.5, "type": "Image", "props": {"src": "milgram_experiment.png"}},
    {"time": 160.0, "type": "Image", "props": {"src": "milgram_experiment.png"}},
    {"time": 213.9, "type": "TextCard", "props": {"text": "65%", "color": "red"}},
    {"time": 275.6, "type": "TextCard", "props": {"text": "65% -> 10%"}},
    {"time": 298.7, "type": "Image", "props": {"src": "manhattan_townhouse_night.png"}},
    {"time": 360.0, "type": "Image", "props": {"src": "cocktail_party_crowd.png"}},
    {"time": 419.9, "type": "RedditDocument", "props": {"src": b_roll_pool[0]}},
    {"time": 455.9, "type": "TextCard", "props": {"text": "JANE DOE"}},
    {"time": 500.0, "type": "RedditDocument", "props": {"src": b_roll_pool[1]}},
    {"time": 591.6, "type": "TextCard", "props": {"text": "FULL TIME. NO SALARY."}},
    {"time": 622.8, "type": "TextCard", "props": {"text": "25 PEOPLE"}},
    {"time": 687.7, "type": "RedditDocument", "props": {"src": b_roll_pool[2]}},
    {"time": 745.1, "type": "Image", "props": {"src": "hannah_arendt_vintage.png"}},
    {"time": 786.6, "type": "TextCard", "props": {"text": "THE BANALITY OF EVIL"}},
    {"time": 869.8, "type": "Image", "props": {"src": "empty_dinner_chair.png"}},
    {"time": 936.3, "type": "TextCard", "props": {"text": "WHAT ARE YOU CONTINUING RIGHT NOW?"}}
]

dense_cues = []
current_time = 0
end_time = ts_data['segments'][-1]['end'] if ts_data['segments'] else 1620

# Every 6-8 seconds, if there is no key cue, insert a B_Roll Reddit image or ambient image
b_roll_idx = 0
while current_time < end_time:
    # Check if a key cue is near this time (+- 4 seconds)
    nearby_key = [c for c in key_cues if current_time <= c['time'] < current_time + 4]
    
    if nearby_key:
        dense_cues.append({"timestamp_sec": nearby_key[0]['time'], **nearby_key[0]})
        current_time = nearby_key[0]['time'] + 6 # Jump ahead
    else:
        # Insert a Reddit document or image
        if b_roll_idx < len(b_roll_pool):
            dense_cues.append({
                "timestamp_sec": current_time,
                "type": "RedditDocument",
                "props": { "src": f"{b_roll_pool[b_roll_idx]}" }
            })
            b_roll_idx += 1
        current_time += random.uniform(6.0, 9.0) # B-roll holds for 6-9 seconds

dense_cues.sort(key=lambda x: x['timestamp_sec'])

with open('/Users/akshaye/Documents/Claw Bot/epstein-video/src/assets/audio/edit_map.json', 'w') as f:
    json.dump(dense_cues, f, indent=2)

print(f"Generated {len(dense_cues)} dense cues for maximum retention.")
