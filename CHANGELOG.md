# CHANGELOG.md — `feature/inventor-ai-integration`

## Added
- **2D Drawing Intelligence Engine** (`app/drawing_intelligence.py`): Multi-stage DXF, PNG/JPG, and PDF drawing preprocessing, dimension/tolerance parsing, hole/slot/rectangle/fillet/centerline extraction, multi-view correlation, and `StructuredCADPlan` synthesis.
- **Drawing-to-3D Validation Engine** (`app/drawing_validator.py`): Compares 2D extracted features/dimensions against reconstructed 3D OpenCascade B-Rep solids and reports missing features, dimension deltas, and heuristic confidence.
- **Autodesk Inventor Integration Layer** (`app/integrations/inventor/`): Modular client, connection manager, document/geometry/assembly/drawing/export/validation services, and optional `InventorMCPAdapter` for licensed Modern CAD MCP servers.
- **Workstation Agent Command Bridge** (`workstation_agent/inventor_agent.py`): Added `POST /api/inventor/command` and expanded `/health` capabilities.
- **MCP Server & Tool Registry** (`app/mcp_server.py`): Exposed 17 `inventor_*` tools via `/mcp/tools` and `POST /mcp` JSON-RPC 2.0.
- **Background Job Queue & Audit Log** (`app/job_manager.py`): Async job execution, progress tracking, cancellation, and `/api/jobs` + `/api/audit` endpoints.
- **Frontend Upgrades** (`app/static/index.html`, `app.js`, `style.css`): Added `2D Drawing` tab, `Inventor` control panel, and `Compare 2D/3D` side-by-side viewport mode.
- **Automated Tests** (`tests/test_drawing_intelligence_and_mcp.py`): Tests for drawing preprocessing, dimension extraction, hole detection, 3D reconstruction, validation, mocked Inventor integration, MCP tools, and job queue.
- **Documentation**: `PROJECT_AUDIT.md`, `INVENTOR_MCP_ANALYSIS.md`, `INVENTOR_INTEGRATION.md`, `ARCHITECTURE.md`, `INSTALLATION.md`, `TESTING_REPORT.md`, `CHANGELOG.md`.

## Changed
- `app/config.py`: Migrated to Pydantic v2 `ConfigDict` and added optional Modern CAD MCP and `WORKBENCH_PUBLIC_HOST` settings.
- `app/cad_engine.py`: Added slot and rectangular cutout reconstruction in `_build_box`.
- `app/api.py`: Added `/api/drawings/analyze`, `/api/inventor/*`, `/mcp`, `/mcp/tools`, `/api/jobs/*`, and `/api/audit`.
