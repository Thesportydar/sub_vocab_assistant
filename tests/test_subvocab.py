from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from subvocab import nlp, subtitles
from subvocab.config import Config
from subvocab.server import create_app

SAMPLE = Path(__file__).parent / "sample.srt"


def test_parse_handles_bom_crlf_tags_and_blank_lines():
    cues = subtitles.parse(subtitles.decode(SAMPLE.read_bytes()))
    assert [c.text for c in cues[:4]] == [
        "What exactly is going on in Hawkins?",
        "These killings are not random.",
        "We gotta figure it out before the whole town gives up, Joyce.",
        "Hopper reckons the creature is lurking in the abandoned tunnels.",
    ]
    assert cues[0].start == 1.5 and cues[0].end == 4.0
    assert cues[-1].start == 62.0


def test_parse_vtt():
    vtt = "WEBVTT\n\n00:01.000 --> 00:02.500\n<v Bob>Hello <b>there</b>\n\n01:00:00.000 --> 01:00:01.000\nBye\n"
    cues = subtitles.parse(vtt)
    assert [(c.start, c.text) for c in cues] == [(1.0, "Hello there"), (3600.0, "Bye")]


def test_analyze_lemmas_stopwords_names_phrasals():
    cues = subtitles.parse(subtitles.decode(SAMPLE.read_bytes()))
    words = nlp.analyze(cues)["words"]
    assert {"terrify", "lurk", "reckon", "tunnel", "killing"} <= words.keys()
    assert {"figure out", "give up"} <= words.keys()
    assert words["give up"]["pos"] == "PHRASAL"
    # stopwords, colloquial fillers and names are gone
    assert not {"the", "gotta", "okay", "yeah", "hawkins", "joyce"} & words.keys()
    assert words["lurk"]["surfaces"] == ["lurking"]


def test_names_written_capitalized_mid_sentence_are_dropped():
    srt = "1\n00:00:01,000 --> 00:00:02,000\nI saw Pemberton yesterday.\n\n2\n00:00:03,000 --> 00:00:04,000\nPemberton seemed tired.\n"
    words = nlp.analyze(subtitles.parse(srt))["words"]
    assert "pemberton" not in words


@pytest.fixture
def client(tmp_path):
    cfg = Config(gemini_api_key="", gemini_model="x", gemini_rpm=10, data_dir=tmp_path, vlc_port=1,
                 vlc_password="", mpv_socket=str(tmp_path / "none"), host="127.0.0.1", port=0)
    return TestClient(create_app(cfg))


def test_api_upload_status_roundtrip(client):
    r = client.post("/api/episodes", files={"file": ("sample.srt", SAMPLE.read_bytes())})
    assert r.status_code == 200
    ep_id = r.json()["id"]
    # same file twice -> same episode
    assert client.post("/api/episodes", files={"file": ("x.srt", SAMPLE.read_bytes())}).json()["id"] == ep_id

    assert client.post("/api/words/status", json={"key": "lurk", "status": "known"}).status_code == 200
    ep = client.get(f"/api/episodes/{ep_id}").json()
    assert ep["statuses"] == {"lurk": "known"}
    assert client.post("/api/words/status", json={"key": "lurk", "status": None}).status_code == 200
    assert client.get("/api/words").json() == []


def test_api_rejects_non_subtitles(client):
    r = client.post("/api/episodes", files={"file": ("a.srt", b"not a subtitle")})
    assert r.status_code == 400


def test_player_unreachable_is_reported(client):
    assert client.get("/api/player/vlc").json()["ok"] is False
    assert client.get("/api/player/mpv").json()["ok"] is False


def test_mis_tagged_occurrences_are_recovered_but_names_are_not():
    srt = ("1\n00:00:01,000 --> 00:00:02,000\nIt's all a humbug, I tell you.\n\n"
           "2\n00:00:03,000 --> 00:00:04,000\nHumbug!\n\n"
           "3\n00:00:05,000 --> 00:00:06,000\nI met Pemberton today.\n\n"
           "4\n00:00:07,000 --> 00:00:08,000\nPemberton!\n")
    words = nlp.analyze(subtitles.parse(srt))["words"]
    assert words["humbug"]["cues"] == [0, 1]
    assert "pemberton" not in words


def test_stale_episode_is_reanalyzed(client, monkeypatch):
    ep_id = client.post("/api/episodes", files={"file": ("s.srt", SAMPLE.read_bytes())}).json()["id"]
    monkeypatch.setattr(nlp, "ANALYSIS_VERSION", nlp.ANALYSIS_VERSION + 1)
    assert client.get(f"/api/episodes/{ep_id}").json()["version"] == nlp.ANALYSIS_VERSION


def test_hyphenated_compounds_are_one_word():
    srt = ("1\n00:00:01,000 --> 00:00:02,000\nYou'd think yourself ill-used.\n\n"
           "2\n00:00:03,000 --> 00:00:04,000\nMy brother-in-law said yoo-hoo to Jean-Luc.\n")
    words = nlp.analyze(subtitles.parse(srt))["words"]
    assert words["ill-used"]["pos"] == "COMPOUND"
    assert words["ill-used"]["zipf"] < 4.5  # rarer than its parts
    assert "brother-in-law" in words
    assert not {"yoo-hoo", "jean-luc", "ill", "used"} & words.keys()


def test_to_senses_maps_sentences_to_cues():
    from subvocab.translate import Job, to_senses

    job = Job(1, "desert", "VERB", ((10, "He deserted them."), (20, "Lost in the desert."),
                                     (30, "Don't desert me."), (40, "The desert is hot.")))
    raw = [{"translation": "abandonar", "type": "verb", "sentences": [0, 2]},
           {"translation": "desierto", "type": "noun", "sentences": [1]},
           {"translation": "Abandonar", "type": "verb", "sentences": [0]}]  # duplicate sense, repeated id
    senses = to_senses(job, raw)
    # sentence 3 was skipped by the model -> goes to the biggest sense
    assert senses[0] == {"t": "abandonar", "pos": "VERB", "cues": [10, 30, 40]}
    assert {"t": "desierto", "pos": "NOUN", "cues": [20]} in senses
    assert sorted(c for s in senses for c in s["cues"]) == [10, 20, 30, 40]
