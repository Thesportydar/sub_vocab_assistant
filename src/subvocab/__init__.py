"""Subtitle Vocabulary Assistant: study the hard words of a movie before and while you watch it."""


def main() -> None:
    import argparse
    import threading
    import webbrowser

    import uvicorn

    from .config import Config
    from .server import create_app

    cfg = Config.from_env()
    parser = argparse.ArgumentParser(prog="subvocab")
    parser.add_argument("--port", type=int, default=cfg.port)
    parser.add_argument("--no-browser", action="store_true", help="no abrir el navegador")
    args = parser.parse_args()
    cfg.port = args.port

    url = f"http://{cfg.host}:{cfg.port}"
    if not cfg.gemini_api_key:
        print("Aviso: falta GEMINI_API_KEY (en .env o el entorno); las palabras se mostrarán sin traducción.")
    print(f"Subtitle Vocabulary Assistant en {url}")
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, args=(url,)).start()
    uvicorn.run(create_app(cfg), host=cfg.host, port=cfg.port, log_level="warning")
