"""Configuration and typed result models for Autodesk Inventor integration."""

from typing import Any, Dict, Optional
from pydantic import BaseModel, Field
from app.config import settings


class InventorConfig(BaseModel):
    """Runtime configuration for Autodesk Inventor connectivity and optional MCP provider."""

    workstation_ip: str = Field(default_factory=lambda: settings.DEFAULT_WORKSTATION_IP)
    agent_port: int = Field(default_factory=lambda: settings.INVENTOR_AGENT_PORT)
    timeout_seconds: float = Field(default_factory=lambda: settings.INVENTOR_AGENT_TIMEOUT)
    workbench_public_host: str = Field(default_factory=lambda: settings.WORKBENCH_PUBLIC_HOST)
    workbench_port: int = Field(default_factory=lambda: settings.PORT)

    # Optional commercial Modern CAD Inventor AI MCP provider
    modern_cad_mcp_enabled: bool = Field(default_factory=lambda: settings.MODERN_CAD_MCP_ENABLED)
    modern_cad_mcp_url: Optional[str] = Field(default_factory=lambda: settings.MODERN_CAD_MCP_URL)
    modern_cad_mcp_command: Optional[str] = Field(default_factory=lambda: settings.MODERN_CAD_MCP_COMMAND)

    def get_agent_url(self, workstation_ip: Optional[str] = None) -> str:
        ip = workstation_ip or self.workstation_ip
        return f"http://{ip}:{self.agent_port}"


class InventorOperationResult(BaseModel):
    """Standardized response envelope for all Inventor automation operations."""

    success: bool
    operation: str
    provider: str = "omnicad_workstation_agent"  # omnicad_workstation_agent | modern_cad_mcp | local_com | unavailable
    message: str = ""
    data: Dict[str, Any] = Field(default_factory=dict)
    file_path: Optional[str] = None
    workstation_ip: Optional[str] = None
    error: Optional[str] = None
