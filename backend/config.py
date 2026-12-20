from functools import lru_cache
from pathlib import Path
from typing import Literal
import boto3
from botocore.exceptions import BotoCoreError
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
    aws_session_token: str = Field(default="", alias="AWS_SESSION_TOKEN")
    aws_profile: str = Field(default="", alias="AWS_PROFILE")
    aws_region: str = Field(default="ap-south-1", alias="AWS_REGION")
    s3_region: str = Field(default="", alias="S3_REGION")
    transcribe_region: str = Field(default="", alias="TRANSCRIBE_REGION")
    bedrock_region: str = Field(default="", alias="BEDROCK_REGION")
    embedding_region: str = Field(default="", alias="EMBEDDING_REGION")
    s3_bucket_name: str = Field(default="", alias="S3_BUCKET_NAME")
    bedrock_model_id: str = Field(
        default="us.amazon.nova-pro-v1:0",
        alias="BEDROCK_MODEL_ID",
    )
    llm_provider: Literal["bedrock", "gemini"] = Field(
        default="bedrock",
        alias="LLM_PROVIDER",
    )
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY")
    gemini_model: str = Field(
        default="gemini-3.5-flash-lite",
        alias="GEMINI_MODEL",
    )
    transcribe_provider: Literal["aws", "local_whisper"] = Field(
        default="aws",
        alias="TRANSCRIBE_PROVIDER",
    )
    whisper_model_size: str = Field(default="base", alias="WHISPER_MODEL_SIZE")
    embedding_provider: Literal["bedrock", "local_sentence_transformers"] = Field(
        default="bedrock",
        alias="EMBEDDING_PROVIDER",
    )
    embedding_model_id: str = Field(
        default="amazon.titan-embed-text-v2:0",
        alias="EMBEDDING_MODEL_ID",
    )
    embedding_dimensions: int = Field(
        default=1024,
        alias="EMBEDDING_DIMENSIONS",
    )
    qdrant_url: str = Field(
        default="http://127.0.0.1:6333",
        alias="QDRANT_URL",
    )
    qdrant_local_path: str = Field(
        default="",
        alias="QDRANT_LOCAL_PATH",
    )
    qdrant_api_key: str = Field(
        default="",
        alias="QDRANT_API_KEY",
    )
    qdrant_collection_name: str = Field(
        default="snow_sage_evidence_v1_1024",
        alias="QDRANT_COLLECTION_NAME",
    )
    retrieval_top_k: int = Field(
        default=5,
        alias="RETRIEVAL_TOP_K",
    )
    enable_chat_agent: bool = Field(
        default=True,
        alias="ENABLE_CHAT_AGENT",
    )
    rag_mode: Literal["agentic", "baseline"] = Field(
        default="agentic",
        alias="RAG_MODE",
    )
    agent_max_tool_calls: int = Field(
        default=6,
        alias="AGENT_MAX_TOOL_CALLS",
    )
    agent_max_model_calls: int = Field(
        default=4,
        alias="AGENT_MAX_MODEL_CALLS",
    )
    agent_timeout_sec: float = Field(
        default=25.0,
        alias="AGENT_TIMEOUT_SEC",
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

        if self.qdrant_local_path:
            q_path = Path(self.qdrant_local_path)
            if not q_path.is_absolute():
                q_path = ROOT_DIR / q_path
            q_path.mkdir(parents=True, exist_ok=True)

    @property
    def resolved_db_path(self) -> Path:
        db_path = Path(self.sqlite_db_path)
        return db_path if db_path.is_absolute() else (ROOT_DIR / db_path)

    @property
    def resolved_temp_dir(self) -> Path:
        tmp_path = Path(self.temp_dir)
        return tmp_path if tmp_path.is_absolute() else (ROOT_DIR / tmp_path)

    @property
    def resolved_s3_region(self) -> str:
        return self.s3_region or self.aws_region

    @property
    def resolved_transcribe_region(self) -> str:
        return self.transcribe_region or self.resolved_s3_region

    @property
    def resolved_bedrock_region(self) -> str:
        return self.bedrock_region or self.aws_region

    @property
    def resolved_embedding_region(self) -> str:
        return self.embedding_region or self.resolved_bedrock_region

    @property
    def resolved_qdrant_local_path(self) -> Path | None:
        if not self.qdrant_local_path:
            return None
        q_path = Path(self.qdrant_local_path)
        return q_path if q_path.is_absolute() else (ROOT_DIR / q_path)

    def build_boto3_session(self, region_name: str | None = None) -> boto3.Session:
        """Build a boto3 Session using explicit keys, AWS profile, or the default credential chain."""
        target_region = region_name or self.aws_region
        if self.aws_access_key_id and self.aws_secret_access_key:
            session_kwargs: dict[str, str] = {
                "aws_access_key_id": self.aws_access_key_id,
                "aws_secret_access_key": self.aws_secret_access_key,
                "region_name": target_region,
            }
            if self.aws_session_token:
                session_kwargs["aws_session_token"] = self.aws_session_token
            return boto3.Session(**session_kwargs)

        if self.aws_profile:
            return boto3.Session(
                profile_name=self.aws_profile,
                region_name=target_region,
            )

        return boto3.Session(region_name=target_region)

    @property
    def active_llm_model_id(self) -> str:
        return self.gemini_model if self.llm_provider == "gemini" else self.bedrock_model_id

    def gemini_configured(self) -> bool:
        """Check whether Gemini API credentials and model name are configured."""
        return bool(self.gemini_api_key.strip() and self.gemini_model.strip())

    def aws_configured(self) -> bool:
        """Check whether S3 bucket and non-network boto3 credentials are available."""
        if not self.s3_bucket_name:
            return False
        if self.aws_access_key_id and self.aws_secret_access_key:
            return True
        try:
            session = self.build_boto3_session()
            return session.get_credentials() is not None
        except BotoCoreError:
            return False


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
