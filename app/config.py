"""Central settings, loaded from environment variables / .env."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    ollama_base_url: str = "http://localhost:11434"
    ollama_chat_model: str = "llama3.2:latest"
    ollama_embed_model: str = "nomic-embed-text"

    hr_key: str = "hr_key"
    finance_key: str = "finance_key"
    general_key: str = "general_key"
    revoked_key: str = "revoked_key"
    key_pepper: str = "dev-pepper-change-me"

    data_dir: str = "data/docs"
    index_dir: str = "data/index"
    keystore_path: str = "data/keystore.json"
    log_path: str = "logs/audit.jsonl"
    eval_results_dir: str = "eval/results"

    top_k: int = 5
    rerank: int = 1
    min_vector_sim: float = 0.62
    min_bm25: float = 5.0
    not_found_min_ms: int = 40
    grade_with_llm: int = 1
    llm_timeout_s: float = 120
    api_port: int = 8000
    mcp_port: int = 8001


@lru_cache
def get_settings() -> Settings:
    return Settings()
