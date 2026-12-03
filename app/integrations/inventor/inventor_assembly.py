"""Autodesk Inventor assembly modeling, constraints, and BOM operations."""

from typing import Any, Dict, List, Optional
from app.integrations.inventor.inventor_config import InventorOperationResult
from app.integrations.inventor.inventor_connection import InventorConnectionManager


class InventorAssemblyService:
    """Manages Inventor assembly creation, component placement, constraints, and BOMs."""

    def __init__(self, conn: InventorConnectionManager):
        self.conn = conn

    async def create_assembly(
        self,
        assembly_name: str = "Assembly",
        components: Optional[List[Dict[str, Any]]] = None,
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "create_assembly",
            {"assembly_name": assembly_name, "components": components or []},
            workstation_ip=workstation_ip,
        )

    async def place_component(
        self,
        part_path: str,
        x_mm: float = 0.0,
        y_mm: float = 0.0,
        z_mm: float = 0.0,
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "place_component",
            {"part_path": part_path, "x_mm": x_mm, "y_mm": y_mm, "z_mm": z_mm},
            workstation_ip=workstation_ip,
        )

    async def add_constraint(
        self,
        constraint_type: str = "mate",
        component_a: str = "",
        component_b: str = "",
        offset_mm: float = 0.0,
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "add_constraint",
            {
                "constraint_type": constraint_type,
                "component_a": component_a,
                "component_b": component_b,
                "offset_mm": offset_mm,
            },
            workstation_ip=workstation_ip,
        )

    async def get_bom(self, workstation_ip: Optional[str] = None) -> InventorOperationResult:
        return await self.conn.execute_agent_command("get_bom", {}, workstation_ip=workstation_ip)
