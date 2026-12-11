from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def load_dotenv(path: Path) -> None:
    """Minimal .env loader (KEY=value lines); real environment variables take precedence."""
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


@dataclass
class Config:
    gemini_api_key: str
    gemini_model: str
    gemini_rpm: int
    data_dir: Path
    vlc_port: int
    vlc_password: str
    mpv_socket: str
    host: str
    port: int

    @classmethod
    def from_env(cls) -> "Config":
        load_dotenv(Path.cwd() / ".env")
        return cls(
            gemini_api_key=os.environ.get("GEMINI_API_KEY", ""),
            gemini_model=os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            gemini_rpm=int(os.environ.get("GEMINI_RPM", "14")),
            data_dir=Path(os.environ.get("SUBVOCAB_DATA", Path.home() / ".subvocab")).expanduser(),
            vlc_port=int(os.environ.get("VLC_HTTP_PORT", "8080")),
            vlc_password=os.environ.get("VLC_HTTP_PASSWORD", "subvocab"),
            mpv_socket=os.environ.get("MPV_SOCKET", "/tmp/mpvsocket"),
            host=os.environ.get("SUBVOCAB_HOST", "127.0.0.1"),
            port=int(os.environ.get("SUBVOCAB_PORT", "8765")),
        )
