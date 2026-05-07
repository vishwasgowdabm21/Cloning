import sys
import os
import subprocess

def extract_frames(video_path, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    duration = os.environ.get('CLIP_DURATION', '5')
    
    # We use .mkv instead of .mp4 for the final clip so that we don't have container issues with `-c copy` from MKV sources
    timestamps = {
        f"scene_1.{'mkv' if duration else 'jpg'}": os.environ.get('BEGIN_TS1', '00:00:45'),
        f"scene_2.{'mkv' if duration else 'jpg'}": os.environ.get('BEGIN_TS2', '00:01:20'),
        f"scene_3.{'mkv' if duration else 'jpg'}": os.environ.get('MID_TS1', '00:12:30'),
        f"scene_4.{'mkv' if duration else 'jpg'}": os.environ.get('MID_TS2', '00:13:10'),
        f"scene_5.{'mkv' if duration else 'jpg'}": os.environ.get('END_TS1', '00:24:10'),
        f"scene_6.{'mkv' if duration else 'jpg'}": os.environ.get('END_TS2', '00:24:45')
    }
    
    for filename, ts in timestamps.items():
        out_path = os.path.join(out_dir, filename)
        
        if filename.endswith(".mkv") or filename.endswith(".mp4"):
            print(f"Extracting {duration}s clip starting at {ts} (LOSSLESS COPY, No Compression)...")
            cmd = ['ffmpeg', '-y', '-ss', ts, '-i', video_path, '-t', duration, '-c:v', 'copy', '-c:a', 'copy', out_path]
        else:
            print(f"Extracting frame at {ts}...")
            cmd = ['ffmpeg', '-y', '-ss', ts, '-i', video_path, '-frames:v', '1', out_path]
            
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.path.exists(out_path):
            print(f"Successfully created {filename} at {ts}")
        else:
            print(f"Failed to extract {filename} at {ts}")

if __name__ == '__main__':
    if len(sys.argv) < 3:
        print("Usage: python3 extract_frames.py <video_path> <output_dir>")
        sys.exit(1)
    extract_frames(sys.argv[1], sys.argv[2])
