"""
Analyst Agent — powered by NVIDIA NIM
Reads all other agents' results and synthesizes a research report.
Uses the OpenAI-compatible NVIDIA NIM API endpoint.
"""
import asyncio, os, json
from agents.base_agent import BaseAgent
from utils.logger import agent_log, agent_panel

try:
    from openai import OpenAI
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False


class AnalystAgent(BaseAgent):
    name = "analyst"

    def __init__(self, config, store):
        super().__init__(config, store)
        self.model = os.getenv("NVIDIA_NIM_MODEL", "meta/llama-3.1-70b-instruct")
        self.base_url = os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1")
        self.api_key = os.getenv("NVIDIA_API_KEY", "")
        self.max_chunk_chars = config.get("analyst_chunk_chars", 12000)
        self.custom_prompt = config.get("analyst_prompt", "")

    def _get_client(self):
        return OpenAI(base_url=self.base_url, api_key=self.api_key)

    async def run(self):
        if not OPENAI_AVAILABLE:
            agent_log(self.name, "openai package not installed. pip install openai", "error")
            return 0
        if not self.api_key:
            agent_log(self.name, "NVIDIA_API_KEY not set in .env", "error")
            return 0

        client = self._get_client()
        all_data = self.store.get_all()

        if not all_data:
            agent_log(self.name, "No data from other agents yet", "warning")
            return 0

        # Build source summaries per agent
        agent_log(self.name, f"Analyzing data from {len(all_data)} agents", "analyze")
        source_texts = {}
        for agent_name, items in all_data.items():
            if agent_name == self.name:
                continue
            text = self._format_agent_data(agent_name, items)
            source_texts[agent_name] = text
            agent_log(self.name, f"  {agent_name}: {len(items)} items, {len(text):,} chars", "info")

        # Chunk and summarize each agent's data
        agent_summaries = {}
        for agent_name, text in source_texts.items():
            agent_log(self.name, f"Summarizing {agent_name} data...", "analyze")
            summary = await self._summarize_source(client, agent_name, text)
            agent_summaries[agent_name] = summary

        # Final synthesis
        agent_log(self.name, "Generating final research report...", "analyze")
        report = await self._generate_report(client, agent_summaries)

        # Save report
        out_dir = self.store.agent_dir(self.name)
        report_path = os.path.join(out_dir, "report.md")
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report)

        # Also save to top-level
        top_report = os.path.join(self.store.base_dir, "report.md")
        with open(top_report, "w", encoding="utf-8") as f:
            f.write(report)

        self.save({"type": "report", "path": report_path, "length": len(report)})
        agent_panel(self.name, "Research Report Generated", f"📄 {report_path}\n📊 {len(report):,} characters")
        return 1

    def _format_agent_data(self, agent_name, items):
        lines = [f"=== DATA FROM {agent_name.upper()} ({len(items)} items) ===\n"]
        for i, item in enumerate(items[:100]):  # Cap at 100 items
            item_copy = {k: v for k, v in item.items() if not k.startswith("_")}
            # Truncate long fields
            for k, v in item_copy.items():
                if isinstance(v, str) and len(v) > 2000:
                    item_copy[k] = v[:2000] + "..."
            lines.append(f"--- Item {i+1} ---")
            lines.append(json.dumps(item_copy, indent=1, ensure_ascii=False, default=str))
            lines.append("")
        return "\n".join(lines)

    async def _summarize_source(self, client, agent_name, text):
        chunks = self._chunk_text(text, self.max_chunk_chars)
        if len(chunks) == 1:
            return await self._call_nim(client,
                f"Summarize this {agent_name} research data about '{self.topic}'. "
                f"Extract key findings, themes, and notable quotes/data points.\n\n{chunks[0]}")

        summaries = []
        for i, chunk in enumerate(chunks):
            agent_log(self.name, f"  {agent_name} chunk {i+1}/{len(chunks)}", "info")
            s = await self._call_nim(client,
                f"Summarize chunk {i+1}/{len(chunks)} of {agent_name} research data about '{self.topic}'.\n\n{chunk}")
            summaries.append(s)

        combined = "\n\n".join(summaries)
        return await self._call_nim(client,
            f"Combine these partial summaries of {agent_name} data into one coherent summary:\n\n{combined}")

    async def _generate_report(self, client, agent_summaries):
        summaries_text = ""
        for name, summary in agent_summaries.items():
            summaries_text += f"\n## {name.upper()} Agent Findings\n{summary}\n"

        custom = self.custom_prompt or ""
        prompt = f"""You are a senior research analyst. Based on data collected by multiple research agents 
about the topic "{self.topic}", write a comprehensive research report in Markdown.

{custom}

Include these sections:
1. **Executive Summary** — Key takeaways in 3-5 bullet points
2. **Detailed Findings** — Organized by theme, not by source
3. **Key Quotes & Data Points** — Notable excerpts from the sources
4. **Sentiment & Trends** — What people are saying and how sentiment trends
5. **Gaps & Recommendations** — What's missing, what to investigate next
6. **Sources** — List of sources with URLs where available

Agent summaries:
{summaries_text}"""

        return await self._call_nim(client, prompt)

    async def _call_nim(self, client, prompt):
        try:
            resp = await asyncio.to_thread(
                lambda: client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": "You are a thorough research analyst."},
                        {"role": "user", "content": prompt},
                    ],
                    temperature=0.3,
                    max_tokens=4096,
                )
            )
            return resp.choices[0].message.content
        except Exception as e:
            agent_log(self.name, f"NIM API error: {e}", "error")
            return f"[Analysis failed: {e}]"

    @staticmethod
    def _chunk_text(text, max_chars):
        if len(text) <= max_chars:
            return [text]
        chunks = []
        while text:
            if len(text) <= max_chars:
                chunks.append(text)
                break
            cut = text[:max_chars].rfind("\n")
            if cut < max_chars // 2:
                cut = max_chars
            chunks.append(text[:cut])
            text = text[cut:]
        return chunks
