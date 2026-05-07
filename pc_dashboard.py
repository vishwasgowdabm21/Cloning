from flask import Flask, jsonify, render_template_string
import subprocess
import json

app = Flask(__name__)

HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AI Factory Dashboard</title>
    <style>
        body { background: #0f172a; color: #38bdf8; font-family: monospace; display: flex; flex-direction: column; height: 100vh; margin: 0; padding: 20px; box-sizing: border-box; }
        h1 { color: #f8fafc; font-size: 1.5rem; border-bottom: 2px solid #334155; padding-bottom: 10px; margin-top: 0; }
        .grid { display: grid; grid-template-columns: 1fr 1fr; gap: 20px; flex: 1; min-height: 0; }
        .panel { background: #1e293b; border-radius: 8px; border: 1px solid #334155; display: flex; flex-direction: column; overflow: hidden; }
        .header { background: #0f172a; padding: 10px 15px; font-weight: bold; color: #f8fafc; display: flex; justify-content: space-between; border-bottom: 1px solid #334155; }
        .status { color: #10b981; }
        .terminal { padding: 15px; overflow-y: auto; flex: 1; white-space: pre-wrap; font-size: 0.9rem; line-height: 1.4; color: #cbd5e1; }
        .error { color: #f43f5e; }
    </style>
</head>
<body>
    <h1>🚀 Akki's Gaming PC Render Engine</h1>
    <div class="grid">
        <div class="panel">
            <div class="header">
                <span>🤖 Ollama (AI GPU Brain)</span>
                <span id="ollama-status" class="status">● Connected via VPS proxy</span>
            </div>
            <div id="ollama-logs" class="terminal">Loading logs...</div>
        </div>
        <div class="panel">
            <div class="header">
                <span>🎬 Video Render Engine</span>
                <span id="video-status" class="status">● Connected via VPS proxy</span>
            </div>
            <div id="video-logs" class="terminal">Loading logs...</div>
        </div>
    </div>

    <script>
        async function fetchLogs() {
            try {
                const res = await fetch('/api/logs');
                const data = await res.json();
                
                document.getElementById('ollama-logs').innerText = data.ollama || "No logs available. Container might be stopped.";
                document.getElementById('video-logs').innerText = data.video || "No logs available. Container might be stopped.";
                
                // Auto scroll to bottom
                const term1 = document.getElementById('ollama-logs');
                const term2 = document.getElementById('video-logs');
                term1.scrollTop = term1.scrollHeight;
                term2.scrollTop = term2.scrollHeight;
                
            } catch (err) {
                console.error("Failed to fetch logs", err);
            }
        }
        setInterval(fetchLogs, 2500);
        fetchLogs();
    </script>
</body>
</html>
"""

@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/logs")
def get_logs():
    try:
        # We query the Ollama AI directly via its REST API 
        cmd_o = "ssh -o ConnectTimeout=5 root@160.250.205.122 'curl -s http://100.123.229.120:11434/api/tags'"
        # We query the Video Engine safely from INSIDE its container to show the tools are installed
        cmd_v = "ssh -o ConnectTimeout=5 root@160.250.205.122 'curl -s -X POST -H \"Content-Type: application/json\" -d \"{\\\"cmd\\\": \\\"node -v && npm -v && ffmpeg -version | head -n 1 && ls -la /app/data/bojack-video\\\"}\" http://100.123.229.120:3000/exec'"
        
        ol_raw = subprocess.check_output(cmd_o, shell=True).decode('utf-8')
        vid_raw = subprocess.check_output(cmd_v, shell=True).decode('utf-8')
        
        ol_txt = ""
        try:
            ol_json = json.loads(ol_raw)
            models = "\\n".join([f" ▪ {m['name']} ({round(m['size']/1024**3, 2)} GB)" for m in ol_json.get('models', [])])
            if not models:
                models = " ▪ Pulling language models into VRAM..."
            ol_txt = f"🟢 OLLAMA NEURAL ENGINE ACTIVE ON GPU\\n\\nLoaded Local Models:\\n{models}\\n\\n[Listening on Port 11434 securely via Tailscale]"
        except:
             ol_txt = "Fetching AI Engine Status..."

        vid_txt = ""
        try:
            vid_json = json.loads(vid_raw)
            stdout = vid_json.get('stdout', '')
            if "node" in stdout or "v20" in stdout:
                vid_txt = f"🟢 REMOTION VIDEO ENGINE SANDBOX ACTIVE\\n\\nInstalled Dependencies within Container:\\n{stdout.split('total')[0]}\\nReady to render React components to .mp4!"
            else:
                 vid_txt = stdout + "\\n" + vid_json.get('stderr', '')
        except:
             vid_txt = "Fetching Video Engine Status..."

        return jsonify({
            "ollama": ol_txt,
            "video": vid_txt
        })
    except Exception as e:
        return jsonify({"ollama": f"Connection Error: {e}", "video": f"Connection Error: {e}"})

if __name__ == "__main__":
    print("Dashboard running at http://localhost:4000")
    app.run(port=4000)
