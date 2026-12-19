"""Application paths and environment loading; no database side effects."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")
_data = Path(os.getenv("REPOATLAS_DATA_DIR", "/tmp/repoatlas" if os.getenv("VERCEL") else "data"))
DATA = (_data if _data.is_absolute() else ROOT / _data).resolve()
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv("REPOATLAS_ALLOWED_HOSTS", "127.0.0.1,localhost,::1,testserver").split(",")
    if host.strip()
]
DEMO_DEPLOYMENT = bool(os.getenv("VERCEL"))
