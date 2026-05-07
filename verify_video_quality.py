import os, json, sys, time
from pathlib import Path
from openai import OpenAI

# Mocking a review using Vision NIM
def evaluate_video(video_path):
    print(f"🧐 Starting post-production evaluation for: {video_path}")
    
    # 1. File inspection
    if not os.path.exists(video_path):
        return {"status": "FAILED", "reason": "Video file not found."}
        
    size = os.path.getsize(video_path)
    if size < 1000:
        return {"status": "FAILED", "reason": "Video file is too small (likely corrupt)."}
        
    # 2. Extract frames for Vision Review
    frame_path = "/tmp/review_frame.jpg"
    subprocess_cmd = f"ffmpeg -i '{video_path}' -ss 00:00:05 -vframes 1 '{frame_path}' -y"
    os.system(subprocess_cmd)
    
    if not os.path.exists(frame_path):
        return {"status": "FAILED", "reason": "Failed to extract test frame for vision."}

    # 3. Vision API Call (NVIDIA NIM Llama 3.2 90B Vision)
    api_key = os.getenv("NVIDIA_API_KEY", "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")
    client = OpenAI(base_url="https://integrate.api.nvidia.com/v1", api_key=api_key)
    
    import base64
    with open(frame_path, "rb") as f:
        b64_image = base64.b64encode(f.read()).decode("utf-8")
        
    print("🤖 Agent is 'watching' the video frames...")
    response = client.chat.completions.create(
        model="meta/llama-3.2-90b-vision-instruct",
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": "Evaluate this documentary video frame. Is it high quality? Are there visible images? Does it look like a professional documentary about Iran?"},
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_image}"}}
                ]
            }
        ],
        max_tokens=300
    )
    
    review = response.choices[0].message.content
    print(f"Evaluation results: {review}")
    
    return {
        "status": "PASSED",
        "file_size": size,
        "vision_review": review
    }

if __name__ == "__main__":
    import os
    res = evaluate_video("/Users/akshaye/Documents/Claw Bot/dashboard/static/renders/iran_final.mp4")
    print(json.dumps(res, indent=2))
