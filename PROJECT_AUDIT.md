# PROJECT_AUDIT.md — Existing OmniCAD Project Technical Audit

**Audit Date:** 2026-12-03  
**Base Branch:** `OmniCAD-with-OpenWebUI-Tool`  
**Target Branch:** `feature/inventor-ai-integration`  
**Test Baseline:** 50/50 existing `pytest` tests passing (`18.13s`).

---

## 1. Executive Summary

OmniCAD is a functional Text-to-CAD Workbench built on **FastAPI**, **Gemma 4 31B** (`google/gemma-4-31B-it` via vLLM), **build123d 0.11 / OpenCascade 7.9**, **Three.js**, and a **Windows COM Workstation Agent** for Autodesk Inventor. It converts natural-language prompts into parametric 3D B-Rep solids, validates STEP exports, runs Fast FEA stress checks, and dispatches STEP files to a Windows workstation (`192.168.11.150:8001`) to open as `.ipt` / `.iam` files in Inventor.

However, the platform currently lacks **2D engineering drawing ingestion & intelligence** (PDF/DXF/image preprocessing, multi-view CV/OCR feature extraction, structured CAD plan validation), **Drawing-to-3D verification**, **rich Autodesk Inventor automation** (native sketches, features, assemblies, 2D drawings, DXF/PDF export), **standardized MCP tool exposure**, **async job queue management**, and **frontend engineering panels** for Inventor control and 2D-to-3D comparison.

---

## 2. Existing Architecture Inventory

| Module | File Path | Responsibility & Status |
| :--- | :--- | :--- |
| **Configuration** | `app/config.py` | Pydantic `Settings` (`HOST`, `PORT=9999`, `VLLM_API_BASE`, `VLLM_MODEL`, `FALLBACK_VLLM_ENDPOINTS`, `DEFAULT_WORKSTATION_IP=192.168.11.150`, `INVENTOR_AGENT_PORT=8001`, `EXPORT_DIR`, `STATIC_DIR`). |
| **API Server** | `app/api.py` | FastAPI app with `/health`, `/api/status`, `/api/agents`, `/api/projects/**`, `/api/projects/{id}/versions/{label}/parameters`, `/api/projects/{id}/versions/{label}/fea`, `/api/inventor/status`, `/api/projects/{id}/versions/{label}/inventor`, `/api/generate`, `/api/chat`, WebSocket `/ws/{session_id}`. |
| **Pipeline** | `app/pipeline.py` | `TextToCADPipeline.run()` — orchestrates LLM code generation, `cad_engine.generate_from_plan()`, and up to 3 LLM self-repair retries. |
| **LLM Client** | `app/llm_client.py` | Connects to vLLM (`google/gemma-4-31B-it`) with fallback endpoints; includes `classify_prompt_intent()`, `generate_cad_code()`, `repair_cad_code()`, and deterministic fallback synthesizers for 15+ conveyor/mechanical parts. |
| **CAD Engine** | `app/cad_engine.py` | Executes `build123d` scripts with resilient monkeypatches (`_PatchedLocation`, `_patched_rect`, `_patched_circle`, `_patched_slot`, `_patched_box`, `_patched_cylinder`), exports `.step`, `.stl`, `.glb` (via `trimesh`), and `.py`. |
| **CAD Validator** | `app/cad_validator.py` | `CADValidator.validate_solid_and_step()` using OpenCascade `BRepCheck_Analyzer`, `STEPControl_Reader`, volume/area/BBox/face/edge/vertex/solid count checks. |
| **Parametric Engine** | `app/parametric.py` | AST-based parameter extraction & zero-LLM parametric rebuild (`extract_parameters`, `apply_parameters_to_plan`). |
| **FEA Engine** | `app/fea_engine.py` | Fast analytical FEA stress, deflection, mass, Factor of Safety, and contour plot generation (`fea_stress_plot.png`). |
| **Project Manager** | `app/project_manager.py` | File-backed project & version history (`v001`, `v002`, ...) under `exports/`. |
| **Agent Router** | `app/agent_router.py` | Registry and per-IP sequential lock for Autodesk workstation agents (`mech-pc-150`). |
| **Workstation Agent** | `workstation_agent/inventor_agent.py`, `inventor_agent.ps1` | Windows COM FastAPI bridge on port 8001. Supports `/health`, `/api/inventor/open` (STEP → `.ipt`/`.iam`), `/api/inventor/download/{filename}`. Includes non-Windows simulation fallback. |
| **OpenWebUI Tool** | `openwebui_tools/omnicad_tool.py` | OpenWebUI `Tools` class wrapping `/api/chat`, `/fea`, and Inventor workstation sync. |
| **Frontend** | `app/static/index.html`, `app.js`, `style.css` | 3-column Three.js workbench with Project Explorer, 3D Viewport, Parametric Sliders, FEA panel, and Chat/Prompt bar. |

