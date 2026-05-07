import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager
from typing import Any, Iterable, Optional


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB_PATH = os.getenv(
    "CLAW_MEMORY_DB_PATH",
    os.path.join(ROOT_DIR, "dashboard", "data", "second_brain.db"),
)
LEGACY_STATE_PATH = os.path.join(ROOT_DIR, "dashboard", "data", "state.json")


def now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def now_clock() -> str:
    return time.strftime("%H:%M:%S")


def default_lanes() -> list[dict[str, Any]]:
    return [
        {"id": "idea_inbox", "title": "Spark Vault"},
        {"id": "research_swarm", "title": "Trend Safari"},
        {"id": "evidence_graph", "title": "Evidence Constellation"},
        {"id": "script_lab", "title": "Writer's Fever Dream"},
        {"id": "visual_lab", "title": "Visual Mischief"},
        {"id": "edit_brain", "title": "Edit Oracle"},
        {"id": "publish_queue", "title": "Launch Theater"},
    ]


def default_agent_roster() -> list[dict[str, Any]]:
    return [
        {
            "id": "lead_orchestrator",
            "name": "Lead Orchestrator",
            "role": "Routes work across research, writing, vision, and edit agents.",
            "status": "online",
        },
        {
            "id": "research_swarm",
            "name": "Research Swarm",
            "role": "Playwright crawlers, source readers, transcript miners, metadata extractors.",
            "status": "standby",
        },
        {
            "id": "creator_intel",
            "name": "Creator Intel",
            "role": "Expands one YouTube link into creator profile, catalog, transcript corpus, title patterns, and repeatable exploit ideas.",
            "status": "standby",
        },
        {
            "id": "writer_room",
            "name": "Writer Room",
            "role": "Angle selection, outline generation, rewrites, title variants, and retention passes.",
            "status": "standby",
        },
        {
            "id": "vision_lab",
            "name": "Vision Lab",
            "role": "Image analysis, screenshot extraction, thumbnail moodboarding, and evidence tagging.",
            "status": "standby",
        },
        {
            "id": "edit_brain",
            "name": "Edit Brain",
            "role": "Manifest planning, render QA, timing fixes, and Remotion patch suggestions.",
            "status": "standby",
        },
    ]


def default_channel_bibles() -> list[dict[str, Any]]:
    return [
        {
            "id": "main_youtube",
            "name": "Main YouTube",
            "thesis": "Turn deep research into curiosity traps with emotional recoil.",
            "voice": "Investigative, nimble, cinematic, and conversational.",
            "status": "active",
            "current_experiment": "Open with consequences before context and hit payoff sooner.",
            "guardrails": [
                "Hook in first 15 seconds",
                "Every serious claim needs an evidence trail",
                "Never drift into lecture mode",
            ],
        }
    ]


def default_learned_rules() -> list[str]:
    return [
        "Preserve operator tone and pacing preferences across all script rewrites.",
        "When a user tightens a hook, propagate that lesson to future openings.",
    ]


def default_snapshot() -> dict[str, Any]:
    return {
        "tasks": [],
        "logs": [
            {
                "id": "boot-log",
                "timestamp": now_clock(),
                "agent": "SYSTEM",
                "message": "Second brain initialized.",
            }
        ],
        "assets": [],
        "current_scene": {
            "title": "No live scene",
            "progress": 0,
            "timestamp": "00:00",
            "preview_url": "",
        },
        "cloud": {
            "azure_status": "Idle",
            "gcp_status": "Active",
            "credits_azure": 1000.0,
            "credits_gcp": 30000,
        },
        "board": {
            "selected_card_id": None,
            "lanes": [{**lane, "cards": []} for lane in default_lanes()],
        },
        "active_brief": {
            "id": "no-brief",
            "title": "No active brief",
            "angle": "Drop an idea in and let the system turn it into a run.",
            "audience": "YouTube",
            "goal": "Build a persistent creative producer brain",
            "target_creators": [],
            "trend_window": "7d",
            "constraints": [],
            "notes": "",
            "sources": [],
        },
        "agent_roster": default_agent_roster(),
        "channel_bibles": default_channel_bibles(),
        "feedback_engine": {
            "recent_edits": [],
            "learned_rules": default_learned_rules(),
        },
        "creator_profiles": [],
        "recent_runs": [],
    }


