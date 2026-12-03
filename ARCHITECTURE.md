# ARCHITECTURE.md — OmniCAD Platform Architecture

## End-to-End AI CAD & Inventor Pipeline

```
USER UPLOADS 2D DRAWING (.dxf / .png / .jpg / .pdf) OR TEXT PROMPT
        │
        ├─► [2D Drawing Path] app/drawing_intelligence.py
        │     ├── Stage 1: Preprocessing (contrast, denoise, view segmentation)
        │     ├── Stage 2: Feature Extraction (holes, slots, rectangles, fillets, dimensions)
        │     ├── Stage 3: Multi-View Correlation
        │     └── Stage 4: StructuredCADPlan + safe CADPlan
        │
        └─► [Text Prompt Path] app/pipeline.py + app/llm_client.py (Gemma 4 31B)
              └── build123d script synthesis + self-repair loop (up to 3 retries)
        │
        ▼
[3D CAD Kernel] app/cad_engine.py + app/cad_validator.py
  ├── OpenCascade 7.9 / build123d 0.11 B-Rep solid generation
  ├── ISO 10303 STEP, STL, GLB, Python export
  └── BRepCheck_Analyzer + STEP re-import verification
        │
        ▼
[Drawing-to-3D Validation] app/drawing_validator.py
  ├── Overall dimension checks (X, Y, Z)
  ├── Cylindrical B-Rep face vs. expected hole count
  └── Heuristic confidence score + unresolved ambiguities report
        │
        ▼
[Autodesk Inventor & MCP Layer]
  ├── app/mcp_server.py (/mcp JSON-RPC 2.0 & /mcp/tools)
  ├── app/integrations/inventor/ (17+ Inventor tools & services)
  └── workstation_agent/inventor_agent.py (Windows COM port 8001)
        │
        ▼
[Frontend Workbench] app/static/ (Three.js + Inventor + 2D Drawing + Compare 2D/3D)
```

## Async Reliability (`app/job_manager.py`)

Background job submission, progress tracking (`0-100%`), timeouts, cancellation (`POST /api/jobs/{job_id}/cancel`), and structured audit logging (`GET /api/audit`).
