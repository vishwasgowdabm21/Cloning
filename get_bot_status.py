import urllib.request
import json
import os

DISCORD_TOKEN = os.environ.get('DISCORD_TOKEN')

if not DISCORD_TOKEN:
    print("NO_TOKEN")
else:
    try:
        req = urllib.request.Request("https://discord.com/api/v10/users/@me", headers={"Authorization": f"Bot {DISCORD_TOKEN}"})
        with urllib.request.urlopen(req) as res:
            data = json.loads(res.read().decode('utf-8'))
            print("OK_TOKEN")
            client_id = data.get('id')
            if client_id:
                print(f"CLIENT_ID:{client_id}")
    except Exception as e:
        print(f"ERR_TOKEN: {e}")
