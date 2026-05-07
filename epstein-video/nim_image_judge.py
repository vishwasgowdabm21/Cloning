import os, base64, requests, sys

api_key = os.getenv("NVIDIA_API_KEY")
if not api_key:
    print("No NVIDIA_API_KEY")
    sys.exit(1)

invoke_url = "https://ai.api.nvidia.com/v1/gr/meta/llama-3.2-90b-vision-instruct/chat/completions"

images_to_check = {
    "Donald Trump": "public/assets/generated/vips/trump.jpg",
    "Bill Clinton": "public/assets/generated/vips/clinton.jpg",
    "FBI Headquarters": "public/assets/generated/vips/fbi.jpg",
    "Elon Musk": "public/assets/generated/vips/musk.jpg"
}

headers = {
    "Authorization": f"Bearer {api_key}",
    "Accept": "application/json"
}

for name, path in images_to_check.items():
    if not os.path.exists(path):
        continue
    with open(path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("utf-8")
        
    payload = {
        "model": "meta/llama-3.2-90b-vision-instruct",
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text", 
                        "text": f"You are a harsh editorial image reviewer for a premium documentary. This image is supposed to represent {name}. Does it look realistic, high quality, and appropriate? If it looks like 'horse shit' or obvious fake cheap AI art, be brutally honest. Rate it out of 10."
                    },
                    {
                        "type": "image_url", 
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{encoded}"
                        }
                    }
                ]
            }
        ],
        "max_tokens": 512,
        "temperature": 0.2
    }
    
    res = requests.post(invoke_url, headers=headers, json=payload)
    data = res.json()
    try:
        print(f"\n--- JUDGING: {name} ---")
        print(data['choices'][0]['message']['content'])
    except Exception as e:
        print("Error:", e, data)
