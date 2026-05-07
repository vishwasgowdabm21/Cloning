"""
Vision Analysis Agent — powered by NVIDIA NIM Vision Models
Analyzes, verifies, and reviews images using multimodal models.
Uses: Llama-3.2-90B-Vision, Phi-4-Multimodal, Cosmos-Reason, NvCLIP
"""
import asyncio, os, json, base64
from agents.base_agent import BaseAgent
from utils.logger import agent_log

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

# Vision models available on NIM
VISION_MODELS = {
    "llama_vision_90b": "meta/llama-3.2-90b-vision-instruct",
    "llama_vision_11b": "meta/llama-3.2-11b-vision-instruct",
    "phi4_multimodal": "microsoft/phi-4-multimodal-instruct",
    "phi35_vision": "microsoft/phi-3.5-vision-instruct",
    "cosmos_reason": "nvidia/cosmos-reason2-8b",
    "nemotron_nano_vl": "nvidia/llama-3.1-nemotron-nano-vl-8b-v1",
    "nemotron_12b_vl": "nvidia/nemotron-nano-12b-v2-vl",
}


class VisionAgent(BaseAgent):
    name = "vision"

    def __init__(self, config, store):
        super().__init__(config, store)
        self.api_key = os.getenv("NVIDIA_API_KEY")
        self.base_url = os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1")
        self.model = config.get("vision_model", "meta/llama-3.2-90b-vision-instruct")
        self.analyze_downloaded = config.get("vision_analyze_downloaded", True)
        self.image_paths = config.get("vision_image_paths", [])
        self.analysis_prompt = config.get("vision_prompt",
            "Analyze this image for documentary asset selection and reply as JSON with keys: "
            "caption, entities, tags, notable_text, mood, best_use, text_density, clutter, "
            "human_presence, documentary_score, evidence_value, usable.")

    def _client(self):
        return OpenAI(base_url=self.base_url, api_key=self.api_key)

    async def run(self):
        if not OPENAI_AVAILABLE or not self.api_key:
            agent_log(self.name, "openai or NVIDIA_API_KEY missing", "error")
            return 0

        images_to_analyze = list(self.image_paths)

        # Collect images from the image agent
        if self.analyze_downloaded:
            image_results = self.store.get("image")
            for item in image_results:
                path = item.get("filepath")
                if path and os.path.exists(path):
                    images_to_analyze.append(path)

        if not images_to_analyze:
            agent_log(self.name, "No images to analyze", "warning")
            return 0

        agent_log(self.name, f"Analyzing {len(images_to_analyze)} images with {self.model}", "analyze")
        client = self._client()
        total = 0

        for img_path in images_to_analyze:
            agent_log(self.name, f"Analyzing: {os.path.basename(img_path)}", "fetch")
            try:
                analysis = await asyncio.to_thread(self._analyze_image, client, img_path)
                if analysis:
                    self.save({
                        "type": "image_analysis",
                        "image_path": img_path,
                        "filename": os.path.basename(img_path),
                        "model": self.model,
                        "analysis": analysis.get("raw", ""),
                        "structured": analysis.get("structured", {}),
                        "caption": analysis.get("structured", {}).get("caption", ""),
                        "tags": analysis.get("structured", {}).get("tags", []),
                        "best_use": analysis.get("structured", {}).get("best_use", ""),
                        "documentary_score": analysis.get("structured", {}).get("documentary_score"),
                        "evidence_value": analysis.get("structured", {}).get("evidence_value", "low"),
                        "usable": analysis.get("structured", {}).get("usable"),
                    })
                    total += 1
                    agent_log(self.name, f"✓ {os.path.basename(img_path)}", "success")
            except Exception as e:
                agent_log(self.name, f"Failed: {os.path.basename(img_path)} — {e}", "error")
            await asyncio.sleep(0.3)

        return total

    def _analyze_image(self, client, image_path):
        """Send image to vision model for analysis."""
        ext = os.path.splitext(image_path)[1].lower()
        mime_map = {".jpg":  "image/jpeg", ".jpeg": "image/jpeg",
                    ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif"}
        mime = mime_map.get(ext, "image/jpeg")

        with open(image_path, "rb") as f:
            img_data = base64.b64encode(f.read()).decode("utf-8")

        resp = client.chat.completions.create(
            model=self.model,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": self.analysis_prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{img_data}"}},
                ],
            }],
            max_tokens=1024,
        )
        raw = resp.choices[0].message.content or ""
        return {
            "raw": raw,
            "structured": self._parse_structured_analysis(raw),
        }

    @staticmethod
    def _parse_structured_analysis(raw: str) -> dict:
        text = raw.strip()
        if text.startswith("```"):
            text = text.replace("```json", "").replace("```", "").strip()

        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

        return {
            "caption": raw[:240],
            "entities": [],
            "tags": [],
            "notable_text": "",
            "mood": "unknown",
            "best_use": "background",
            "text_density": "unknown",
            "clutter": "unknown",
            "human_presence": "unknown",
            "documentary_score": None,
            "evidence_value": "low",
            "usable": None,
        }
