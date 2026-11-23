"""SQLite persistence: word statuses (known / ignored), translation cache and analyzed episodes."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS word_status (
    key TEXT PRIMARY KEY,
    status TEXT NOT NULL CHECK (status IN ('known', 'ignored')),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS translation (
    key TEXT NOT NULL,
    pos TEXT NOT NULL,
    translation TEXT NOT NULL,
    context TEXT,
    model TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (key, pos)
);
CREATE TABLE IF NOT EXISTS word_sense (
    episode_id INTEGER NOT NULL,
    key TEXT NOT NULL,
    senses TEXT NOT NULL,  -- JSON [{"t": translation, "pos": POS, "cues": [cue indices]}], biggest first
    model TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (episode_id, key)
);
CREATE TABLE IF NOT EXISTS episode (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    sha1 TEXT NOT NULL UNIQUE,
    analysis TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript(SCHEMA)
            cols = {r[1] for r in self._db.execute("PRAGMA table_info(episode)")}
            if "source" not in cols:  # migration: keep the raw subtitles so they can be re-analyzed
                self._db.execute("ALTER TABLE episode ADD COLUMN source TEXT")
                self._db.commit()

    def _q(self, sql: str, params=()) -> list[sqlite3.Row]:
        with self._lock:
            cur = self._db.execute(sql, params)
            rows = cur.fetchall()
            self._db.commit()
            return rows

    # word status
    def statuses(self) -> dict[str, str]:
        return {r["key"]: r["status"] for r in self._q("SELECT key, status FROM word_status")}

    def set_status(self, key: str, status: str | None) -> None:
        if status is None:
            self._q("DELETE FROM word_status WHERE key = ?", (key,))
        else:
            self._q(
                "INSERT INTO word_status (key, status) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET status = excluded.status, updated_at = CURRENT_TIMESTAMP",
                (key, status),
            )

    def list_status(self) -> list[dict]:
        rows = self._q("SELECT key, status, updated_at FROM word_status ORDER BY updated_at DESC")
        return [dict(r) for r in rows]

    # translations
    def translations(self, pairs: list[tuple[str, str]]) -> dict[str, str]:
        out: dict[str, str] = {}
        wanted = set(pairs)
        keys = sorted({k for k, _ in wanted})
        for i in range(0, len(keys), 500):
            chunk = keys[i:i + 500]
            sql = f"SELECT key, pos, translation FROM translation WHERE key IN ({','.join('?' * len(chunk))})"
            for r in self._q(sql, chunk):
                if (r["key"], r["pos"]) in wanted:
                    out[r["key"]] = r["translation"]
        return out

    def cached_translation(self, key: str, pos: str) -> tuple[str, str] | None:
        rows = self._q("SELECT translation, context FROM translation WHERE key = ? AND pos = ?", (key, pos))
        return (rows[0]["translation"], rows[0]["context"]) if rows else None

    def save_senses(self, episode_id: int, key: str, senses: list[dict], model: str) -> None:
        self._q("INSERT OR REPLACE INTO word_sense (episode_id, key, senses, model) VALUES (?, ?, ?, ?)",
                (episode_id, key, json.dumps(senses, ensure_ascii=False), model))

    def senses(self, episode_id: int) -> dict[str, list[dict]]:
        rows = self._q("SELECT key, senses FROM word_sense WHERE episode_id = ?", (episode_id,))
        return {r["key"]: json.loads(r["senses"]) for r in rows}

    def save_translation(self, key: str, pos: str, translation: str, context: str, model: str) -> None:
        self._q(
            "INSERT OR REPLACE INTO translation (key, pos, translation, context, model) VALUES (?, ?, ?, ?, ?)",
            (key, pos, translation, context, model),
        )

    # episodes
    def episode_by_sha(self, sha1: str) -> int | None:
        rows = self._q("SELECT id FROM episode WHERE sha1 = ?", (sha1,))
        return rows[0]["id"] if rows else None

    def add_episode(self, name: str, sha1: str, analysis: dict, source: str) -> int:
        with self._lock:
            cur = self._db.execute(
                "INSERT INTO episode (name, sha1, analysis, source) VALUES (?, ?, ?, ?)",
                (name, sha1, json.dumps(analysis), source),
            )
            self._db.commit()
            return cur.lastrowid

    def update_episode(self, episode_id: int, analysis: dict, source: str | None = None) -> None:
        self._q("UPDATE episode SET analysis = ?, source = COALESCE(?, source) WHERE id = ?",
                (json.dumps(analysis), source, episode_id))

    def episode_source(self, episode_id: int) -> str | None:
        rows = self._q("SELECT source FROM episode WHERE id = ?", (episode_id,))
        return rows[0]["source"] if rows else None

    def episodes(self) -> list[dict]:
        return [dict(r) for r in self._q("SELECT id, name, created_at FROM episode ORDER BY id DESC")]

    def episode(self, episode_id: int) -> dict | None:
        rows = self._q("SELECT id, name, analysis FROM episode WHERE id = ?", (episode_id,))
        if not rows:
            return None
        return {"id": rows[0]["id"], "name": rows[0]["name"], **json.loads(rows[0]["analysis"])}

    def delete_episode(self, episode_id: int) -> None:
        self._q("DELETE FROM episode WHERE id = ?", (episode_id,))
        self._q("DELETE FROM word_sense WHERE episode_id = ?", (episode_id,))
