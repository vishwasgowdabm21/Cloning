import json
import re
from difflib import SequenceMatcher

def clean_text(text):
    return re.sub(r'[^a-zA-Z0-9\s]', '', text).lower().replace('\n', ' ')

def check():
    with open('output/production/assets/audio/timestamps.json', 'r') as f:
        data = json.load(f)

    with open('output/script_training/epstein_psychology_script.md', 'r') as f:
        script = f.read()

    # Whisper full text
    aud_text = clean_text(" ".join(seg['text'] for seg in data['segments']))
    # Script full text
    scr_text = clean_text(script)

    s = SequenceMatcher(None, scr_text.split(), aud_text.split())
    # Compare ratio
    print(f"Transcription match ratio to the script: {s.ratio()*100:.2f}%")

    errors = []
    for tag, i1, i2, j1, j2 in s.get_opcodes():
        if tag == 'replace':
            errors.append(f"VOICEOVER DIFF (L{i1}:{j1}) - Script says '{' '.join(scr_text.split()[i1:i2])}' BUT Audio says '{' '.join(aud_text.split()[j1:j2])}'")
        elif tag == 'delete':
            errors.append(f"VOICEOVER OMITTED (L{i1}) - Script had: '{' '.join(scr_text.split()[i1:i2])}'")
        elif tag == 'insert':
            errors.append(f"VOICEOVER ADDED (L{j1}) - Audio had: '{' '.join(aud_text.split()[j1:j2])}'")

    with open('output/production/assets/audio/transcription_diff.txt', 'w') as f:
        if len(errors) < 200:
            f.write("\n".join(errors))
        else:
            f.write("Too many differences to list clearly. It's likely music was included or Voiceover artist went significantly off-script.\n")
            f.write("\n".join(errors[:200]))

    print(f"Logged {len(errors)} potential transcription errors/voiceover changes to transcription_diff.txt")

if __name__ == "__main__":
    check()
