"""Robust SRT / WebVTT parsing and subtitle text cleaning."""

from __future__ import annotations

import re
from dataclasses import dataclass

_TIME = r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})|(\d{1,2}):(\d{2})[,.](\d{1,3})"
_TIMING_RE = re.compile(rf"^\s*(?:{_TIME})\s*-->\s*(?:{_TIME})")

_TAG_RE = re.compile(r"<[^>]+>|\{[^}]*\}")  # <i>, <font ...>, {\an8}
_SOUND_RE = re.compile(r"\[[^\]]*\]|\([^)]*\)|♪[^♪]*♪?")  # [music], (laughs), ♪ lyrics ♪
_SPEAKER_RE = re.compile(r"^\s*[A-Z][A-Z0-9 .'\-]{1,30}:\s*", re.MULTILINE)  # "JOHN:" labels
_DASH_RE = re.compile(r"^\s*[-–—]\s*", re.MULTILINE)


@dataclass
class Cue:
    index: int
    start: float  # seconds
    end: float
    text: str  # cleaned text, single line


def _to_seconds(groups: tuple) -> float:
    h, m, s, ms, m2, s2, ms2 = groups
    if h is not None:
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000
    return int(m2) * 60 + int(s2) + int(ms2.ljust(3, "0")) / 1000


def clean_text(raw: str) -> str:
    text = _TAG_RE.sub("", raw)
    text = _SOUND_RE.sub(" ", text)
    text = _SPEAKER_RE.sub("", text)
    text = _DASH_RE.sub("", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def parse(content: str) -> list[Cue]:
    """Parse SRT or WebVTT content. Tolerates CRLF, BOM, missing indices and extra blank lines."""
    lines = content.replace("\r\n", "\n").replace("\r", "\n").lstrip("﻿").split("\n")
    cues: list[Cue] = []
    i = 0
    while i < len(lines):
        m = _TIMING_RE.match(lines[i])
        if not m:
            i += 1
            continue
        start = _to_seconds(m.groups()[:7])
        end = _to_seconds(m.groups()[7:])
        i += 1
        body = []
        while i < len(lines) and lines[i].strip() and not _TIMING_RE.match(lines[i]):
            body.append(lines[i])
            i += 1
        # a bare number right before the next timing line is the next cue's index, not text
        if body and i < len(lines) and _TIMING_RE.match(lines[i]) and body[-1].strip().isdigit():
            body.pop()
        text = clean_text("\n".join(body))
        if text:
            cues.append(Cue(len(cues), start, end, text))
    cues.sort(key=lambda c: c.start)
    for n, c in enumerate(cues):
        c.index = n
    return cues
