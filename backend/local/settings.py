from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, ValidationError

from ..domain import Model
from ..records import RecordStore

Profile = Literal["eco", "balanced", "maximum"]
DEFAULT_MODEL = "qwen3.5:9b-q4_K_M"
ModelName = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,154}$")]


class AISettings(Model):
    enabled: bool = False
    profile: Profile = "balanced"
    model: ModelName = DEFAULT_MODEL
    timeout: int = Field(120, ge=10, le=600, strict=True)
    context: Literal[2048, 4096, 6144] = 4096


class LocalStore(RecordStore):
    def __init__(self, demo_path: Path):
        super().__init__(demo_path.with_name(demo_path.stem + ".local.sqlite3"))

    def settings(self) -> AISettings:
        try:
            return AISettings.model_validate(self.get("settings", "ai", {}))
        except ValidationError:
            # Не включаем обработку после повреждения настроек.
            return AISettings()

    def configure(self, value: AISettings):
        with self.transaction() as db:
            db.put("settings", "ai", value.model_dump(mode="json"))
        return value
