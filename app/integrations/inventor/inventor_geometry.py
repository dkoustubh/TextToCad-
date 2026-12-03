"""Autodesk Inventor parametric part modeling operations."""

from typing import Any, Dict, List, Optional
from app.integrations.inventor.inventor_config import InventorOperationResult
from app.integrations.inventor.inventor_connection import InventorConnectionManager


class InventorGeometryService:
    """Executes native Inventor sketch, feature, and parametric modeling operations."""

    def __init__(self, conn: InventorConnectionManager):
        self.conn = conn

    async def create_sketch(
        self,
        plane: str = "XY",
        entities: Optional[List[Dict[str, Any]]] = None,
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "create_sketch",
            {"plane": plane, "entities": entities or []},
            workstation_ip=workstation_ip,
        )

    async def extrude(
        self,
        distance_mm: float,
        operation: str = "join",
        symmetric: bool = False,
        sketch_index: int = -1,
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "extrude",
            {
                "distance_mm": distance_mm,
                "operation": operation,
                "symmetric": symmetric,
                "sketch_index": sketch_index,
            },
            workstation_ip=workstation_ip,
        )

    async def revolve(
        self,
        angle_deg: float = 360.0,
        axis: str = "X",
        operation: str = "join",
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "revolve",
            {"angle_deg": angle_deg, "axis": axis, "operation": operation},
            workstation_ip=workstation_ip,
        )

    async def create_hole(
        self,
        diameter_mm: float,
        x_mm: float = 0.0,
        y_mm: float = 0.0,
        depth_mm: Optional[float] = None,
        through: bool = True,
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "create_hole",
            {
                "diameter_mm": diameter_mm,
                "x_mm": x_mm,
                "y_mm": y_mm,
                "depth_mm": depth_mm,
                "through": through,
            },
            workstation_ip=workstation_ip,
        )

    async def create_slot(
        self,
        length_mm: float,
        width_mm: float,
        x_mm: float = 0.0,
        y_mm: float = 0.0,
        depth_mm: Optional[float] = None,
        through: bool = True,
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "create_slot",
            {
                "length_mm": length_mm,
                "width_mm": width_mm,
                "x_mm": x_mm,
                "y_mm": y_mm,
                "depth_mm": depth_mm,
                "through": through,
            },
            workstation_ip=workstation_ip,
        )

    async def create_fillet(
        self, radius_mm: float, edge_selector: str = "all", workstation_ip: Optional[str] = None
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "create_fillet",
            {"radius_mm": radius_mm, "edge_selector": edge_selector},
            workstation_ip=workstation_ip,
        )

    async def create_chamfer(
        self, distance_mm: float, edge_selector: str = "all", workstation_ip: Optional[str] = None
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "create_chamfer",
            {"distance_mm": distance_mm, "edge_selector": edge_selector},
            workstation_ip=workstation_ip,
        )

    async def create_pattern(
        self,
        pattern_type: str = "rectangular",
        count_x: int = 2,
        spacing_x_mm: float = 20.0,
        count_y: int = 1,
        spacing_y_mm: float = 20.0,
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "create_pattern",
            {
                "pattern_type": pattern_type,
                "count_x": count_x,
                "spacing_x_mm": spacing_x_mm,
                "count_y": count_y,
                "spacing_y_mm": spacing_y_mm,
            },
            workstation_ip=workstation_ip,
        )

    async def create_shell(
        self, thickness_mm: float, workstation_ip: Optional[str] = None
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "create_shell", {"thickness_mm": thickness_mm}, workstation_ip=workstation_ip
        )

    async def create_work_plane(
        self, base_plane: str = "XY", offset_mm: float = 10.0, workstation_ip: Optional[str] = None
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            "create_work_plane",
            {"base_plane": base_plane, "offset_mm": offset_mm},
            workstation_ip=workstation_ip,
        )
