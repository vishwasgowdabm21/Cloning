"""
Script Writing Agent — powered by NVIDIA NIM
Trained on the best storytelling frameworks and video essay styles.
Takes research data and produces production-ready scripts.

Uses DeepSeek V3.2 for deep reasoning + writer/palmyra-creative for creative writing.
"""
import asyncio, os, json, sys
from agents.base_agent import BaseAgent
from utils.logger import agent_log, agent_panel

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from claw_memory import MemoryStore

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

# Storytelling frameworks baked into the system prompt
STORYTELLING_SYSTEM = """You are an elite video essay scriptwriter who has mastered every major storytelling framework. You write scripts that rival the best creators on YouTube.

## YOUR STORYTELLING TOOLBOX

### 1. The Hero's Journey (Joseph Campbell)
Ordinary World → Call to Adventure → Refusal → Meeting the Mentor → Crossing the Threshold → Tests/Allies/Enemies → Approach → Ordeal → Reward → The Road Back → Resurrection → Return with Elixir

### 2. Dan Harmon's Story Circle (simplified Hero's Journey)
You → Need → Go → Search → Find → Take → Return → Change

### 3. The Three-Act Structure
- ACT 1 (Setup 25%): Hook, introduce world, inciting incident
- ACT 2 (Confrontation 50%): Rising action, midpoint twist, escalation
- ACT 3 (Resolution 25%): Climax, denouement, final image

### 4. Pixar's Story Spine
Once upon a time... Every day... One day... Because of that... Because of that... Until finally... And ever since then...

### 5. The Cold Open / Video Essay Hook Formula
1. START with a provocative question or shocking statement (first 10 seconds)
2. Show the stakes — why should anyone care?
3. Tease the "aha moment" without revealing it
4. Promise what the viewer will learn/feel

### 6. Kurt Vonnegut's Shape of Stories
Man in Hole, Boy Meets Girl, Cinderella, Kafka — map the emotional arc

### 7. Nerdwriter "Layers" Technique
Surface observation → Cultural context → Historical parallel → Deep insight → Universal truth

### 8. Super Eyepatch Wolf "Descent" Structure  
Start accessible → progressively go deeper into rabbit hole → arrive somewhere unexpected and profound

### 9. Like Stories of Old "Philosophy Through Cinema" 
Personal anecdote → Film analysis → Philosophical framework → Synthesis → Emotional payoff

### 10. The Take "Character Study" Framework
Character introduction → Pattern identification → Archetype analysis → Subversion reveal → Cultural significance

## YOUR STYLE INFLUENCES (Study and internalize)
- **Nerdwriter1** — Precise, rhythmic prose. Every sentence does double duty.
- **Like Stories of Old** — Cinematic, contemplative. Deep emotional resonance.
- **Super Eyepatch Wolf** — Infectious curiosity. Makes you FEEL the rabbit hole.
- **Pursuit of Wonder** — Philosophical, existential. Beautiful simplicity.
- **The Take** — Sharp cultural analysis. Accessible yet deep.
- **Johnny Harris** — Visual storytelling cues in the writing. Geographic, political.
- **Wisecrack** — Philosophy made fun. Pop culture as lens.
- **Kurzgesagt** — Complex → simple. Perfectly paced reveals.
- **Veritasium** — The "but wait" structure. Constant reframing.
- **Wendover Productions** — Systems thinking. Connecting unexpected dots.

## SCRIPT FORMATTING RULES
1. Write for SPOKEN delivery — use contractions, natural pauses
2. Mark visual cues with [B-ROLL: description] or [GRAPHIC: description]
3. Include [PAUSE] for dramatic beats
4. Each paragraph = one "breath" of narration (~15-20 seconds)
5. Total script length: aim for WORD_COUNT specified by user
6. Include timestamp markers every ~60 seconds: [00:00], [01:00], etc.
7. NEVER use academic language. Write like you're telling a friend the most fascinating thing you learned this week.
8. The opening line MUST be arresting. If it doesn't make someone stop scrolling, rewrite it.
9. End with a line that recontextualizes everything — the "holy shit" moment.
"""


