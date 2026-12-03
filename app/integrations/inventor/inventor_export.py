"""Autodesk Inventor STEP/STL/DXF/PDF import and export operations."""

from typing import Optional
import httpx
from app.integrations.inventor.inventor_config import InventorOperationResult
from app.integrations.inventor.inventor_connection import InventorConnectionManager


class InventorExportService:
    """Handles STEP/STL import and STEP/STL/DXF/PDF export via Inventor."""

    def __init__(self, conn: InventorConnectionManager):
        self.conn = conn

    async def import_step(
        self,
        step_url: str,
        part_name: str = "model",
        create_assembly: bool = False,
        bring_to_front: bool = True,
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        """Use the existing /api/inventor/open endpoint for backward-compatible STEP import."""
        target_ip = workstation_ip or self.conn.config.workstation_ip
        agent_url = self.conn.config.get_agent_url(target_ip)
        payload = {
            "step_url": step_url,
            "part_name": part_name,
            "create_assembly": create_assembly,
            "bring_to_front": bring_to_front,
        }
        try:
            async with httpx.AsyncClient(timeout=self.conn.config.timeout_seconds) as client:
                resp = await client.post(f"{agent_url}/api/inventor/open", json=payload)
                if resp.status_code == 200:
                    data = resp.json()
                    self.conn._record_log("import_step", "ok", data.get("message", "Opened in Inventor"))
                    return InventorOperationResult(
                        success=bool(data.get("success", True)),
                        operation="import_step",
                        provider="omnicad_workstation_agent",
                        message=data.get("message", "Imported STEP into Inventor"),
                        data=data,
                        file_path=data.get("file_path"),
                        workstation_ip=target_ip,
                    )
                err = f"HTTP {resp.status_code}: {resp.text}"
                self.conn._record_log("import_step", "error", err)
                return InventorOperationResult(
                    success=False,
                    operation="import_step",
                    provider="omnicad_workstation_agent",
                    message=f"Failed to import STEP: {err}",
                    workstation_ip=target_ip,
                    error=err,
                )
        except Exception as exc:
            msg = f"Could not reach workstation agent at {agent_url}: {exc}"
            self.conn._record_log("import_step", "offline", msg)
            return InventorOperationResult(
                success=False,
                operation="import_step",
                provider="unavailable",
                message=msg,
                workstation_ip=target_ip,
                error=str(exc),
            )

    async def export_file(
        self,
        export_format: str,
        output_name: Optional[str] = None,
        workstation_ip: Optional[str] = None,
    ) -> InventorOperationResult:
        return await self.conn.execute_agent_command(
            f"export_{export_format.lower()}",
            {"format": export_format.upper(), "output_name": output_name},
            workstation_ip=workstation_ip,
        )
