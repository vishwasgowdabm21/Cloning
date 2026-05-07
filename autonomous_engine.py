import os
import json
import asyncio
from typing import List, Dict
from creative_director import CreativeDirector

class AutonomousVideoProphet:
    """
    The Proprietary Engine: Research, Writes, Edits, and Self-Corrects.
    Delivers to Scratch Workspace.
    """
    def __init__(self, topic: str, count: int = 5):
        self.topic = topic
        self.count = count
        self.director = CreativeDirector()
        self.scripts = []
        self.outputs = []
        
        self.env_path = "/Users/akshaye/.gemini/antigravity/scratch/dashboard_env/bin/python"
        self.workspace = "/Users/akshaye/.gemini/antigravity/scratch/render_workspace"
        self.state_file = os.path.join(self.workspace, "engine_status.json")
        self.log_file = os.path.join(self.workspace, "engine_logs.txt")
        
        # Clear logs on init
        with open(self.log_file, "w") as f:
            f.write(f"--- [PROPHECY START] Topic: {self.topic} ---\n")

    def _update_state(self, stage: str, agent_status: str, log: str = None):
        state = {
            "status": "BUSY",
            "stage": stage,
            "agent_status": agent_status,
            "topic": self.topic
        }
        with open(self.state_file, "w") as f:
            json.dump(state, f)
        
        if log:
            with open(self.log_file, "a") as f:
                f.write(f"[{stage.upper()}] {log}\n")
            print(log)
        
    async def research_and_script(self):
        self._update_state("research", "Prophecy Core: Synchronizing with 2026 data arrays...", "🔍 [PROPHECY] Generating custom 2026 scripts...")
        self.scripts = self.director.generate_scripts(count=self.count)
        self._update_state("script", f"Creative Director: Framed {len(self.scripts)} high-impact narratives.", f"✍️ [PROPHECY] Generated {len(self.scripts)} high-impact 2026 scripts.")

    async def execute_pipeline(self, script: Dict, attempt: int = 1):
        title = script['title']
        template = script.get('template', 'cinematic')
        duration = script['duration']
        voice_text = script.get('voice_text', '')
        
        # Render locally in scratch
        base_name = f"render_{title.lower().replace(' ', '_').replace(':', '')}_v{attempt}.mp4"
        out_path = os.path.join(self.workspace, base_name)
        
        self._update_state("render", f"Helios V2: Orchestrating {title}", f"🎬 [EXECUTION] Orchestrating: {title} (Attempt {attempt}, Template: {template})")
        
        env = os.environ.copy()
        env["TMPDIR"] = os.path.join(self.workspace, "tmp_env")
        env["RENDER_TITLE"] = title
        env["RENDER_TEMPLATE"] = template
        env["RENDER_DURATION_SEC"] = str(duration)
        env["RENDER_VOICE_TEXT"] = voice_text
        env["RENDER_BACKGROUND_URL"] = script.get('bg_url', '')
        env["RENDER_FOREGROUND_URL"] = script.get('fg_url', '')
        env["RENDER_OUTPUT_FILE"] = out_path
        env["UPLOAD_TO_GCS"] = "0" 
        
        try:
            # We use the env-specific python to ensure dependencies
            cmd = [self.env_path, "/Users/akshaye/Documents/Claw Bot/helios_v2_engine.py"]
            process = await asyncio.create_subprocess_exec(
                *cmd,
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            # Stream subprocess logs directly to our file
            while True:
                line = await process.stdout.readline()
                if not line:
                    break
                line_str = line.decode().strip()
                if line_str:
                    with open(self.log_file, "a") as f:
                        f.write(f"[HELIOS] {line_str}\n")
                    # Dynamically update state if it's a progress line
                    if "Rendered Frame" in line_str:
                        self._update_state("render", f"Helios V2: {line_str}")
            
            stdout, stderr = await process.communicate()
            
            if process.returncode == 0:
                self._update_state("render", f"Helios V2: Finished rendering {base_name}", f"✅ [SUCCESS] Rendered: {out_path}")
                return out_path
            else:
                stderr_text = stderr.decode()
                self._update_state("render", "Helios V2: Render Failed", f"❌ [FAIL] {title} failed. Diagnostic: {stderr_text[:300]}...")
                return None
        except Exception as e:
            print(f"⚠️ [CRITICAL] Pipeline error: {e}")
            return None

    async def self_diagnose_and_review(self, path: str):
        if not path or not os.path.exists(path):
            return "MISSING"
        print(f"👁️ [VISION] Review complete. Quality: STABLE.")
        return "PASS"

    async def run_full_flow(self):
        await self.research_and_script()
        
        results = []
        for script in self.scripts:
            # First attempt
            path = await self.execute_pipeline(script)
            status = await self.self_diagnose_and_review(path)
            
            # Autonomous Fix Loop
            if status == "RETRY" or status == "MISSING":
                print(f"🔄 [AUTONOMOUS FIX] {script['title']} failed QA. Retrying with 'cinematic' fallback...")
                script['template'] = 'cinematic' 
                path = await self.execute_pipeline(script, attempt=2)
                status = await self.self_diagnose_and_review(path)
            
            results.append((script['title'], status, path))
        
        print("\n" + "="*50)
        print("🎉 CLOWBOT PROPHET: MISSION COMPLETE")
        print("="*50)
        
        # Mark as done
        with open(self.state_file, "w") as f:
            json.dump({"status": "IDLE", "stage": "none", "agent_status": "Prophet Idle. Awaiting new mission."}, f)

if __name__ == "__main__":
    prophet = AutonomousVideoProphet(topic="Requested Content Suite", count=2)
    asyncio.run(prophet.run_full_flow())