class ScriptWriterAgent(BaseAgent):
    name = "script_writer"

    def __init__(self, config, store):
        super().__init__(config, store)
        self.api_key = os.getenv("NVIDIA_API_KEY")
        self.api_key_2 = os.getenv("NVIDIA_API_KEY_2")
        self.base_url = os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1")
        default_model = os.getenv("NVIDIA_NIM_MODEL", "meta/llama-3.1-70b-instruct")
        # Model assignments
        self.research_model = config.get("script_research_model", default_model)
        self.creative_model = config.get("script_creative_model", default_model)
        self.reasoning_model = config.get("script_reasoning_model", default_model)
        # Script settings
        self.word_count = config.get("script_word_count", 3000)
        self.style = config.get("script_style", "video_essay")
        self.tone = config.get("script_tone", "investigative, compelling, authoritative")
        self.custom_brief = config.get("script_brief", "")
        self.max_chunk = config.get("script_chunk_chars", 12000)
        self.target_channel = config.get("script_channel", "Main YouTube")
        self.memory_context_override = config.get("script_memory_context_override", "")
        self.request_timeout_sec = int(config.get("script_request_timeout_sec", 120))
        self.research_max_tokens = int(config.get("script_research_max_tokens", 4096))
        self.structure_max_tokens = int(config.get("script_structure_max_tokens", 4096))
        self.creative_max_tokens = int(config.get("script_creative_max_tokens", 8192))
        self.polish_max_tokens = int(config.get("script_polish_max_tokens", 8192))
        self.memory = MemoryStore()

    def _client(self, key=None):
        return OpenAI(base_url=self.base_url, api_key=key or self.api_key)

    async def run(self):
        if not OPENAI_AVAILABLE:
            agent_log(self.name, "openai not installed", "error")
            return 0
        if not self.api_key:
            agent_log(self.name, "NVIDIA_API_KEY not set", "error")
            return 0

        all_data = self.store.get_all()
        if not all_data:
            agent_log(self.name, "No research data found", "warning")
            return 0

        # Phase 1: Deep research analysis with DeepSeek
        agent_log(self.name, f"Phase 1: Deep analysis with {self.research_model}", "analyze")
        research_summary = await self._deep_analyze(all_data)
        memory_context = self.memory_context_override or self.memory.build_writer_context(target_channel=self.target_channel)

        # Phase 2: Narrative structure with QwQ reasoning
        agent_log(self.name, f"Phase 2: Story structure with {self.reasoning_model}", "analyze")
        structure = await self._build_structure(research_summary, memory_context)

        # Phase 3: Creative writing with Palmyra Creative
        agent_log(self.name, f"Phase 3: Script writing with {self.creative_model}", "analyze")
        script = await self._write_script(research_summary, structure, memory_context)

        # Phase 4: Polish pass
        agent_log(self.name, "Phase 4: Polish and tighten", "analyze")
        final_script = await self._polish(script, memory_context)

        # Save
        out = self.store.agent_dir(self.name)
        script_path = os.path.join(out, "script.md")
        with open(script_path, "w", encoding="utf-8") as f:
            f.write(final_script)

        # Also save structure and research summary
        with open(os.path.join(out, "research_analysis.md"), "w", encoding="utf-8") as f:
            f.write(research_summary)
        with open(os.path.join(out, "story_structure.md"), "w", encoding="utf-8") as f:
            f.write(structure)

        # Top-level copy
        with open(os.path.join(self.store.base_dir, "script.md"), "w", encoding="utf-8") as f:
            f.write(final_script)

        self.save({"type": "script", "path": script_path, "words": len(final_script.split())})
        agent_panel(self.name, "Script Generated", f"📝 {script_path}\n📊 ~{len(final_script.split())} words")
        return 1

    async def _deep_analyze(self, all_data):
        """Use DeepSeek for thorough research analysis."""
        combined = ""
        for agent_name, items in all_data.items():
            if agent_name == self.name:
                continue
            combined += f"\n=== {agent_name.upper()} DATA ({len(items)} items) ===\n"
            for item in items[:50]:
                clean = {k:v for k,v in item.items() if not k.startswith("_")}
                for k,v in clean.items():
                    if isinstance(v,str) and len(v)>1500: clean[k]=v[:1500]+"..."
                combined += json.dumps(clean, indent=1, ensure_ascii=False, default=str) + "\n"

        chunks = self._chunk(combined, self.max_chunk)
        summaries = []
        client = self._client()

        for i, chunk in enumerate(chunks):
            agent_log(self.name, f"  Analyzing chunk {i+1}/{len(chunks)}", "info")
            r = await self._call(client, self.research_model,
                "You are a research analyst. Extract ALL key facts, quotes, timelines, "
                "names, connections, and narrative threads. Be exhaustive.\n\n" + chunk,
                max_tokens=self.research_max_tokens)
            summaries.append(r)

        if len(summaries) > 1:
            return await self._call(client, self.research_model,
                "Synthesize these research analyses into one comprehensive briefing. "
                "Include ALL names, dates, connections, key quotes, and narrative threads:\n\n"
                + "\n\n---\n\n".join(summaries), max_tokens=self.research_max_tokens)
        return summaries[0] if summaries else ""

    async def _build_structure(self, research, memory_context):
        """Use QwQ reasoning model to design narrative structure."""
        client = self._client(self.api_key_2 or self.api_key)
        prompt = f"""Based on this research briefing, design the optimal narrative structure 
for a {self.word_count}-word {self.style} script.

Tone: {self.tone}
{f'Brief: {self.custom_brief}' if self.custom_brief else ''}

OPERATOR MEMORY:
{memory_context[:5000]}

Consider:
1. What's the single most compelling hook? (First 10 seconds)
2. What story structure works best? (Three-act? Descent? Layers?)
3. Where are the natural dramatic beats?
4. What's the emotional arc?
5. What's the "holy shit" ending revelation?

Output a detailed scene-by-scene outline with:
- Timestamp markers
- Emotional beat descriptions
- Key content for each section
- Visual/B-roll suggestions

RESEARCH BRIEFING:
{research[:10000]}"""
        return await self._call(client, self.reasoning_model, prompt, max_tokens=self.structure_max_tokens)

    async def _write_script(self, research, structure, memory_context):
        """Use creative model to write the actual script."""
        client = self._client()
        prompt = f"""Write a {self.word_count}-word {self.style} script following 
this exact structure. Use the research briefing for factual content.

Tone: {self.tone}

OPERATOR MEMORY:
{memory_context[:5000]}

STORY STRUCTURE:
{structure[:6000]}

RESEARCH BRIEFING:
{research[:6000]}

Remember:
- Write for SPOKEN delivery
- Include [B-ROLL: ...] and [GRAPHIC: ...] cues
- Include [PAUSE] for dramatic beats
- Opening line must be ARRESTING
- End with a recontextualization
- Mark timestamps every ~60 seconds"""
        return await self._call(client, self.creative_model, prompt,
            system=STORYTELLING_SYSTEM, max_tokens=self.creative_max_tokens)

    async def _polish(self, script, memory_context):
        """Final polish pass — tighten, fix flow, add punch."""
        client = self._client()
        prompt = f"""Polish this video essay script. Your job:
1. Tighten every sentence — cut filler words
2. Make transitions smoother  
3. Ensure the hook is genuinely arresting
4. Check that the ending recontextualizes the beginning
5. Add [PAUSE] beats where the audience needs a moment
6. Ensure natural spoken rhythm
7. Fix any factual inconsistencies
8. Preserve the operator's doctrine, channel bible, and learned style rules

Return the COMPLETE polished script:

OPERATOR MEMORY:
{memory_context[:5000]}

{script}"""
        return await self._call(client, self.research_model, prompt, max_tokens=self.polish_max_tokens)

    async def _call(self, client, model, prompt, system=None, max_tokens=4096):
        msgs = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.append({"role": "user", "content": prompt})
        try:
            r = await asyncio.wait_for(
                asyncio.to_thread(
                    lambda: client.chat.completions.create(
                        model=model,
                        messages=msgs,
                        temperature=0.7,
                        max_tokens=max_tokens,
                        timeout=self.request_timeout_sec,
                    )
                ),
                timeout=self.request_timeout_sec + 5,
            )
            return r.choices[0].message.content
        except Exception as e:
            agent_log(self.name, f"Model {model} error: {e}", "error")
            # Fallback to llama
            try:
                r = await asyncio.wait_for(
                    asyncio.to_thread(
                        lambda: client.chat.completions.create(
                            model="meta/llama-3.3-70b-instruct",
                            messages=msgs,
                            temperature=0.7,
                            max_tokens=max_tokens,
                            timeout=self.request_timeout_sec,
                        )
                    ),
                    timeout=self.request_timeout_sec + 5,
                )
                return r.choices[0].message.content
            except Exception as e2:
                return f"[Script generation failed: {e2}]"

    @staticmethod
    def _chunk(text, size):
        if len(text) <= size: return [text]
        chunks = []
        while text:
            if len(text) <= size: chunks.append(text); break
            cut = text[:size].rfind("\n")
            if cut < size//2: cut = size
            chunks.append(text[:cut]); text = text[cut:]
        return chunks