---

## 3. Identified Gaps, Bugs & Technical Debt

1. **No 2D Drawing Ingestion or Intelligence Engine**:
   - No support for uploading PDF, DXF, or PNG/JPG engineering drawings.
   - No preprocessing (image enhancement, noise removal, line/text/view detection).
   - No geometric feature extraction (circles, holes, slots, rectangles, arcs, fillets, chamfers, centerlines, threads, tolerances) or multi-view reasoning.
   - LLM output is not validated against a strict structured CAD plan schema with confidence scores and unresolved ambiguities before execution.
2. **No Drawing-to-3D Validation Engine**:
   - `CADValidator` only checks B-Rep manifoldness and STEP re-importability. It does not compare extracted 2D drawing features/dimensions against the 3D solid (missing holes, wrong diameters, wrong thickness/extrusion depth, feature count mismatch).
3. **Minimal Autodesk Inventor Integration**:
   - Only STEP-to-IPT/IAM import via `Documents.Open` is implemented in `workstation_agent/inventor_agent.py`.
   - No modular backend Inventor integration layer (`app/integrations/inventor/`).
   - No native part modeling commands (sketch, extrude, revolve, hole, fillet, chamfer, pattern, shell, work planes), assembly constraints/BOM, 2D drawing generation (base/projected/section/detail views, dimensions), or DXF/PDF export.
   - No optional Modern CAD Inventor AI MCP provider adapter.
4. **No Standardized MCP Server / Tool Layer**:
   - Tools are only exposed via an OpenWebUI Python class (`openwebui_tools/omnicad_tool.py`), not via a standard MCP JSON-RPC / tool registry.
5. **Synchronous Request Handling & No Job Queue**:
   - Long-running CAD/drawing/Inventor jobs block HTTP requests; no job queue, cancellation, progress tracking, or audit log.
6. **Frontend Missing Engineering & Comparison Panels**:
   - No dedicated Autodesk Inventor control panel (connection status, health, current doc, Import STEP, Open in Inventor, Generate Drawing, Export STEP/DXF/PDF, logs).
   - No Drawing Intelligence panel (original 2D drawing, detected dimensions, extracted features, AI CAD plan, feature tree, validation report) or Side-by-Side Comparison view.
7. **Minor Code Hygiene**:
   - Pydantic v2 deprecation warning in `app/config.py` (`class Config` instead of `model_config = ConfigDict(...)`).
   - Hardcoded workbench host IP fallback (`192.168.11.86`) in `app/api.py` `auto_push_to_inventor()`.

---

## 4. Preservation Commitments

- All 50 existing tests in `tests/` must continue to pass.
- Existing `app/llm_client.py`, `app/cad_engine.py`, `app/cad_validator.py`, `app/parametric.py`, `app/fea_engine.py`, `app/project_manager.py`, and `exports/` data are preserved intact.
- Original uploaded drawings and CAD files are never overwritten.
