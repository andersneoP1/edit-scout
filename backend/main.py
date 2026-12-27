import os
from pathlib import Path

from .api import create_app
from .fixtures.provider import DemoProvider
from .storage import initialize

ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.environ.get("EDITSCOUT_DB", ROOT / ".runtime" / "editscout.sqlite3")).resolve()
app = create_app(DB, ROOT / "frontend" / "dist")

if __name__ == "__main__":
    initialize(DB, DemoProvider()).dispose()
    print("EditScout SQLite OK")
