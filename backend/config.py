from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    SECRET_KEY: str = "intellina-study-doctor-dev-secret-key-change-in-prod"
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'storage' / 'study_app.db').as_posix()}"
    CHROMA_PATH: str = str(BASE_DIR / "storage" / "chroma_db")
    UPLOAD_DIR: str = str(BASE_DIR / "storage" / "uploads")

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

# Ensure storage directories exist
Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
Path(settings.CHROMA_PATH).mkdir(parents=True, exist_ok=True)
Path(BASE_DIR / "storage").mkdir(parents=True, exist_ok=True)
