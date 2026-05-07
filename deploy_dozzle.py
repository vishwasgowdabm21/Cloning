import requests

data = {
    "cmd": "docker run -d --name dozzle --restart always -p 8080:8080 -v /var/run/docker.sock:/var/run/docker.sock amir20/dozzle:latest"
}
try:
    resp = requests.post("http://100.123.229.120:3000/exec", json=data)
    print(resp.json())
except Exception as e:
    print(f"Error: {e}")
