"""Autodesk Inventor document lifecycle operations (.ipt, .iam, .idw)."""

from typing import Optional
from app.integrations.inventor.inventor_config import InventorOperationResult
from app.integrations.inventor.inventor_connection import InventorConnectionManager


class InventorDocumentService:
    """Manages opening, creating, saving, and inspecting Inventor documents."""

    def __init__(self, conn: InventorConnectionManager):
        self.conn = conn

    async def open_document(
        self, file_path: str, bring_to_front: bool = True, workstation_ip: Optional[str] = None
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "open_document",
            {"file_path": file_path, "bring_to_front": bring_to_front},
            workstation_ip=workstation_ip,
        )

    async def create_part(
        self, part_name: str = "NewPart", units: str = "mm", workstation_ip: Optional[str] = None
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "create_part",
            {"part_name": part_name, "units": units},
            workstation_ip=workstation_ip,
        )

    async def create_assembly(
        self, assembly_name: str = "NewAssembly", workstation_ip: Optional[str] = None
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "create_assembly",
            {"assembly_name": assembly_name},
            workstation_ip=workstation_ip,
        )

    async def list_open_documents(self, workstation_ip: Optional[str] = None) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "list_open_documents", {}, workstation_ip=workstation_ip
        )

    async def save_document(
        self, file_path: Optional[str] = None, workstation_ip: Optional[str] = None
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "save_document", {"file_path": file_path}, workstation_ip=workstation_ip
        )
