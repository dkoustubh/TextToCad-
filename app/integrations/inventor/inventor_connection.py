"""Autodesk Inventor connection, health monitoring, and session management."""

import sys
import time
import logging
from collections import deque
from typing import Any, Deque, Dict, List, Optional
import httpx
from app.integrations.inventor.inventor_config import InventorConfig, InventorOperationResult

logger = logging.getLogger(__name__)


class InventorConnectionManager:
    """
    Manages connectivity to Autodesk Inventor.

    On non-Windows hosts (Linux/macOS), Windows COM is never invoked locally;
    all Inventor operations are routed over HTTP to the Windows Workstation Agent
    (port 8001) or to an optional Modern CAD MCP server.
    """

    def __init__(self, config: Optional[InventorConfig] = None):
        self.config = config or InventorConfig()
        self.is_windows = sys.platform.startswith("win")
        self._last_health: Dict[str, Any] = {}
        self._last_checked: float = 0.0
        self._logs: Deque[Dict[str, Any]] = deque(maxlen=100)

    def _record_log(self, operation: str, status: str, detail: str) -> None:
        self._logs.appendleft({
            "timestamp": time.time(),
            "operation": operation,
            "status": status,
            "detail": detail,
        })

    def get_execution_logs(self, limit: int = 30) -> List[Dict[str, Any]]:
        return list(self._logs)[:limit]

    def detect_local_windows_com(self) -> Dict[str, Any]:
        """Detect local Autodesk Inventor COM availability on Windows only."""
        if not self.is_windows:
            return {
                "available": False,
                "reason": f"Local Windows COM is unsupported on {sys.platform}; use remote Windows workstation agent.",
            }
        try:
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            inv = win32com.client.GetActiveObject("Inventor.Application")
            version = getattr(getattr(inv, "SoftwareVersion", None), "DisplayName", "Autodesk Inventor")
            return {
                "available": True,
                "running": True,
                "inventor_version": version,
                "active_documents": inv.Documents.Count,
            }
        except Exception as exc:
            return {
                "available": True,
                "running": False,
                "reason": str(exc),
            }

    async def health_check(self, workstation_ip: Optional[str] = None) -> Dict[str, Any]:
        """Query the Windows Workstation Agent for Inventor health and active session state."""
        target_ip = workstation_ip or self.config.workstation_ip
        agent_url = self.config.get_agent_url(target_ip)
        try:
            async with httpx.AsyncClient(timeout=3.5) as client:
                resp = await client.get(f"{agent_url}/health")
                if resp.status_code == 200:
                    data = resp.json()
                    result = {
                        "online": True,
                        "workstation_ip": target_ip,
                        "agent_url": agent_url,
                        "inventor_connected": bool(data.get("inventor_connected", False)),
                        "inventor_version": data.get("inventor_version", "Unknown"),
                        "active_documents": data.get("active_documents", 0),
                        "platform": data.get("platform", "unknown"),
                        "capabilities": data.get("capabilities", []),
                        "mode": "remote_agent",
                    }
                    self._last_health = result
                    self._last_checked = time.time()
                    self._record_log("health_check", "ok", f"Connected to {target_ip} ({result['inventor_version']})")
                    return result
                msg = f"Workstation agent at {agent_url} is unreachable (HTTP {resp.status_code})"
                self._record_log("health_check", "error", msg)
                return {
                    "online": False,
                    "workstation_ip": target_ip,
                    "agent_url": agent_url,
                    "inventor_connected": False,
                    "inventor_version": None,
                    "active_documents": 0,
                    "mode": "offline",
                    "message": msg,
                }
        except Exception as exc:
            msg = f"Workstation agent at {agent_url} is unreachable: {exc}"
            self._record_log("health_check", "offline", msg)
            return {
                "online": False,
                "workstation_ip": target_ip,
                "agent_url": agent_url,
                "inventor_connected": False,
                "inventor_version": None,
                "active_documents": 0,
                "mode": "offline",
                "message": msg,
            }

    async def connect(self, workstation_ip: Optional[str] = None) -> InventorOperationResult:
        """Verify connectivity to the Inventor Workstation Agent or local Windows COM."""
        health = await self.health_check(workstation_ip)
        if health.get("online"):
            return InventorOperationResult(
                success=True,
                operation="connect",
                provider="omnicad_workstation_agent",
                message=f"Connected to Inventor workstation at {health['workstation_ip']}",
                data=health,
                workstation_ip=health["workstation_ip"],
            )
        return InventorOperationResult(
            success=False,
            operation="connect",
            provider="unavailable",
            message=health.get("message", "Autodesk Inventor workstation is offline"),
            data=health,
            workstation_ip=health.get("workstation_ip"),
            error="WORKSTATION_OFFLINE",
        )

    async def execute_agent_command(
        self,
        command: str,
        payload: Optional[Dict[str, Any]] = None,
        workstation_ip: Optional[str] = None,
        endpoint: str = "/api/inventor/command",
    ) -> InventorOperationResult:
        """Dispatch a structured command to the Windows Workstation Agent."""
        target_ip = workstation_ip or self.config.workstation_ip
        agent_url = self.config.get_agent_url(target_ip)
        body = {"command": command, "params": payload or {}}

        try:
            async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
                resp = await client.post(f"{agent_url}{endpoint}", json=body)
                if resp.status_code == 200:
                    data = resp.json()
                    self._record_log(command, "ok", data.get("message", "Executed"))
                    return InventorOperationResult(
                        success=bool(data.get("success", True)),
                        operation=command,
                        provider="omnicad_workstation_agent",
                        message=data.get("message", f"Executed {command}"),
                        data=data,
                        file_path=data.get("file_path"),
                        workstation_ip=target_ip,
                    )
                err = f"HTTP {resp.status_code}: {resp.text}"
                self._record_log(command, "error", err)
                return InventorOperationResult(
                    success=False,
                    operation=command,
                    provider="omnicad_workstation_agent",
                    message=f"Workstation agent error for {command}",
                    workstation_ip=target_ip,
                    error=err,
                )
        except httpx.ConnectError:
            msg = f"Workstation agent at {agent_url} is unreachable. Start run_inventor_agent.bat on Windows."
            self._record_log(command, "offline", msg)
            return InventorOperationResult(
                success=False,
                operation=command,
                provider="unavailable",
                message=msg,
                workstation_ip=target_ip,
                error="WORKSTATION_UNREACHABLE",
            )
        except Exception as exc:
            msg = f"Failed executing {command} on {target_ip}: {exc}"
            self._record_log(command, "error", msg)
            return InventorOperationResult(
                success=False,
                operation=command,
                provider="omnicad_workstation_agent",
                message=msg,
                workstation_ip=target_ip,
                error=str(exc),
            )
