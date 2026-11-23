from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import nlp, players, subtitles
from .config import Config
from .store import Store
from .translate import MAX_SENTENCES_PER_WORD, Job, Translator

STATIC = Path(__file__).parent / "static"
# words easier than this are never sent to Gemini up front (they can still be requested on demand)
PREFETCH_MAX_ZIPF = 5.0


class TranslateRequest(BaseModel):
    keys: list[str]


class StatusRequest(BaseModel):
    key: str
    status: Literal["known", "ignored"] | None


def create_app(cfg: Config | None = None) -> FastAPI:
    cfg = cfg or Config.from_env()
    store = Store(cfg.data_dir / "subvocab.db")
    translator = Translator(store, cfg.gemini_api_key, cfg.gemini_model, cfg.gemini_rpm)
    app = FastAPI(title="Subtitle Vocabulary Assistant")

    def analyze(text: str) -> dict:
        cues = subtitles.parse(text)
        if not cues:
            raise HTTPException(400, "no se encontraron subtítulos en el archivo (¿es .srt o .vtt?)")
        return nlp.analyze(cues)

    def get_episode(episode_id: int) -> dict:
        ep = store.episode(episode_id)
        if ep is None:
            raise HTTPException(404, "episodio no encontrado")
        if ep.get("version") != nlp.ANALYSIS_VERSION:
            source = store.episode_source(episode_id)
            if source:  # stale analysis: redo it with the current extraction rules
                store.update_episode(episode_id, analyze(source))
                ep = store.episode(episode_id)
        return ep

    def sentence(cues: list[dict], i: int) -> str:
        text = cues[i]["text"]
        # short fragments ("...shall appear") get the previous line as context
        if len(text) < 40 and i > 0 and cues[i]["start"] - cues[i - 1]["end"] < 3:
            text = f"{cues[i - 1]['text']} {text}"
        return text

    def enqueue(ep: dict, keys: list[str] | None = None) -> None:
        words, cues = ep["words"], ep["cues"]
        statuses = store.statuses()
        if keys is None:
            keys = [k for k, w in words.items()
                    if w["zipf"] < PREFETCH_MAX_ZIPF or w["pos"] in ("PHRASAL", "COMPOUND")]
        have = store.senses(ep["id"])
        jobs = []
        for k in keys:
            if k not in words or k in statuses or k in have:
                continue
            w = words[k]
            occ = w["cues"]
            if len(occ) > MAX_SENTENCES_PER_WORD:  # spread the sample over the whole movie
                step = len(occ) / MAX_SENTENCES_PER_WORD
                occ = [occ[int(n * step)] for n in range(MAX_SENTENCES_PER_WORD)]
            sentences = tuple((i, sentence(cues, i)) for i in occ)
            cached = store.cached_translation(k, w["pos"])
            if len(sentences) == 1 and cached and cached[1] == cues[occ[0]]["text"]:
                # translated before with this exact line as context: no need to ask again
                store.save_senses(ep["id"], k, [{"t": cached[0], "pos": w["pos"], "cues": occ}], "cache")
                continue
            jobs.append(Job(ep["id"], k, w["pos"], sentences))
        translator.enqueue(jobs)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/config")
    def config():
        return {"translation": translator.enabled, "model": cfg.gemini_model,
                "vlc_port": cfg.vlc_port, "mpv_socket": cfg.mpv_socket}

    @app.get("/api/episodes")
    def episodes():
        return store.episodes()

    @app.post("/api/episodes")
    async def upload(file: UploadFile):
        data = await file.read()
        sha1 = hashlib.sha1(data).hexdigest()
        text = subtitles.decode(data)
        existing = store.episode_by_sha(sha1)
        if existing is not None:
            if store.episode_source(existing) is None:  # stored before sources were kept
                store.update_episode(existing, analyze(text), text)
            ep = get_episode(existing)
        else:
            name = Path(file.filename or "subtitulos").stem
            ep = get_episode(store.add_episode(name, sha1, analyze(text), text))
        enqueue(ep)
        return {"id": ep["id"], "name": ep["name"]}

    @app.delete("/api/episodes/{episode_id}")
    def delete_episode(episode_id: int):
        store.delete_episode(episode_id)
        return {"ok": True}

    @app.get("/api/episodes/{episode_id}")
    def episode(episode_id: int):
        ep = get_episode(episode_id)
        enqueue(ep)  # resumes translations interrupted by a restart
        words = ep["words"]
        statuses = store.statuses()
        ep["statuses"] = {k: s for k, s in statuses.items() if k in words}
        ep["senses"] = store.senses(episode_id)
        return ep

    @app.get("/api/episodes/{episode_id}/translations")
    def translations(episode_id: int):
        return {"senses": store.senses(episode_id), "pending": translator.pending, "error": translator.last_error}

    @app.post("/api/episodes/{episode_id}/translate")
    def translate(episode_id: int, req: TranslateRequest):
        enqueue(get_episode(episode_id), req.keys)
        return {"pending": translator.pending}

    @app.post("/api/words/status")
    def set_status(req: StatusRequest):
        store.set_status(req.key, req.status)
        return {"ok": True}

    @app.get("/api/words")
    def words():
        return store.list_status()

    @app.get("/api/player/{source}")
    def player(source: Literal["vlc", "mpv"]):
        if source == "vlc":
            return players.vlc_state(cfg.vlc_port, cfg.vlc_password)
        return players.mpv_state(cfg.mpv_socket)

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
