from pathlib import Path
from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application configuration loaded from the root .env file."""

    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    aws_access_key_id: str = Field(default="", alias="AWS_ACCESS_KEY_ID")
    aws_secret_access_key: str = Field(default="", alias="AWS_SECRET_ACCESS_KEY")
    aws_region: str = Field(default="ap-south-1", alias="AWS_REGION")
    s3_bucket_name: str = Field(default="", alias="S3_BUCKET_NAME")
    bedrock_model_id: str = Field(
        default="us.amazon.nova-pro-v1:0",
        alias="BEDROCK_MODEL_ID",
    )

    sqlite_db_path: str = Field(
        default=str(ROOT_DIR / "backend" / "data" / "andaaz_se.db"),
        alias="SQLITE_DB_PATH",
    )
    temp_dir: str = Field(
        default=str(ROOT_DIR / "backend" / "tmp"),
        alias="TEMP_DIR",
    )
    frontend_origin: str = Field(
        default="http://localhost:5173",
        alias="FRONTEND_ORIGIN",
    )

    def ensure_directories(self) -> None:
        """Create local SQLite data and temporary extraction directories if missing."""
        db_path = Path(self.sqlite_db_path)
        if not db_path.is_absolute():
            db_path = ROOT_DIR / db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)

        tmp_path = Path(self.temp_dir)
        if not tmp_path.is_absolute():
            tmp_path = ROOT_DIR / tmp_path
        tmp_path.mkdir(parents=True, exist_ok=True)

    @property
    def resolved_db_path(self) -> Path:
        db_path = Path(self.sqlite_db_path)
        return db_path if db_path.is_absolute() else (ROOT_DIR / db_path)

    @property
    def resolved_temp_dir(self) -> Path:
        tmp_path = Path(self.temp_dir)
        return tmp_path if tmp_path.is_absolute() else (ROOT_DIR / tmp_path)

    def aws_configured(self) -> bool:
        return bool(
            self.aws_access_key_id
            and self.aws_secret_access_key
            and self.s3_bucket_name
        )


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
