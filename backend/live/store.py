from pathlib import Path

from ..records import RecordStore


class LiveStore(RecordStore):
    def __init__(self, demo_path: Path):
        super().__init__(demo_path.with_name(demo_path.stem + ".live.sqlite3"))
