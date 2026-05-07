from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


@dataclass
class AssetRef:
    file_id: str
    file_unique_id: str
    kind: str
    caption: str


class StateStore:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self) -> None:
        self.conn.executescript(
            """
            create table if not exists chat_state (
              chat_id integer primary key,
              state_json text not null default '{}',
              updated_at text not null default current_timestamp
            );

            create table if not exists messages (
              id integer primary key autoincrement,
              chat_id integer not null,
              role text not null,
              text text not null,
              meta_json text not null default '{}',
              created_at text not null default current_timestamp
            );

            create table if not exists assets (
              id integer primary key autoincrement,
              chat_id integer not null,
              file_id text not null,
              file_unique_id text not null,
              kind text not null,
              caption text not null default '',
              created_at text not null default current_timestamp
            );

            create table if not exists jobs (
              id integer primary key autoincrement,
              chat_id integer not null,
              kind text not null,
              prompt text not null,
              status text not null,
              remote_job_id text,
              params_json text not null default '{}',
              result_json text not null default '{}',
              created_at text not null default current_timestamp
            );
            """
        )
        self.conn.commit()

    def get_state(self, chat_id: int) -> Dict[str, Any]:
        row = self.conn.execute(
            "select state_json from chat_state where chat_id = ?",
            (chat_id,),
        ).fetchone()
        if not row:
            return {
                "defaults": {
                    "aspect_ratio": "1:1",
                    "variations": 1,
                    "duration_seconds": 5,
                    "engine": "auto",
                },
                "preferences": [],
                "last_prompt": "",
                "last_asset": None,
                "last_kind": "",
            }
        return json.loads(row["state_json"])

    def save_state(self, chat_id: int, state: Dict[str, Any]) -> None:
        payload = json.dumps(state)
        self.conn.execute(
            """
            insert into chat_state (chat_id, state_json, updated_at)
            values (?, ?, current_timestamp)
            on conflict(chat_id) do update set state_json = excluded.state_json, updated_at = current_timestamp
            """,
            (chat_id, payload),
        )
        self.conn.commit()

    def add_message(self, chat_id: int, role: str, text: str, meta: Optional[Dict[str, Any]] = None) -> None:
        self.conn.execute(
            "insert into messages (chat_id, role, text, meta_json) values (?, ?, ?, ?)",
            (chat_id, role, text, json.dumps(meta or {})),
        )
        self.conn.commit()

    def recent_messages(self, chat_id: int, limit: int = 12) -> List[Dict[str, Any]]:
        rows = self.conn.execute(
            """
            select role, text, meta_json, created_at
            from messages
            where chat_id = ?
            order by id desc
            limit ?
            """,
            (chat_id, limit),
        ).fetchall()
        return [
            {
                "role": row["role"],
                "text": row["text"],
                "meta": json.loads(row["meta_json"]),
                "created_at": row["created_at"],
            }
            for row in reversed(rows)
        ]

    def add_asset(self, chat_id: int, asset: AssetRef) -> None:
        self.conn.execute(
            """
            insert into assets (chat_id, file_id, file_unique_id, kind, caption)
            values (?, ?, ?, ?, ?)
            """,
            (chat_id, asset.file_id, asset.file_unique_id, asset.kind, asset.caption),
        )
        state = self.get_state(chat_id)
        state["last_asset"] = {
            "file_id": asset.file_id,
            "file_unique_id": asset.file_unique_id,
            "kind": asset.kind,
            "caption": asset.caption,
        }
        self.save_state(chat_id, state)
        self.conn.commit()

    def add_job(
        self,
        chat_id: int,
        kind: str,
        prompt: str,
        status: str,
        params: Dict[str, Any],
        remote_job_id: Optional[str] = None,
        result: Optional[Dict[str, Any]] = None,
    ) -> int:
        cursor = self.conn.execute(
            """
            insert into jobs (chat_id, kind, prompt, status, remote_job_id, params_json, result_json)
            values (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                chat_id,
                kind,
                prompt,
                status,
                remote_job_id,
                json.dumps(params),
                json.dumps(result or {}),
            ),
        )
        self.conn.commit()
        return int(cursor.lastrowid)

    def update_job(self, job_id: int, status: str, result: Optional[Dict[str, Any]] = None) -> None:
        self.conn.execute(
            "update jobs set status = ?, result_json = ? where id = ?",
            (status, json.dumps(result or {}), job_id),
        )
        self.conn.commit()

    def reset_chat(self, chat_id: int) -> None:
        self.conn.execute("delete from chat_state where chat_id = ?", (chat_id,))
        self.conn.execute("delete from messages where chat_id = ?", (chat_id,))
        self.conn.execute("delete from assets where chat_id = ?", (chat_id,))
        self.conn.execute("delete from jobs where chat_id = ?", (chat_id,))
        self.conn.commit()
