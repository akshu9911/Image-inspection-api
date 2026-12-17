"""Application settings, read from environment variables or a .env file."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_ignore_empty=True, extra="ignore"
    )

    database_url: str = "sqlite:///./inspections.db"
    max_people: int = Field(5, ge=0)
    default_conf: float = Field(0.25, gt=0, le=1)
    nms_iou: float = Field(0.45, gt=0, le=1)
    model_name: str = "yolo11n.pt"
    upload_dir: Path = Path("uploads")


settings = Settings()
