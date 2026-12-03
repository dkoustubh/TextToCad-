"""Autodesk Inventor 2D engineering drawing generation (.idw, DXF, PDF)."""

from typing import List, Optional
from app.integrations.inventor.inventor_config import InventorOperationResult
from app.integrations.inventor.inventor_connection import InventorConnectionManager


class InventorDrawingService:
    """Generates 2D orthographic, isometric, section, and detail engineering drawings."""

    def __init__(self, conn: InventorConnectionManager):
        self.conn = conn

    async def generate_drawing(
        self,
        model_path: Optional[str] = None,
        views: Optional[List[str]] = None,
        sheet_size: str = "A3",
        include_dimensions: bool = True,
        export_pdf: bool = True,
        export_dxf: bool = True,
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "generate_drawing",
            {
                "model_path": model_path,
                "views": views or ["front", "top", "right", "isometric"],
                "sheet_size": sheet_size,
                "include_dimensions": include_dimensions,
                "export_pdf": export_pdf,
                "export_dxf": export_dxf,
            },
            workstation_ip=workstation_ip,
        )
