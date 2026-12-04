# INVENTOR_MCP_ANALYSIS.md — Modern CAD Inventor AI MCP Analysis

**Reference Repository:** `https://github.com/Modern-CAD/inventor-ai-mcp-server.git`  
**Inspected Files:** `README.md`, `TOOLS.md`, `EXAMPLES.md`, `LICENSE`

---

## 1. Licensing & Legal Boundaries

- **License Type:** Proprietary commercial software (`Copyright © 2026 ModernCAD Pty Ltd. All rights reserved.`).
- **Public Repository Scope:** The GitHub repository contains only documentation (`README.md`, `TOOLS.md`, `EXAMPLES.md`, `LICENSE`). No source code or binaries are distributed.
- **Compliance Rule:** We **do not** attempt to bypass licensing, reverse-engineer, or reproduce Modern CAD's proprietary .NET 8 server. Instead:
  1. We implement an **independent, original Autodesk Inventor integration layer** using Autodesk Inventor's documented Windows COM API (via `workstation_agent/` + `app/integrations/inventor/`).
  2. We provide an **optional `InventorMCPAdapter`** that can connect to a licensed Modern CAD Inventor AI MCP server (via stdio/HTTP JSON-RPC) if the user supplies a valid commercial installation and configuration.

---

## 2. Reference Architecture & Capabilities Overview

Modern CAD Inventor AI exposes **470 tools across 24 domains** over MCP (`stdio`, JSON-RPC 2.0) backed by a .NET 8 Windows service talking to a running `Inventor.Application` COM instance:

| Domain | Tool Count | Key Capabilities Relevant to OmniCAD |
| :--- | :---: | :--- |
| **Application** | 11 | Connect to Inventor, list instances, status/health check, auto-zoom, execution mode |
| **Documents** | 26 | Create part/assembly/drawing docs, open/save/close/rebuild, list open docs, iProperties |
| **Sketches** | 28 | Create/edit/finish sketch, lines, rectangles, circles, arcs, slots, polygons, dimensions, constraints |
| **Features** | 55 | Extrude, revolve, hole, fillet, chamfer, shell, sweep, loft, patterns (rectangular/circular/mirror), work planes |
| **Assembly** | 56 | Place component, ground, move, constraints/joints, interference check, BOM extraction/export |
| **Drawing** | 65 | Create drawing doc, base/projected/section/detail views, auto-dimension, hole tables, parts lists, title blocks |
| **Export** | 3 | `import_file`, `export_file` (STEP, STL, DXF, PDF), `batch_export` |
| **Analysis & Validation** | 16 | Mass properties, bounding box, wall thickness, draft angles, sharp edges, feature health, design validation |
| **Parameters** | 10 | Get/create/modify user parameters, expressions |
| **Visual** | 8 | Capture screenshot, set view orientation, zoom to fit, visual style |

---

## 3. Capabilities Selected for OmniCAD Integration

### A. Independent OmniCAD Inventor API Adapter (Open, Cross-Platform + Windows COM)
Implemented in `app/integrations/inventor/` and `workstation_agent/inventor_agent.py`:
- **Connection & Health:** `inventor_connect`, `inventor_health_check` (detects Windows COM vs. remote workstation agent HTTP vs. simulation mode).
- **Documents & File I/O:** `inventor_open_document`, `inventor_import_step`, `inventor_export_step`, `inventor_export_dxf`, `inventor_export_pdf`.
- **Part Modelling:** `inventor_create_part`, `inventor_create_sketch`, `inventor_extrude`, `inventor_revolve`, `inventor_create_hole`, `inventor_create_slot`, `inventor_create_fillet`, `inventor_create_chamfer`, `inventor_create_pattern`, `inventor_create_shell`, `inventor_create_work_plane`.
- **Assembly Modelling:** `inventor_create_assembly`, component placement, constraints, hierarchy inspection, BOM generation.
- **Engineering Drawings:** `inventor_generate_drawing` (base/front/top/side/iso views, section/detail views, dimensions, DXF/PDF export).
- **Inspection & Validation:** `inventor_get_model_properties`, `inventor_validate_geometry`.

### B. Optional Commercial Modern CAD MCP Provider
Implemented in `app/integrations/inventor/inventor_mcp_adapter.py`:
- Configurable via `MODERN_CAD_MCP_ENABLED`, `MODERN_CAD_MCP_COMMAND` / `MODERN_CAD_MCP_URL`.
- Translates OmniCAD's `inventor_*` tool calls to MCP JSON-RPC 2.0 `tools/call` requests when a licensed Modern CAD MCP server is configured, falling back to OmniCAD's native Inventor API adapter otherwise.
