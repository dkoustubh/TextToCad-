"""Unified Autodesk Inventor client facade routing to native agent or optional Modern CAD MCP."""

from typing import Any, Dict, Optional
from app.integrations.inventor.inventor_config import InventorConfig, InventorOperationResult
from app.integrations.inventor.inventor_connection import InventorConnectionManager
from app.integrations.inventor.inventor_mcp_adapter import InventorMCPAdapter
from app.integrations.inventor.inventor_document import InventorDocumentService
from app.integrations.inventor.inventor_geometry import InventorGeometryService
from app.integrations.inventor.inventor_assembly import InventorAssemblyService
from app.integrations.inventor.inventor_drawing import InventorDrawingService
from app.integrations.inventor.inventor_export import InventorExportService
from app.integrations.inventor.inventor_validation import InventorValidationService


class InventorClient:
    """
    High-level client for Autodesk Inventor automation.

    Routes calls to the optional Modern CAD Inventor AI MCP server when enabled and
    configured; otherwise uses OmniCAD's Windows Workstation Agent over HTTP.
    """

    def __init__(self, config: Optional[InventorConfig] = None):
        self.config = config or InventorConfig()
        self.connection = InventorConnectionManager(self.config)
        self.mcp_adapter = InventorMCPAdapter(self.config)
        self.documents = InventorDocumentService(self.connection)
        self.geometry = InventorGeometryService(self.connection)
        self.assembly = InventorAssemblyService(self.connection)
        self.drawing = InventorDrawingService(self.connection)
        self.export = InventorExportService(self.connection)
        self.validation = InventorValidationService(self.connection)

    async def call(
        self,
        tool_name: str,
        arguments: Optional[Dict[str, Any]] = None,
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        """Route an Inventor operation by tool name, preferring configured MCP provider if active."""
        args = dict(arguments or {})
        if self.mcp_adapter.is_configured():
            mcp_res = await self.mcp_adapter.call_tool(tool_name, args)
            if mcp_res.success:
                return mcp_res

        dispatch_map = {
            "inventor_connect": lambda: self.connection.connect(workstation_ip),
            "inventor_health_check": lambda: self._health_result(workstation_ip),
            "inventor_open_document": lambda: self.documents.open_document(
                args.get("file_path", ""), args.get("bring_to_front", True), workstation_ip
            ),
            "inventor_import_step": lambda: self.export.import_step(
                args.get("step_url", ""),
                args.get("part_name", "model"),
                bool(args.get("create_assembly", False)),
                bool(args.get("bring_to_front", True)),
                workstation_ip,
            ),
            "inventor_create_part": lambda: self.documents.create_part(
                args.get("part_name", "NewPart"), args.get("units", "mm"), workstation_ip
            ),
            "inventor_create_sketch": lambda: self.geometry.create_sketch(
                args.get("plane", "XY"), args.get("entities", []), workstation_ip
            ),
            "inventor_extrude": lambda: self.geometry.extrude(
                float(args.get("distance_mm", 10.0)),
                args.get("operation", "join"),
                bool(args.get("symmetric", False)),
                int(args.get("sketch_index", -1)),
                workstation_ip,
            ),
            "inventor_create_hole": lambda: self.geometry.create_hole(
                float(args.get("diameter_mm", 8.0)),
                float(args.get("x_mm", 0.0)),
                float(args.get("y_mm", 0.0)),
                args.get("depth_mm"),
                bool(args.get("through", True)),
                workstation_ip,
            ),
            "inventor_create_fillet": lambda: self.geometry.create_fillet(
                float(args.get("radius_mm", 2.0)), args.get("edge_selector", "all"), workstation_ip
            ),
            "inventor_create_chamfer": lambda: self.geometry.create_chamfer(
                float(args.get("distance_mm", 1.0)), args.get("edge_selector", "all"), workstation_ip
            ),
            "inventor_create_assembly": lambda: self.assembly.create_assembly(
                args.get("assembly_name", "Assembly"), args.get("components", []), workstation_ip
            ),
            "inventor_generate_drawing": lambda: self.drawing.generate_drawing(
                args.get("model_path"),
                args.get("views"),
                args.get("sheet_size", "A3"),
                bool(args.get("include_dimensions", True)),
                bool(args.get("export_pdf", True)),
                bool(args.get("export_dxf", True)),
                workstation_ip,
            ),
            "inventor_get_model_properties": lambda: self.validation.get_model_properties(workstation_ip),
            "inventor_validate_geometry": lambda: self.validation.validate_geometry(workstation_ip),
            "inventor_export_step": lambda: self.export.export_file("STEP", args.get("output_name"), workstation_ip),
            "inventor_export_dxf": lambda: self.export.export_file("DXF", args.get("output_name"), workstation_ip),
            "inventor_export_pdf": lambda: self.export.export_file("PDF", args.get("output_name"), workstation_ip),
        }

        handler = dispatch_map.get(tool_name)
        if not handler:
            return InventorOperationResult(
                success=False,
                operation=tool_name,
                provider="unavailable",
                message=f"Unknown Inventor tool: {tool_name}",
                error="UNKNOWN_TOOL",
            )
        return await handler()

    async def _health_result(self, workstation_ip: Optional[str] = None) -> InventorOperationResult:
        health = await self.connection.health_check(workstation_ip)
        return InventorOperationResult(
            success=bool(health.get("online")),
            operation="health_check",
            provider="omnicad_workstation_agent" if health.get("online") else "unavailable",
            message=health.get("message", "Inventor workstation healthy" if health.get("online") else "Offline"),
            data=health,
            workstation_ip=health.get("workstation_ip"),
        )


inventor_client = InventorClient()
