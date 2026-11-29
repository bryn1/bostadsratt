"""Hosting entrypoint (hosting.yaml `exec`): serve app.main on 0.0.0.0:$PORT (fallback 8651).

The ASGI app lives in the package (app/main.py); this repo-relative script makes the repo
servable by the vm106 reconciler — run `python app/server.py` from the repo root (or any cwd:
the repo root is put on sys.path first).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn  # noqa: E402
from app.main import app  # noqa: E402

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8651")))