class MemoryStore:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or DEFAULT_DB_PATH
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._ensure_schema()
        self._seed()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS singleton_docs (
                    key TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS collection_items (
                    collection_name TEXT NOT NULL,
                    item_id TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    sort_order REAL NOT NULL DEFAULT 0,
                    PRIMARY KEY (collection_name, item_id)
                );

                CREATE INDEX IF NOT EXISTS idx_collection_name_sort
                ON collection_items(collection_name, sort_order DESC, updated_at DESC);
                """
            )

    def _seed(self) -> None:
        if self._has_any_data():
            self._ensure_defaults()
            return

        if os.path.exists(LEGACY_STATE_PATH):
            try:
                with open(LEGACY_STATE_PATH, "r", encoding="utf-8") as file:
                    legacy = json.load(file)
                self._import_legacy_state(legacy)
            except Exception:
                self._import_legacy_state(default_snapshot())
        else:
            self._import_legacy_state(default_snapshot())
        self._ensure_defaults()

    def _has_any_data(self) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS count FROM singleton_docs").fetchone()
            return bool(row["count"])

    def _import_legacy_state(self, state: dict[str, Any]) -> None:
        merged = default_snapshot()
        merged.update({k: v for k, v in state.items() if k in merged})

        self.set_singleton("current_scene", merged["current_scene"])
        self.set_singleton("cloud", merged["cloud"])
        self.set_singleton("active_brief", merged["active_brief"])
        self.set_singleton(
            "board_meta",
            {"selected_card_id": (merged.get("board") or {}).get("selected_card_id")},
        )

        for task in merged.get("tasks", []):
            self.upsert_item("tasks", task.get("id") or self.new_id("task"), task)
        for asset in merged.get("assets", []):
            self.upsert_item("assets", asset.get("id") or self.new_id("asset"), asset)
        for log in merged.get("logs", []):
            log_id = log.get("id") or self.new_id("log")
            payload = {"id": log_id, **log}
            self.upsert_item("logs", log_id, payload, sort_order=time.time())

        board = merged.get("board") or {}
        for lane in board.get("lanes", []):
            for index, card in enumerate(lane.get("cards", [])):
                payload = {**card, "stage": card.get("stage") or lane["id"]}
                self.upsert_item(
                    "board_cards",
                    payload.get("id") or self.new_id("card"),
                    payload,
                    sort_order=time.time() - index,
                )

        for index, agent in enumerate(merged.get("agent_roster", [])):
            self.upsert_item("agent_roster", agent["id"], agent, sort_order=100 - index)
        for index, bible in enumerate(merged.get("channel_bibles", [])):
            self.upsert_item("channel_bibles", bible["id"], bible, sort_order=100 - index)

        feedback_engine = merged.get("feedback_engine", {})
        for index, edit in enumerate(feedback_engine.get("recent_edits", [])):
            edit_id = edit.get("id") or self.new_id("feedback")
            self.upsert_item("feedback_events", edit_id, {"id": edit_id, **edit}, sort_order=time.time() - index)
        for index, rule in enumerate(feedback_engine.get("learned_rules", [])):
            rule_id = self.rule_id(rule)
            self.upsert_item(
                "learned_rules",
                rule_id,
                {"id": rule_id, "rule": rule},
                sort_order=100 - index,
            )

    def _ensure_defaults(self) -> None:
        snapshot = default_snapshot()
        if self.get_singleton("current_scene") is None:
            self.set_singleton("current_scene", snapshot["current_scene"])
        if self.get_singleton("cloud") is None:
            self.set_singleton("cloud", snapshot["cloud"])
        if self.get_singleton("active_brief") is None:
            self.set_singleton("active_brief", snapshot["active_brief"])
        if self.get_singleton("board_meta") is None:
            self.set_singleton("board_meta", {"selected_card_id": None})

        if not self.list_collection("agent_roster"):
            for index, agent in enumerate(snapshot["agent_roster"]):
                self.upsert_item("agent_roster", agent["id"], agent, sort_order=100 - index)
        if not self.list_collection("channel_bibles"):
            for index, bible in enumerate(snapshot["channel_bibles"]):
                self.upsert_item("channel_bibles", bible["id"], bible, sort_order=100 - index)
        if not self.list_collection("learned_rules"):
            for index, rule in enumerate(snapshot["feedback_engine"]["learned_rules"]):
                rule_id = self.rule_id(rule)
                self.upsert_item("learned_rules", rule_id, {"id": rule_id, "rule": rule}, sort_order=100 - index)
        if not self.list_collection("logs"):
            for log in snapshot["logs"]:
                self.upsert_item("logs", log["id"], log, sort_order=time.time())

    @staticmethod
    def new_id(prefix: str) -> str:
        return f"{prefix}-{uuid.uuid4().hex[:10]}"

    @staticmethod
    def rule_id(rule: str) -> str:
        safe = "".join(ch.lower() if ch.isalnum() else "-" for ch in rule).strip("-")
        return safe[:80] or MemoryStore.new_id("rule")

    def get_singleton(self, key: str) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload FROM singleton_docs WHERE key = ?",
                (key,),
            ).fetchone()
        if not row:
            return None
        return json.loads(row["payload"])

    def set_singleton(self, key: str, payload: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO singleton_docs(key, payload, updated_at)
                VALUES(?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET payload = excluded.payload, updated_at = excluded.updated_at
                """,
                (key, json.dumps(payload, ensure_ascii=False), now_iso()),
            )

    def list_collection(self, collection_name: str, limit: Optional[int] = None) -> list[dict[str, Any]]:
        query = """
            SELECT payload FROM collection_items
            WHERE collection_name = ?
            ORDER BY sort_order DESC, updated_at DESC
        """
        params: list[Any] = [collection_name]
        if limit is not None:
            query += " LIMIT ?"
            params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [json.loads(row["payload"]) for row in rows]

    def get_item(self, collection_name: str, item_id: str) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT payload FROM collection_items
                WHERE collection_name = ? AND item_id = ?
                """,
                (collection_name, item_id),
            ).fetchone()
        if not row:
            return None
        return json.loads(row["payload"])

    def upsert_item(
        self,
        collection_name: str,
        item_id: str,
        payload: dict[str, Any],
        sort_order: Optional[float] = None,
    ) -> None:
        created_at = payload.get("created_at", now_iso())
        updated_at = now_iso()
        payload = {**payload, "id": payload.get("id", item_id), "updated_at": updated_at}
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO collection_items(collection_name, item_id, payload, created_at, updated_at, sort_order)
                VALUES(?, ?, ?, ?, ?, ?)
                ON CONFLICT(collection_name, item_id) DO UPDATE SET
                    payload = excluded.payload,
                    updated_at = excluded.updated_at,
                    sort_order = excluded.sort_order
                """,
                (
                    collection_name,
                    item_id,
                    json.dumps(payload, ensure_ascii=False),
                    created_at,
                    updated_at,
                    sort_order if sort_order is not None else time.time(),
                ),
            )

    def delete_item(self, collection_name: str, item_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM collection_items WHERE collection_name = ? AND item_id = ?",
                (collection_name, item_id),
            )

    def add_log(self, agent: str, message: str, timestamp: Optional[str] = None) -> None:
        log_id = self.new_id("log")
        self.upsert_item(
            "logs",
            log_id,
            {"id": log_id, "timestamp": timestamp or now_clock(), "agent": agent, "message": message},
            sort_order=time.time(),
        )

    def update_task(self, task: dict[str, Any]) -> None:
        task_id = task.get("id") or self.new_id("task")
        self.upsert_item("tasks", task_id, {**task, "id": task_id})

    def update_scene(self, scene: dict[str, Any]) -> None:
        current = self.get_singleton("current_scene") or {}
        self.set_singleton("current_scene", {**current, **scene})

    def seed_pipeline_card(self, brief: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": brief["id"],
            "title": brief["title"],
            "stage": "idea_inbox",
            "priority": brief.get("priority", "high"),
            "owner": "Lead Orchestrator",
            "status": "Queued for decomposition",
            "progress": 6,
            "summary": brief["angle"],
            "tags": ["youtube", "trend-hunt", "creator-intel", "feedback-aware"],
            "checklist": [
                {"label": "Lock angle", "done": False},
                {"label": "Map creator references", "done": False},
                {"label": "Build evidence spine", "done": False},
                {"label": "Draft opening payload", "done": False},
            ],
            "context": {
                "audience": brief.get("audience", "YouTube"),
                "goal": brief.get("goal", ""),
                "notes": brief.get("notes", ""),
                "target_creators": brief.get("target_creators", []),
                "trend_window": brief.get("trend_window", "7d"),
                "constraints": brief.get("constraints", []),
            },
            "created_at": now_iso(),
        }

    def submit_brief(self, brief: dict[str, Any]) -> dict[str, Any]:
        brief_id = brief.get("id") or self.new_id("run")
        payload = {
            **brief,
            "id": brief_id,
            "created_at": now_iso(),
            "status": "active",
        }
        self.set_singleton("active_brief", payload)
        self.upsert_item("runs", brief_id, payload, sort_order=time.time())
        card = self.seed_pipeline_card(payload)
        self.upsert_item("board_cards", card["id"], card, sort_order=time.time())
        self.add_log("ORCHESTRATOR", f"New brief ingested: {brief.get('title', brief_id)}")
        return payload

    def add_feedback(self, feedback: dict[str, Any]) -> dict[str, Any]:
        event_id = self.new_id("feedback")
        payload = {
            "id": event_id,
            "timestamp": now_clock(),
            "change": feedback["change"],
            "lesson": feedback.get("lesson", ""),
            "channels": feedback.get("channels", []),
            "systems": feedback.get("systems", []),
            "created_at": now_iso(),
        }
        self.upsert_item("feedback_events", event_id, payload, sort_order=time.time())
        lesson = payload.get("lesson", "").strip()
        if lesson:
            rule_id = self.rule_id(lesson)
            if not self.get_item("learned_rules", rule_id):
                self.upsert_item("learned_rules", rule_id, {"id": rule_id, "rule": lesson}, sort_order=time.time())
        self.add_log("FEEDBACK", f"Captured operator lesson for {', '.join(payload['channels'] or ['global'])}")
        return payload

    def upsert_board_card(self, card: dict[str, Any]) -> dict[str, Any]:
        card_id = card.get("id") or self.new_id("card")
        payload = {**card, "id": card_id}
        self.upsert_item("board_cards", card_id, payload, sort_order=time.time())
        self.add_log("BOARD", f"Updated card: {payload.get('title', card_id)}")
        return payload

    def move_board_card(self, card_id: str, to_lane_id: str) -> dict[str, Any]:
        card = self.get_item("board_cards", card_id)
        if not card:
            raise KeyError(card_id)

        target = next((lane for lane in default_lanes() if lane["id"] == to_lane_id), None)
        if not target:
            raise ValueError(to_lane_id)

        payload = {
            **card,
            "stage": to_lane_id,
            "status": f"In {target['title']}",
            "progress": min(100, int(card.get("progress", 0)) + 15),
        }
        self.upsert_item("board_cards", card_id, payload, sort_order=time.time())
        self.set_singleton("board_meta", {"selected_card_id": card_id})
        self.add_log("ORCHESTRATOR", f"Moved '{payload.get('title', card_id)}' to {target['title']}")
        return payload

    def upsert_channel_bible(self, bible: dict[str, Any]) -> dict[str, Any]:
        bible_id = bible.get("id") or self.new_id("channel")
        payload = {
            "id": bible_id,
            "name": bible.get("name", "Untitled Channel"),
            "thesis": bible.get("thesis", ""),
            "voice": bible.get("voice", ""),
            "status": bible.get("status", "active"),
            "current_experiment": bible.get("current_experiment", ""),
            "guardrails": bible.get("guardrails", []),
            "updated_at": now_iso(),
        }
        self.upsert_item("channel_bibles", bible_id, payload, sort_order=time.time())
        self.add_log("CHANNEL", f"Updated channel bible: {payload['name']}")
        return payload

    def upsert_creator_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        creator_id = profile.get("id") or profile.get("creator") or self.new_id("creator")
        payload = {**profile, "id": creator_id}
        self.upsert_item("creator_profiles", creator_id, payload, sort_order=time.time())
        return payload

    def snapshot(self) -> dict[str, Any]:
        snapshot = default_snapshot()
        tasks = self.list_collection("tasks")
        assets = self.list_collection("assets", limit=18)
        logs = list(reversed(self.list_collection("logs", limit=150)))
        current_scene = self.get_singleton("current_scene") or snapshot["current_scene"]
        cloud = self.get_singleton("cloud") or snapshot["cloud"]
        active_brief = self.get_singleton("active_brief") or snapshot["active_brief"]
        board_meta = self.get_singleton("board_meta") or {"selected_card_id": None}
        cards = self.list_collection("board_cards")

        grouped: dict[str, list[dict[str, Any]]] = {lane["id"]: [] for lane in default_lanes()}
        for card in cards:
            stage = card.get("stage", "idea_inbox")
            grouped.setdefault(stage, []).append(card)

        board = {
            "selected_card_id": board_meta.get("selected_card_id"),
            "lanes": [
                {**lane, "cards": grouped.get(lane["id"], [])}
                for lane in default_lanes()
            ],
        }

        learned_rules = [item["rule"] for item in self.list_collection("learned_rules", limit=16)]

        return {
            "tasks": tasks,
            "assets": assets,
            "logs": logs,
            "current_scene": current_scene,
            "cloud": cloud,
            "board": board,
            "active_brief": active_brief,
            "agent_roster": self.list_collection("agent_roster"),
            "channel_bibles": self.list_collection("channel_bibles"),
            "feedback_engine": {
                "recent_edits": self.list_collection("feedback_events", limit=12),
                "learned_rules": learned_rules,
            },
            "creator_profiles": self.list_collection("creator_profiles", limit=12),
            "recent_runs": self.list_collection("runs", limit=8),
        }

    def build_writer_context(self, target_channel: Optional[str] = None) -> str:
        brief = self.get_singleton("active_brief") or {}
        learned_rules = [item["rule"] for item in self.list_collection("learned_rules", limit=12)]
        bibles = self.list_collection("channel_bibles")

        if target_channel:
            matched = [
                bible for bible in bibles
                if target_channel.lower() in bible.get("name", "").lower()
                or target_channel.lower() in bible.get("id", "").lower()
            ]
            if matched:
                bibles = matched

        creators = self.list_collection("creator_profiles", limit=6)
        target_creators = set((brief.get("target_creators") or []))
        if target_creators:
            filtered_creators = []
            for creator in creators:
                creator_name = creator.get("creator", "")
                if any(target.lower() in creator_name.lower() for target in target_creators):
                    filtered_creators.append(creator)
            if filtered_creators:
                creators = filtered_creators

        sections = [
            "## OPERATOR MEMORY",
            f"Active brief title: {brief.get('title', 'None')}",
            f"Active brief angle: {brief.get('angle', 'None')}",
            f"Audience: {brief.get('audience', 'YouTube')}",
            f"Goal: {brief.get('goal', '')}",
            f"Trend window: {brief.get('trend_window', '7d')}",
        ]

        if brief.get("constraints"):
            sections.append("Constraints: " + "; ".join(brief["constraints"]))
        if brief.get("notes"):
            sections.append("Operator notes: " + brief["notes"])

        if bibles:
            sections.append("\n## CHANNEL BIBLES")
            for bible in bibles[:4]:
                guardrails = "; ".join(bible.get("guardrails", []))
                sections.append(
                    f"- {bible.get('name')}: thesis={bible.get('thesis')} | voice={bible.get('voice')} | "
                    f"experiment={bible.get('current_experiment')} | guardrails={guardrails}"
                )

        if learned_rules:
            sections.append("\n## LEARNED RULES")
            sections.extend([f"- {rule}" for rule in learned_rules[:10]])

        if creators:
            sections.append("\n## CREATOR PATTERNS")
            for creator in creators[:4]:
                phrases = creator.get("top_title_phrases", [])[:5]
                hooks = creator.get("sample_hooks", [])[:2]
                sections.append(
                    f"- {creator.get('creator')}: title_phrases={phrases}; avg_title_length={creator.get('avg_title_length')}; "
                    f"question_ratio={creator.get('question_title_ratio')}; hooks={hooks}"
                )

        return "\n".join(sections)
