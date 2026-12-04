"""Optional adapter for a licensed Modern CAD Inventor AI MCP server."""

import json
import shlex
import asyncio
import logging
from typing import Any, Dict, Optional
import httpx
from app.integrations.inventor.inventor_config import InventorConfig, InventorOperationResult

logger = logging.getLogger(__name__)

# Mapping from OmniCAD MCP tool names to Modern CAD Inventor AI MCP tool names
OMNICAD_TO_MODERNCAD_TOOL_MAP: Dict[str, str] = {
    "inventor_connect": "connect_to_inventor",
    "inventor_health_check": "get_inventor_status",
    "inventor_open_document": "open_document",
    "inventor_import_step": "import_file",
    "inventor_create_part": "create_part_document",
    "inventor_create_sketch": "create_sketch",
    "inventor_extrude": "create_extrude",
    "inventor_revolve": "create_revolve",
    "inventor_create_hole": "create_hole",
    "inventor_create_fillet": "create_fillet",
    "inventor_create_chamfer": "create_chamfer",
    "inventor_create_assembly": "create_assembly_document",
    "inventor_generate_drawing": "create_drawing_document",
    "inventor_get_model_properties": "get_mass_properties",
    "inventor_validate_geometry": "validate_design",
    "inventor_export_step": "export_file",
    "inventor_export_dxf": "export_file",
    "inventor_export_pdf": "export_file",
}


class InventorMCPAdapter:
    """
    Optional bridge to an external, commercially licensed Modern CAD Inventor AI MCP server.

    Supports HTTP JSON-RPC endpoints or stdio subprocess MCP servers when explicitly enabled
    via MODERN_CAD_MCP_ENABLED=true and configured by the user.
    """

    def __init__(self, config: Optional[InventorConfig] = None):
        self.config = config or InventorConfig()

    def is_configured(self) -> bool:
        return bool(
            self.config.modern_cad_mcp_enabled
            and (self.config.modern_cad_mcp_url or self.config.modern_cad_mcp_command)
        )

    async def call_tool(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> InventorOperationResult:
        if not self.is_configured():
            return InventorOperationResult(
                success=False,
                operation=tool_name,
                provider="modern_cad_mcp",
                message="Modern CAD MCP provider is not enabled or configured.",
                error="MCP_PROVIDER_NOT_CONFIGURED",
            )

        mapped_tool = OMNICAD_TO_MODERNCAD_TOOL_MAP.get(tool_name, tool_name)
        rpc_payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": mapped_tool, "arguments": arguments or {}},
        }

        if self.config.modern_cad_mcp_url:
            try:
                async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
                    resp = await client.post(self.config.modern_cad_mcp_url, json=rpc_payload)
                    if resp.status_code == 200:
                        body = resp.json()
                        if "error" in body:
                            return InventorOperationResult(
                                success=False,
                                operation=tool_name,
                                provider="modern_cad_mcp",
                                message=f"MCP error: {body['error']}",
                                error=str(body["error"]),
                            )
                        return InventorOperationResult(
                            success=True,
                            operation=tool_name,
                            provider="modern_cad_mcp",
                            message=f"Executed {mapped_tool} via Modern CAD MCP",
                            data=body.get("result", {}),
                        )
                    return InventorOperationResult(
                        success=False,
                        operation=tool_name,
                        provider="modern_cad_mcp",
                        message=f"Modern CAD MCP HTTP {resp.status_code}",
                        error=resp.text,
                    )
            except Exception as exc:
                return InventorOperationResult(
                    success=False,
                    operation=tool_name,
                    provider="modern_cad_mcp",
                    message=f"Modern CAD MCP connection failed: {exc}",
                    error=str(exc),
                )

        # Stdio JSON-RPC subprocess mode
        try:
            cmd_parts = shlex.split(self.config.modern_cad_mcp_command or "")
            proc = await asyncio.create_subprocess_exec(
                *cmd_parts,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(
                proc.communicate((json.dumps(rpc_payload) + "\n").encode("utf-8")),
                timeout=self.config.timeout_seconds,
            )
            if proc.returncode != 0:
                return InventorOperationResult(
                    success=False,
                    operation=tool_name,
                    provider="modern_cad_mcp",
                    message="Modern CAD MCP stdio process returned non-zero exit code",
                    error=stderr.decode("utf-8", errors="replace"),
                )
            lines = [ln.strip() for ln in stdout.decode("utf-8", errors="replace").splitlines() if ln.strip()]
            parsed = json.loads(lines[-1]) if lines else {}
            return InventorOperationResult(
                success="error" not in parsed,
                operation=tool_name,
                provider="modern_cad_mcp",
                message=f"Executed {mapped_tool} via Modern CAD MCP stdio",
                data=parsed.get("result", parsed),
                error=str(parsed["error"]) if "error" in parsed else None,
            )
        except Exception as exc:
            return InventorOperationResult(
                success=False,
                operation=tool_name,
                provider="modern_cad_mcp",
                message=f"Modern CAD MCP stdio error: {exc}",
                error=str(exc),
            )
