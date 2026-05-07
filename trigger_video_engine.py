import requests

data = {
    "cmd": "curl -s http://100.107.39.82:8000/bojack-video.zip -o /app/data/bojack-video.zip && cd /app/data && python -c 'import zipfile; zipfile.ZipFile(\"bojack-video.zip\", \"r\").extractall(\".\")' && cd bojack-video && npm install"
}
try:
    resp = requests.post("http://100.123.229.120:3000/exec", json=data)
    print(resp.json())
except Exception as e:
    print(f"Error: {e}")
