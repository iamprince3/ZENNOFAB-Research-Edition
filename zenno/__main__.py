"""Single-command launcher for ZENNO (FastAPI backend + locally built React UI)."""

import argparse
import os
from pathlib import Path
import subprocess
import sys

import uvicorn

from .version import PRODUCT_NAME, ZENNO_VERSION

REPO_ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = REPO_ROOT / "frontend"


def build_frontend_if_needed(force: bool = False) -> None:
    dist_index = FRONTEND_DIR / "dist" / "index.html"
    dist_audio = FRONTEND_DIR / "dist" / "audio" / "zenno-intro-20s.wav"
    if not force and dist_index.is_file() and dist_audio.is_file():
        return
    if not (FRONTEND_DIR / "package.json").is_file():
        raise RuntimeError("Frontend workspace not found at ./frontend.")
    npm_cmd = "npm.cmd" if os.name == "nt" else "npm"
    subprocess.run([npm_cmd, "run", "build"], cwd=str(FRONTEND_DIR), check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=f"Launch the {PRODUCT_NAME} {ZENNO_VERSION} Energy Engineering Platform.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1).")
    parser.add_argument("--port", default=8000, type=int, help="Bind port (default 8000).")
    parser.add_argument("--rebuild", action="store_true", help="Force rebuild of the React frontend bundle.")
    args = parser.parse_args()

    build_frontend_if_needed(force=args.rebuild)
    print(f"Starting {PRODUCT_NAME} {ZENNO_VERSION} on http://{args.host}:{args.port} ...", flush=True)
    uvicorn.run("zenno.api:app", host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
