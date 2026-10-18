from pathlib import Path
from pydantic_settings import BaseSettings
from typing import List

ROOT_DIR = Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    # LLM provider: "ollama" or "openai"
    llm_provider: str = "ollama"
    llm_model: str = "llama3.2:1b"

    # OpenAI (only used when llm_provider=openai)
    openai_api_key: str = "not-needed"

    # Ollama (only used when llm_provider=ollama)
    ollama_base_url: str = "http://localhost:11434"

    # MongoDB
    mongodb_url: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "production_logs"

    # FAISS vector store
    faiss_persist_dir: str = "./faiss_db"

    # App
    app_secret_key: str = "change-this-secret-key"
    cors_origins: str = "http://localhost:5173,http://localhost:3000"

    # ML
    embedding_model: str = "all-MiniLM-L6-v2"
    anomaly_contamination: float = 0.05
    correlation_window_seconds: int = 60

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",")]

    class Config:
        env_file = (str(ROOT_DIR / ".env"), ".env")
        extra = "ignore"


settings = Settings()
