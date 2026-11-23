"""Sense-aware word translation with Gemini, batched and rate limited, run in a background worker.

Each word is sent with the sentences where it appears in the episode; Gemini groups the sentences
by meaning and returns one short Spanish gloss per sense ("desert": abandonar / desierto)."""

from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass, field

import httpx

from .store import Store

log = logging.getLogger(__name__)

API_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MAX_WORDS_PER_BATCH = 40
MAX_SENTENCES_PER_BATCH = 160
MAX_SENTENCES_PER_WORD = 15

PROMPT = """You are helping a native Spanish speaker (Argentina) learn English vocabulary from movie subtitles.
For each item you get an English word (or phrasal verb / hyphenated compound) and the numbered subtitle
sentences of one movie where it appears.
Group the sentences by the MEANING the word has in them and give a Spanish translation for each meaning.
Rules:
- Only split into different senses when the meaning really differs (e.g. "desert" = abandonar vs desierto,
  "bank" = banco vs orilla). Different tenses, plurals or tones of the same meaning are ONE sense.
- Most words have a single sense in a movie: then return one sense containing all sentence numbers.
- Every sentence number must appear in exactly one sense.
- Translation: short gloss of 1-4 words in the base form (verbs in infinitive, nouns in singular),
  lowercase unless proper noun. For phrasal verbs and compounds translate the whole unit.
  If it is slang or an idiom in that sentence, give that meaning.
- "type" is the part of speech of the word in that sense: noun, verb, adj, adv, phrasal, compound or other.

Items:
{items}"""

SCHEMA = {
    "type": "object",
    "properties": {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "senses": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "translation": {"type": "string"},
                                "type": {"type": "string"},
                                "sentences": {"type": "array", "items": {"type": "integer"}},
                            },
                            "required": ["translation", "type", "sentences"],
                        },
                    },
                },
                "required": ["id", "senses"],
            },
        }
    },
    "required": ["results"],
}

TYPE_TO_POS = {"noun": "NOUN", "verb": "VERB", "adj": "ADJ", "adv": "ADV",
               "phrasal": "PHRASAL", "compound": "COMPOUND"}


@dataclass(frozen=True)
class Job:
    episode_id: int
    key: str
    pos: str
    sentences: tuple[tuple[int, str], ...] = field(hash=False)  # (cue index, text)


class RateLimiter:
    def __init__(self, per_minute: int):
        self.interval = 60.0 / per_minute
        self._next = 0.0

    def wait(self) -> None:
        now = time.monotonic()
        if now < self._next:
            time.sleep(self._next - now)
        self._next = max(now, self._next) + self.interval


def to_senses(job: Job, raw_senses: list[dict]) -> list[dict]:
    """Map Gemini's per-sentence grouping back to cue indices. Sentences it skipped go to the biggest sense."""
    senses = []
    seen: set[int] = set()
    for s in raw_senses:
        tr = (s.get("translation") or "").strip()
        if not tr:
            continue
        cues = []
        for n in s.get("sentences") or []:
            if isinstance(n, int) and 0 <= n < len(job.sentences) and n not in seen:
                seen.add(n)
                cues.append(job.sentences[n][0])
        pos = TYPE_TO_POS.get((s.get("type") or "").lower(), job.pos)
        senses.append({"t": tr, "pos": pos, "cues": sorted(cues)})
    if not senses:
        return []
    # merge senses that ended up with the same translation
    merged: dict[str, dict] = {}
    for s in senses:
        if s["t"].lower() in merged:
            merged[s["t"].lower()]["cues"] = sorted(merged[s["t"].lower()]["cues"] + s["cues"])
        else:
            merged[s["t"].lower()] = s
    senses = sorted(merged.values(), key=lambda s: -len(s["cues"]))
    missing = [job.sentences[n][0] for n in range(len(job.sentences)) if n not in seen]
    senses[0]["cues"] = sorted(senses[0]["cues"] + missing)
    return senses


class Translator:
    def __init__(self, store: Store, api_key: str, model: str, rpm: int = 14):
        self.store = store
        self.api_key = api_key
        self.model = model
        self.limiter = RateLimiter(rpm)
        self.client = httpx.Client(timeout=90)
        self._pending: dict[tuple[int, str], Job] = {}
        self._cond = threading.Condition()
        self.last_error: str | None = None
        if api_key:
            threading.Thread(target=self._run, daemon=True, name="translator").start()

    @property
    def enabled(self) -> bool:
        return bool(self.api_key)

    @property
    def pending(self) -> int:
        return len(self._pending)

    def enqueue(self, jobs: list[Job]) -> None:
        if not self.enabled:
            return
        with self._cond:
            for j in jobs:
                self._pending.setdefault((j.episode_id, j.key), j)
            self._cond.notify()

    def _next_batch(self) -> list[Job]:
        batch, n_sent = [], 0
        for j in self._pending.values():
            if batch and (len(batch) >= MAX_WORDS_PER_BATCH or n_sent + len(j.sentences) > MAX_SENTENCES_PER_BATCH):
                break
            batch.append(j)
            n_sent += len(j.sentences)
        return batch

    def _run(self) -> None:
        while True:
            with self._cond:
                while not self._pending:
                    self._cond.wait()
                batch = self._next_batch()
            try:
                self._translate(batch)
                self.last_error = None
            except Exception as exc:  # keep the worker alive; retry later
                self.last_error = str(exc)
                log.warning("Gemini batch failed: %s", exc)
                time.sleep(20)
                continue
            with self._cond:
                for j in batch:
                    self._pending.pop((j.episode_id, j.key), None)

    def _translate(self, batch: list[Job]) -> None:
        items = "\n".join(
            json.dumps({"id": i, "word": j.key,
                        # the tagger's guess would bias the per-sense part of speech; only pass the sure ones
                        **({"kind": j.pos.lower()} if j.pos in ("PHRASAL", "COMPOUND") else {}),
                        "sentences": {n: text for n, (_, text) in enumerate(j.sentences)}}, ensure_ascii=False)
            for i, j in enumerate(batch)
        )
        body = {
            "contents": [{"role": "user", "parts": [{"text": PROMPT.format(items=items)}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
                "responseJsonSchema": SCHEMA,
            },
        }
        self.limiter.wait()
        resp = self.client.post(
            API_URL.format(model=self.model), json=body, headers={"x-goog-api-key": self.api_key}
        )
        if resp.status_code == 429:
            raise RuntimeError("rate limited (429)")
        resp.raise_for_status()
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
        done = 0
        for r in json.loads(text)["results"]:
            idx = r.get("id")
            if not (isinstance(idx, int) and 0 <= idx < len(batch)):
                continue
            job = batch[idx]
            senses = to_senses(job, r.get("senses") or [])
            if senses:
                self.store.save_senses(job.episode_id, job.key, senses, self.model)
                done += 1
        if done < len(batch):
            log.info("Gemini omitted %d of %d items; they stay without translation", len(batch) - done, len(batch))
