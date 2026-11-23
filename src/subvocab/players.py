"""Read playback position from VLC (HTTP interface) or mpv (JSON IPC socket)."""

from __future__ import annotations

import json
import socket

import httpx


def vlc_state(port: int, password: str) -> dict:
    try:
        r = httpx.get(f"http://127.0.0.1:{port}/requests/status.json", auth=("", password), timeout=1.0)
    except httpx.HTTPError:
        return {"ok": False, "error": f"VLC no responde en el puerto {port}. ¿Está abierto con la interfaz web activada?"}
    if r.status_code == 401:
        return {"ok": False, "error": "VLC rechazó la contraseña (VLC_HTTP_PASSWORD)."}
    s = r.json()
    length = float(s.get("length") or 0)
    position = float(s.get("position") or 0)
    # 'time' is whole seconds; position * length gives sub-second precision
    t = position * length if length > 0 else float(s.get("time") or 0)
    meta = (s.get("information") or {}).get("category", {}).get("meta", {})
    return {"ok": True, "state": s.get("state", "stopped"), "time": t, "rate": float(s.get("rate") or 1),
            "title": meta.get("title") or meta.get("filename")}


def _mpv_get(sock: socket.socket, prop: str):
    sock.sendall(json.dumps({"command": ["get_property", prop]}).encode() + b"\n")
    buf = b""
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            raise ConnectionError("mpv cerró el socket")
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            msg = json.loads(line)
            if "event" not in msg:  # skip async events
                return msg.get("data")


def mpv_state(socket_path: str) -> dict:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(1.0)
            sock.connect(socket_path)
            t = _mpv_get(sock, "playback-time")
            paused = _mpv_get(sock, "pause")
            speed = _mpv_get(sock, "speed")
            title = _mpv_get(sock, "media-title")
    except (OSError, ValueError):
        return {"ok": False, "error": f"No hay mpv escuchando en {socket_path}. Abrilo con --input-ipc-server={socket_path}"}
    if t is None:
        return {"ok": True, "state": "stopped", "time": 0.0, "rate": 1.0, "title": title}
    return {"ok": True, "state": "paused" if paused else "playing", "time": float(t),
            "rate": float(speed or 1), "title": title}
