import os
from typing import List, Optional
from pydantic import ConfigDict
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    HOST: str = "0.0.0.0"
    PORT: int = 9999
    VLLM_API_BASE: str = "http://127.0.0.1:8000/v1"
    VLLM_MODEL: str = "google/gemma-4-31B-it"
    LLM_TEMPERATURE: float = 0.1
    LLM_SEED: int = 42
    LLM_MAX_TOKENS: int = 2400
    LLM_TIMEOUT_SECONDS: float = 120.0
    FALLBACK_VLLM_ENDPOINTS: List[str] = [
        "http://127.0.0.1:8000/v1",
        "http://192.168.11.86:8000/v1"
    ]
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@192.168.11.86:5432/ats_engineering"
    REDIS_URL: str = "redis://192.168.11.86:6380/0"
    DEFAULT_WORKSTATION_IP: str = "192.168.11.150"
    DEFAULT_USER_NAME: str = "Koustubh Deodhar"
    INVENTOR_AGENT_PORT: int = 8001
    INVENTOR_AGENT_TIMEOUT: float = 20.0
    WORKBENCH_PUBLIC_HOST: str = "192.168.11.86"

    # Optional commercial Modern CAD Inventor AI MCP provider
    MODERN_CAD_MCP_ENABLED: bool = False
    MODERN_CAD_MCP_URL: Optional[str] = None
    MODERN_CAD_MCP_COMMAND: Optional[str] = None

    EXPORT_DIR: str = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "exports"))
    STATIC_DIR: str = os.path.abspath(os.path.join(os.path.dirname(__file__), "static"))

    def get_inventor_agent_url(self, workstation_ip: Optional[str] = None) -> str:
        ip = workstation_ip or self.DEFAULT_WORKSTATION_IP
        return f"http://{ip}:{self.INVENTOR_AGENT_PORT}"

    model_config = ConfigDict(env_file=".env", extra="allow")

settings = Settings()
os.makedirs(settings.EXPORT_DIR, exist_ok=True)
os.makedirs(settings.STATIC_DIR, exist_ok=True)
