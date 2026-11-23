"""Vocabulary extraction: tokenization, lemmas, stopwords, names and phrasal verbs via spaCy;
difficulty via wordfreq's Zipf scale (7 ≈ 'the', 5 ≈ top ~2k words, 3 ≈ rare)."""

from __future__ import annotations

from functools import lru_cache

import spacy
from spacy.lang.en.stop_words import STOP_WORDS
from wordfreq import zipf_frequency

from .subtitles import Cue

# bump when extraction changes so stored episodes get re-analyzed
ANALYSIS_VERSION = 3

CONTENT_POS = {"NOUN", "VERB", "ADJ", "ADV"}
NAME_ENTS = {"PERSON", "GPE", "ORG", "LOC", "FAC", "PRODUCT", "WORK_OF_ART", "EVENT", "LAW"}
# colloquial forms spaCy keeps as-is that are not worth studying
EXTRA_STOP = {"gonna", "wanna", "gotta", "ok", "okay", "yeah", "yes", "hey", "huh", "uh", "um",
              "oh", "ah", "mm", "hmm", "na", "ta", "ya", "lot", "thing", "stuff", "guy", "way"}


@lru_cache(maxsize=1)
def get_nlp():
    return spacy.load("en_core_web_sm", disable=["textcat"])


def _is_candidate(tok) -> bool:
    if tok.pos_ not in CONTENT_POS or not tok.is_alpha or len(tok.text) < 3:
        return False
    if tok.ent_type_ in NAME_ENTS:
        return False
    lemma = tok.lemma_.lower()
    return not (tok.is_stop or lemma in STOP_WORDS or lemma in EXTRA_STOP)


RECOVERABLE_POS = {"PROPN", "INTJ", "X"}
HYPHENS = {"-", "\u2010", "\u2011"}
# wordfreq splits "ill-used" into "ill" + "used" and scores it like its rarest part, which badly
# overestimates how common the compound is; penalize it by this many Zipf points instead
COMPOUND_PENALTY = 1.0


def _compounds(doc) -> list[tuple[int, int]]:
    """Token spans of hyphenated words written without spaces: ill-used, brother-in-law."""
    spans, i = [], 0
    while i < len(doc):
        j = i
        while (j + 2 < len(doc) and doc[j].is_alpha and not doc[j].whitespace_
               and doc[j + 1].text in HYPHENS and not doc[j + 1].whitespace_ and doc[j + 2].is_alpha):
            j += 2
        if j > i:
            spans.append((i, j + 1))
            i = j + 1
        else:
            i += 1
    return spans


def _is_name_part(tok) -> bool:
    return tok.ent_type_ in NAME_ENTS or (tok.pos_ == "PROPN" and not tok.is_sent_start)


def _is_recoverable(tok) -> bool:
    """A token the tagger called a name/interjection that may really be a known content word,
    e.g. a lone "Humbug!" tagged PROPN because it is capitalized at sentence start."""
    return (tok.pos_ in RECOVERABLE_POS and tok.is_alpha and len(tok.text) >= 3 and not tok.is_stop
            and tok.ent_type_ not in NAME_ENTS and (tok.is_sent_start or tok.text.islower()))


def analyze(cues: list[Cue]) -> dict:
    """Return {"cues": [...], "words": {key: entry}} ready to serialize."""
    nlp = get_nlp()
    words: dict[str, dict] = {}
    cue_words: list[list] = []  # str keys, or ("?", lower) placeholders resolved after the pass
    # per lowercase surface form, over ALL tokens: [always capitalized?, seen mid-sentence?]
    caps: dict[str, list[bool]] = {}

    def add(key, lemma, pos, surface, cue):
        w = words.get(key)
        if w is None:
            w = words[key] = {
                "key": key, "lemma": lemma, "pos": pos, "count": 0, "cues": [],
                "surfaces": [], "example": {"cue": cue.index, "text": cue.text, "surface": surface},
            }
        w["count"] += 1
        if not w["cues"] or w["cues"][-1] != cue.index:
            w["cues"].append(cue.index)
        if surface.lower() not in w["surfaces"] and surface.lower() != lemma:
            w["surfaces"].append(surface.lower())

    for cue, doc in zip(cues, nlp.pipe((c.text for c in cues), batch_size=256)):
        keys: list[str] = []
        consumed: set[int] = set()
        for a, b in _compounds(doc):
            span = doc[a:b]
            if any(_is_name_part(t) for t in span):
                continue
            consumed.update(range(a, b))
            key = span.text.lower()
            add(key, key, "COMPOUND", span.text, cue)
            keys.append(key)
        for tok in doc:
            if tok.is_alpha:
                c = caps.setdefault(tok.lower_, [True, False])
                c[0] &= tok.text[:1].isupper()
                c[1] |= not tok.is_sent_start
            if tok.dep_ == "prt" and tok.head.pos_ == "VERB" and tok.is_alpha:
                key = f"{tok.head.lemma_.lower()} {tok.lower_}"
                add(key, key, "PHRASAL", f"{tok.head.text} {tok.text}", cue)
                keys.append(key)
            if tok.i in consumed:
                continue
            if not _is_candidate(tok):
                if _is_recoverable(tok):
                    keys.append(("?", tok.lower_))
                continue
            lemma = tok.lemma_.lower()
            add(lemma, lemma, tok.pos_, tok.text, cue)
            keys.append(lemma)
        cue_words.append(keys)

    # second pass: recover mis-tagged occurrences of words accepted elsewhere in the film
    for cue, keys in zip(cues, cue_words):
        for n, k in enumerate(keys):
            if isinstance(k, tuple):
                w = words.get(k[1])
                if w is None or w["pos"] in ("PHRASAL", "COMPOUND"):
                    keys[n] = None
                    continue
                keys[n] = k[1]
                w["count"] += 1
                if cue.index not in w["cues"]:
                    w["cues"].append(cue.index)
    for w in words.values():
        w["cues"].sort()
    cue_words = [list(dict.fromkeys(k for k in keys if k)) for keys in cue_words]

    # names the NER missed: always written capitalized, even mid-sentence
    names = {k for k, (always_cap, mid) in caps.items() if always_cap and mid}
    drop = set()
    for w in words.values():
        if w["pos"] == "COMPOUND":
            parts = [zipf_frequency(p, "en") for p in w["key"].replace("\u2010", "-").replace("\u2011", "-").split("-")]
            if min(parts) == 0:
                drop.add(w["key"])  # yoo-hoo, uh-huh...
            w["zipf"] = round(max(0.01, min(parts) - COMPOUND_PENALTY), 2)
            continue
        if w["pos"] != "PHRASAL" and all(f in names for f in [w["lemma"], *w["surfaces"]] if f in caps):
            drop.add(w["key"])
        # max over lemma and seen forms: robust to bad lemmas ("species" -> "specie", "elder" -> "eld")
        w["zipf"] = round(max(zipf_frequency(f, "en") for f in [w["key"], *w["surfaces"]]), 2)
        if w["zipf"] == 0 and w["pos"] != "PHRASAL":
            drop.add(w["key"])  # unknown to wordfreq: names, typos, onomatopoeia
    for k in drop:
        words.pop(k, None)

    return {
        "version": ANALYSIS_VERSION,
        "cues": [
            {"i": c.index, "start": c.start, "end": c.end, "text": c.text,
             "words": [k for k in ks if k in words]}
            for c, ks in zip(cues, cue_words)
        ],
        "words": words,
    }
