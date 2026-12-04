# INVENTOR_INTEGRATION.md — Autodesk Inventor Integration Guide

## 1. Architecture Overview

OmniCAD integrates with Autodesk Inventor through a modular, optional integration layer located in `app/integrations/inventor/`:

| Module | Purpose |
| :--- | :--- |
| `inventor_config.py` | Runtime configuration (`InventorConfig`) and `InventorOperationResult` schema |
| `inventor_connection.py` | Cross-platform connection manager, health monitoring, execution logs, Windows COM detection |
| `inventor_mcp_adapter.py` | Optional JSON-RPC 2.0 adapter for a commercially licensed Modern CAD Inventor AI MCP server |
| `inventor_client.py` | Unified `InventorClient` facade routing between MCP provider and Windows Workstation Agent |
| `inventor_document.py` | Document lifecycle (`open_document`, `create_part`, `create_assembly`, `list_open_documents`, `save_document`) |
| `inventor_geometry.py` | Native part modeling (`create_sketch`, `extrude`, `revolve`, `create_hole`, `create_slot`, `create_fillet`, `create_chamfer`, `create_pattern`, `create_shell`, `create_work_plane`) |
| `inventor_assembly.py` | Assembly placement, constraints, and BOM extraction |
| `inventor_drawing.py` | 2D engineering drawing generation (`.idw`, orthographic/isometric views, PDF/DXF export) |
| `inventor_export.py` | STEP import (`POST /api/inventor/open`) and STEP/DXF/PDF export |
| `inventor_validation.py` | Mass properties and Inventor geometry validation |

## 2. Cross-Platform Execution Model

- **macOS / Linux Backend (`app/api.py`):** Never invokes Windows COM locally. Communicates with the Windows CAD workstation (`192.168.11.150:8001`) over HTTP.
- **Windows Workstation Agent (`workstation_agent/inventor_agent.py`):** Runs natively on Windows with `pywin32` (`win32com.client` / `pythoncom`) and bridges HTTP requests to `Inventor.Application`.
- **Optional Modern CAD MCP Provider:** Set `MODERN_CAD_MCP_ENABLED=true` and `MODERN_CAD_MCP_URL` (or `MODERN_CAD_MCP_COMMAND`) in `.env` when a licensed commercial Modern CAD Inventor AI MCP server is available.

## 3. Commercial Licensing Notice

Modern CAD Inventor AI (`https://github.com/Modern-CAD/inventor-ai-mcp-server`) is proprietary commercial software. OmniCAD's native Inventor integration uses only Autodesk Inventor's documented COM API and does not include or redistribute Modern CAD's proprietary binaries.
