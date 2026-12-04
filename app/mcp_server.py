"""
OmniCAD MCP (Model Context Protocol) Tool Registry & JSON-RPC 2.0 Dispatcher.

Exposes typed Inventor automation tools and OmniCAD drawing/CAD tools over:
1. HTTP JSON-RPC 2.0 (`POST /mcp`)
2. Direct async Python registry (`mcp_registry.list_tools()`, `mcp_registry.call_tool()`)
"""

import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional
from pydantic import BaseModel, Field
from app.integrations.inventor.inventor_client import inventor_client

logger = logging.getLogger(__name__)


class MCPToolDefinition(BaseModel):
    name: str
    description: str
    inputSchema: Dict[str, Any]


class MCPToolRegistry:
    """Central MCP tool registry for OmniCAD and Autodesk Inventor automation."""

    def __init__(self):
        self._tools: Dict[str, MCPToolDefinition] = {}
        self._handlers: Dict[str, Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]]] = {}
        self._register_inventor_tools()

    def register(
        self,
        name: str,
        description: str,
        input_schema: Dict[str, Any],
        handler: Callable[[Dict[str, Any]], Awaitable[Dict[str, Any]]],
    ) -> None:
        self._tools[name] = MCPToolDefinition(
            name=name, description=description, inputSchema=input_schema
        )
        self._handlers[name] = handler

    def list_tools(self) -> List[Dict[str, Any]]:
        return [t.model_dump() for t in self._tools.values()]

    def has_tool(self, name: str) -> bool:
        return name in self._tools

    async def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if name not in self._handlers:
            return {
                "isError": True,
                "content": [{"type": "text", "text": f"Unknown MCP tool: {name}"}],
            }
        try:
            result = await self._handlers[name](arguments or {})
            return {
                "isError": not bool(result.get("success", True)),
                "content": [{"type": "text", "text": result.get("message", "OK")}],
                "structuredContent": result,
            }
        except Exception as exc:
            logger.exception(f"MCP tool '{name}' failed: {exc}")
            return {
                "isError": True,
                "content": [{"type": "text", "text": f"Tool execution error: {exc}"}],
            }

    def _register_inventor_tools(self) -> None:
        ws_prop = {"type": "string", "description": "Optional Windows workstation IP"}

        specs = [
            (
                "inventor_connect",
                "Connect to the Autodesk Inventor workstation agent or local COM session.",
                {"type": "object", "properties": {"workstation_ip": ws_prop}},
            ),
            (
                "inventor_health_check",
                "Check Autodesk Inventor workstation health, version, and open document count.",
                {"type": "object", "properties": {"workstation_ip": ws_prop}},
            ),
            (
                "inventor_open_document",
                "Open an existing .ipt, .iam, or .idw document in Autodesk Inventor.",
                {
                    "type": "object",
                    "properties": {
                        "file_path": {"type": "string", "description": "Path to Inventor document"},
                        "bring_to_front": {"type": "boolean", "default": True},
                        "workstation_ip": ws_prop,
                    },
                    "required": ["file_path"],
                },
            ),
            (
                "inventor_import_step",
                "Download a STEP file from URL and open/convert it in Autodesk Inventor (.ipt or .iam).",
                {
                    "type": "object",
                    "properties": {
                        "step_url": {"type": "string", "description": "HTTP URL to STEP file"},
                        "part_name": {"type": "string", "default": "model"},
                        "create_assembly": {"type": "boolean", "default": False},
                        "bring_to_front": {"type": "boolean", "default": True},
                        "workstation_ip": ws_prop,
                    },
                    "required": ["step_url"],
                },
            ),
            (
                "inventor_create_part",
                "Create a new native Autodesk Inventor Part (.ipt) document.",
                {
                    "type": "object",
                    "properties": {
                        "part_name": {"type": "string", "default": "NewPart"},
                        "units": {"type": "string", "default": "mm"},
                        "workstation_ip": ws_prop,
                    },
                },
            ),
            (
                "inventor_create_sketch",
                "Create a 2D sketch on a reference plane (XY, XZ, YZ) with optional entities.",
                {
                    "type": "object",
                    "properties": {
                        "plane": {"type": "string", "enum": ["XY", "XZ", "YZ"], "default": "XY"},
                        "entities": {"type": "array", "items": {"type": "object"}},
                        "workstation_ip": ws_prop,
                    },
                },
            ),
            (
                "inventor_extrude",
                "Extrude the active sketch profile by distance_mm.",
                {
                    "type": "object",
                    "properties": {
                        "distance_mm": {"type": "number", "description": "Extrusion depth in mm"},
                        "operation": {"type": "string", "enum": ["join", "cut", "intersect"], "default": "join"},
                        "symmetric": {"type": "boolean", "default": False},
                        "workstation_ip": ws_prop,
                    },
                    "required": ["distance_mm"],
                },
            ),
            (
                "inventor_create_hole",
                "Create a drilled hole feature in the active Inventor part.",
                {
                    "type": "object",
                    "properties": {
                        "diameter_mm": {"type": "number"},
                        "x_mm": {"type": "number", "default": 0.0},
                        "y_mm": {"type": "number", "default": 0.0},
                        "depth_mm": {"type": "number"},
                        "through": {"type": "boolean", "default": True},
                        "workstation_ip": ws_prop,
                    },
                    "required": ["diameter_mm"],
                },
            ),
            (
                "inventor_create_fillet",
                "Apply edge fillets to the active Inventor part.",
                {
                    "type": "object",
                    "properties": {
                        "radius_mm": {"type": "number"},
                        "edge_selector": {"type": "string", "default": "all"},
                        "workstation_ip": ws_prop,
                    },
                    "required": ["radius_mm"],
                },
            ),
            (
                "inventor_create_chamfer",
                "Apply edge chamfers to the active Inventor part.",
                {
                    "type": "object",
                    "properties": {
                        "distance_mm": {"type": "number"},
                        "edge_selector": {"type": "string", "default": "all"},
                        "workstation_ip": ws_prop,
                    },
                    "required": ["distance_mm"],
                },
            ),
            (
                "inventor_create_assembly",
                "Create a native Autodesk Inventor Assembly (.iam) document.",
                {
                    "type": "object",
                    "properties": {
                        "assembly_name": {"type": "string", "default": "Assembly"},
                        "components": {"type": "array", "items": {"type": "object"}},
                        "workstation_ip": ws_prop,
                    },
                },
            ),
            (
                "inventor_generate_drawing",
                "Generate a 2D engineering drawing (.idw) with standard orthographic & isometric views.",
                {
                    "type": "object",
                    "properties": {
                        "model_path": {"type": "string"},
                        "views": {"type": "array", "items": {"type": "string"}},
                        "sheet_size": {"type": "string", "default": "A3"},
                        "include_dimensions": {"type": "boolean", "default": True},
                        "export_pdf": {"type": "boolean", "default": True},
                        "export_dxf": {"type": "boolean", "default": True},
                        "workstation_ip": ws_prop,
                    },
                },
            ),
            (
                "inventor_get_model_properties",
                "Retrieve mass, volume, and surface area properties from the active Inventor model.",
                {"type": "object", "properties": {"workstation_ip": ws_prop}},
            ),
            (
                "inventor_validate_geometry",
                "Validate feature health and B-Rep integrity of the active Inventor model.",
                {"type": "object", "properties": {"workstation_ip": ws_prop}},
            ),
            (
                "inventor_export_step",
                "Export the active Inventor model as an ISO 10303 STEP file.",
                {
                    "type": "object",
                    "properties": {
                        "output_name": {"type": "string"},
                        "workstation_ip": ws_prop,
                    },
                },
            ),
            (
                "inventor_export_dxf",
                "Export the active Inventor drawing or flat pattern as DXF.",
                {
                    "type": "object",
                    "properties": {
                        "output_name": {"type": "string"},
                        "workstation_ip": ws_prop,
                    },
                },
            ),
            (
                "inventor_export_pdf",
                "Export the active Inventor engineering drawing as PDF.",
                {
                    "type": "object",
                    "properties": {
                        "output_name": {"type": "string"},
                        "workstation_ip": ws_prop,
                    },
                },
            ),
        ]

        for tool_name, desc, schema in specs:
            async def _handler(args: Dict[str, Any], _tn: str = tool_name) -> Dict[str, Any]:
                ws_ip = args.get("workstation_ip")
                res = await inventor_client.call(_tn, args, workstation_ip=ws_ip)
                return res.model_dump()

            self.register(tool_name, desc, schema, _handler)


mcp_registry = MCPToolRegistry()
