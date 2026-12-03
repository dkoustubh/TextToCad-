"""Autodesk Inventor model inspection and geometry validation."""

from typing import Optional
from app.integrations.inventor.inventor_config import InventorOperationResult
from app.integrations.inventor.inventor_connection import InventorConnectionManager


class InventorValidationService:
    """Queries Inventor mass properties, bounding box, and feature health."""

    def __init__(self, conn: InventorConnectionManager):
        self.conn = conn

    async def get_model_properties(self, workstation_ip: Optional[str] = None) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "get_model_properties", {}, workstation_ip=workstation_ip
        )

    async def validate_geometry(self, workstation_ip: Optional[str] = None) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "validate_geometry", {}, workstation_ip=workstation_ip
        )
