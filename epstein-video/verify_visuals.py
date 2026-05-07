import os
import base64
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv("../research-agents/.env")

# Initialize OpenAI client pointing to NVIDIA NIM
client = OpenAI(
    base_url=os.environ.get("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1"),
    api_key=os.environ.get("NVIDIA_API_KEY") 
)

def image_to_base64(image_path):
    with open(image_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

frames_to_check = [
    "preview_frames/frame_001.png", # Start of video
    "preview_frames/frame_018.png", # Around when "200 PEOPLE" drops
    "preview_frames/frame_028.png", # Middle of ambient background + voiceover
]

for frame in frames_to_check:
    if os.path.exists(frame):
        print(f"Analyzing {frame}...")
        b64_image = image_to_base64(frame)
        
        try:
            response = client.chat.completions.create(
                model="meta/llama-3.2-90b-vision-instruct", # The NIM Vision model
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": "This is a frame from a stylistic video essay documentary about Jeffrey Epstein. Analyze the visual composition. Tell me exactly what text is on the screen, the background imagery, and if the typography looks cinematic, centered, and stark (like Exurb1a or Pursuit of Wonder)."},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64_image}"}}
                        ]
                    }
                ],
                max_tokens=300,
            )
            print("-" * 50)
            print(f"Result for {frame}:\n{response.choices[0].message.content}\n")
        except Exception as e:
            print(f"Error analyzing {frame}: {e}")
    else:
        print(f"Warning: {frame} not found.")
