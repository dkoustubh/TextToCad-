# ATS AI-Powered Text-to-3D Mechanical CAD Designer
## Complete Technical Architecture & End-to-End Workflow Specification

**Document ID:** ATS-OMNICAD-ARCH-2026-12  
**Project:** ATS Conveyors — OmniCAD AI Mechanical CAD Workbench  
**Target Audience:** Software Architects, AI Engineers, CAD Automation Engineers, Technical IT Management  
**Codebase Root:** `/Users/admin/Desktop/CAD/`

---

## Table of Contents

1. [System Overview](#section-1-system-overview)
2. [End-to-End Workflow (Steps 1–13)](#section-2-end-to-end-workflow)
3. [Complete Architecture Diagrams](#section-3-complete-architecture-diagrams)
4. [Technology Stack](#section-4-technology-stack)
5. [Actual Codebase Mapping](#section-5-actual-codebase-mapping)
6. [Example End-to-End Execution](#section-6-example-end-to-end-execution)
7. [Performance and Resource Flow](#section-7-performance-and-resource-flow)
8. [Failure Handling & Error Recovery](#section-8-failure-handling)
9. [Deployment Architecture (Current vs. Proposed)](#section-9-deployment-architecture)
10. [Final Technical Summary](#section-10-final-technical-summary)

---

## Section 1: System Overview

The **ATS AI-Powered Text-to-3D Mechanical CAD Designer (OmniCAD)** is a full-stack engineering workbench that converts natural-language mechanical descriptions into verified, watertight, ISO 10303 STEP B-Rep 3D CAD solids, interactive WebGL previews, and native Autodesk Inventor `.ipt` / `.iam` documents.

Unlike generic LLM-to-mesh prototypes, OmniCAD enforces **deterministic parametric modeling** and **strict topological validation** at every stage:

- **Frontend & User Interface (`app/static/index.html`, `app/static/app.js`, `app/static/style.css`):** A browser-based engineering workbench featuring a conversational prompt interface, project/version selector, real-time WebSocket stage progress indicator, AST-driven parametric dimension sliders, FEA stress-plot viewer, 2D engineering drawing analyzer, and multi-format download controls.
- **Backend & API Layer (`app/api.py`, `app/pipeline.py`, `app/job_manager.py`):** A FastAPI (`uvicorn`) server on port `9999` exposing REST endpoints (`/api/projects/{project_id}/versions`, `/api/chat`, `/api/generate`, `/api/intent/analyze`, `/mcp`) and WebSocket `/ws/{session_id}` for real-time stage streaming.
- **AI Inference (`app/llm_client.py`, `app/config.py`):** Connects to a local/LAN OpenAI-compatible vLLM server (`http://127.0.0.1:8000/v1` with fallback `http://192.168.11.86:8000/v1`) serving **`google/gemma-4-31B-it`** (and Ollama `:11434` serving `gemma4:31b`) with `temperature=0.1`, `seed=42`, `max_tokens=2400`, `timeout=120.0s`. *(Note: Mistral is referenced in architectural planning documents, but the current codebase exclusively configures and invokes Gemma 4 31B.)*
- **Mechanical Intent Recognition (`app/intent_engine.py`):** `MechanicalIntentEngine` classifies underspecified prompts (e.g., `"Create a metal plate"`) across 20 industrial component categories using `KEYWORD_RULES`, separates user-specified dimensions from provisional defaults, and records explicit engineering assumptions.
- **CAD Planning Agent (`app/schemas.py`, `app/llm_client.py`):** Converts natural-language requests into a structured `CADPlan` Pydantic object containing `tool`, `shape_type`, primary dimensions, `HoleDefinition` lists, `parameters`, `explanation`, and an executable `python_script`.
- **Parametric Component Library (`component_library/catalog.py`):** Provides 20 standardized mechanical component specifications (`COMPONENT_SPECS`) with deterministic `build123d` script generators (`build_component_script()`) and feature trees.
- **Geometry Engine & Kernel (`app/cad_engine.py`):** `CADEngine` executes `build123d >= 0.11.0` scripts against the **OpenCascade (`cadquery-ocp >= 7.9.3.1.1`)** B-Rep kernel, applying compatibility wrappers (`_patched_box`, `_patched_cylinder`, `_patched_slot`, `_compat_polyline`, `_CompatCompound`) and exporting `.step`, `.stl`, `.glb`, and `.py`.
- **Geometry Validation (`app/cad_validator.py`):** `CADValidator.validate_solid_and_step()` verifies solid validity, volume (`> 0 mm³`), surface area, bounding box, face/edge/vertex topology, and performs a full STEP round-trip re-import via `OCP.STEPControl.STEPControl_Reader` and `OCP.BRepCheck.BRepCheck_Analyzer`.
- **Model Storage & Versioning (`app/project_manager.py`):** `ProjectManager` persists versioned artifacts (`v001`, `v002`, ...) under `exports/projects/<project_id>/<version_label>/` alongside `project.json`, `plan.json`, `validation.json`, and `fea_report.json`, with in-memory undo/redo cursor stacks. *(PostgreSQL `DATABASE_URL` and Redis `REDIS_URL` are defined in `app/config.py` for future enterprise scaling but are not active in the current runtime.)*
- **Interactive 3D Visualization (`app/static/app.js`):** Renders exported `.glb` (via `GLTFLoader`) or `.stl` (via `STLLoader`) meshes in Three.js with `OrbitControls`, perspective/orthographic camera toggle, `Raycaster` face selection, and an RGB axis orientation gizmo.
- **STEP / STL / GLB Export & Autodesk Inventor / MCP Integration (`app/mcp_server.py`, `app/integrations/inventor/`, `workstation_agent/`):** Streams ISO STEP and STL files via `/api/projects/{project_id}/versions/{version_label}/files/{file_name}` and dispatches STEP URLs over HTTP to `workstation_agent/inventor_agent.py` (or `.ps1`) on `192.168.11.150:8001` to drive Autodesk Inventor COM automation (`.ipt` / `.iam`), alongside an HTTP JSON-RPC 2.0 MCP server at `POST /mcp`.

![Overall Application Architecture](TECHNICAL_ARCHITECTURE_DIAGRAMS/01_overall_application_architecture.png)

---

## Section 2: End-to-End Workflow

![Text Prompt to 3D Model Workflow](TECHNICAL_ARCHITECTURE_DIAGRAMS/02_text_prompt_to_3d_workflow.png)

### STEP 1 – User Input
The user enters a natural-language mechanical instruction in the workbench chat input (e.g., `"Create an industrial metal mounting plate with four mounting holes."`). In `app/static/app.js`, the UI captures the prompt string, attaches the active `project_id`, `session_id`, and target `workstation_ip`, and dispatches an asynchronous `fetch()` `POST` request to `/api/projects/{projectId}/versions` (or `/api/chat`, which routes directly to `generate_project_version()`).

### STEP 2 – API Request Processing
In `app/api.py`, `generate_project_version(project_id: str, req: ChatRequest)` handles the incoming request:
1. **Request Validation:** FastAPI validates the JSON body against `ChatRequest` (`app/schemas.py`).
2. **Job & Session Context:** Generates a unique `job_id` (`cad_<8-hex-chars>`), resolves `workstation_ip` (default `192.168.11.150`), and extracts `session_id`.
3. **Undo/Redo Interception:** Checks if `req.prompt` is an undo/redo command (`undo`, `redo`, `rollback`) and immediately invokes `project_manager.undo_version()` / `redo_version()` without invoking the CAD pipeline.
4. **Workstation Lock:** Acquires a sequential per-IP lock via `agent_router.acquire_lock(workstation, job_id)`.
5. **Context Routing:** Calls `classify_prompt_intent(req.prompt, has_previous_code=True)` to determine whether the prompt is a follow-up modification; if so, loads `previous_code` and `previous_prompt` from `proj.versions[-1]` (or `context["previous_version"]`).
6. **Pipeline Execution:** Invokes `await pipeline.run(prompt=req.prompt, job_id=job_id, workstation_ip=workstation, context=context)`.

### STEP 3 – AI Inference
In `app/pipeline.py`, `TextToCADPipeline.run()` calls `await llm_client.generate_cad_code(prompt, context)` (`app/llm_client.py`):
1. **Intent Routing:** `classify_prompt_intent()` distinguishes a new standalone design from an iterative modification.
2. **Fast-Path Bypass:** If it is a simple modification or an underspecified prompt with zero explicit dimensions, fast-path engines (`ParametricModifier` or `MechanicalIntentEngine`) resolve it in `< 1 ms` without network latency.
3. **Prompt Construction & System Instructions:** For general/custom prompts with dimensions, `LLMClient` selects `GEMMA_CAD_SYSTEM_PROMPT` (or `MODIFICATION_SYSTEM_PROMPT` for complex edits). The system prompt enforces millimeter units, positive dimensions, `import build123d as bd`, `with bd.BuildPart() as part:`, `model = part.part`, and strict JSON output (`explanation`, `parameters`, `shape_type`, `python_code`).
4. **Model Inference:** `_call_vllm()` iterates over `candidate_endpoints` (`http://127.0.0.1:8000/v1`, `http://192.168.11.86:8000/v1`, or Ollama `:11434`) via `httpx.AsyncClient` with `temperature=0.1`, `seed=42`, `max_tokens=2400`.
5. **Structured Extraction:** `_parse_llm_cad_response()` extracts the JSON payload and `python_code` block, falling back to `_synthesize_fallback_script()` if the LLM is unreachable or returns invalid code.

### STEP 4 – Mechanical Intent Recognition
In `app/intent_engine.py`, `MechanicalIntentEngine.analyze(prompt)` classifies natural-language prompts:
- **Component Classification:** `classify_component()` matches the lowercased prompt against 20 ordered `KEYWORD_RULES` (e.g., `"mounting plate"` → `mounting_plate`, `"l-bracket"` → `l_bracket`, `"sprocket"` → `sprocket`, `"conveyor roller"` → `conveyor_roller`).
- **Mechanical Purpose & Category:** Looks up `COMPONENT_SPECS[comp_type]` in `component_library/catalog.py` to attach `category` (e.g., `"plates"`, `"brackets"`, `"rollers"`), `display_name`, and `mechanical_purpose`.
- **Dimension Extraction:** `_extract_named_dims()` uses regex patterns (including `AxBxC` 3D shorthand, `length`, `width`, `thickness`, `height`, `outer_diameter`, `bore_diameter`, `teeth`, `hole_count`, `hole_diameter`) to separate **user-defined dimensions** (`specified_dimensions`) from **missing dimensions** (`assumed_dimensions`).

![AI Inference and Mechanical Intent Recognition](TECHNICAL_ARCHITECTURE_DIAGRAMS/03_ai_inference_and_intent_recognition.png)

### STEP 5 – Dimension Inference
When the user omits measurements (e.g., `"Create a metal mounting plate"`), `MechanicalIntentEngine.analyze()` populates missing parameters from `COMPONENT_SPECS[comp_type]["defaults"]`:
- **Origin of Values:** Every parameter is explicitly tagged in `CADPlan.parameters` under `specified_dimensions` (from user regex/LLM extraction) or `assumed_dimensions` (from `COMPONENT_SPECS` provisional defaults), with human-readable provenance strings in `assumptions`.
- **Mounting Plate Example (`mounting_plate` defaults in `catalog.py`):** `length_mm = 150.0`, `width_mm = 100.0`, `thickness_mm = 6.0`, `hole_count = 0` (or `4` when `"four mounting holes"` is requested), `hole_diameter_mm = 8.0`, `corner_radius_mm = 0.0`.

### STEP 6 – CAD Planning
`MechanicalIntentEngine` or `LLMClient._parse_llm_cad_response()` constructs a `CADPlan` (`app/schemas.py`):

```json
{
  "tool": "intent_engine.parametric",
  "shape_type": "mounting_plate",
  "length_mm": 150.0,
  "width_mm": 100.0,
  "height_mm": 6.0,
  "diameter_mm": null,
  "holes": [],
  "features": [],
  "parameters": {
    "length_mm": 150.0,
    "width_mm": 100.0,
    "thickness_mm": 6.0,
    "hole_count": 4,
    "hole_diameter_mm": 8.0,
    "corner_radius_mm": 0.0,
    "component_type": "mounting_plate",
    "display_name": "Industrial Mounting Plate",
    "specified_dimensions": {"hole_count": 4},
    "assumed_dimensions": {
      "length_mm": 150.0,
      "width_mm": 100.0,
      "thickness_mm": 6.0,
      "hole_diameter_mm": 8.0
    }
  },
  "explanation": "Industrial Mounting Plate — User specified 1 parameter(s); remaining dimensions use provisional defaults."
}
```

Pre-execution checks ensure `python_script` contains `BuildPart`, `BuildSketch`, or `bd.`, and automatically append `model = part.part` if omitted.

![Structured CAD Planning Pipeline](TECHNICAL_ARCHITECTURE_DIAGRAMS/04_structured_cad_planning_pipeline.png)

### STEP 7 – Parametric Component Selection
`component_library/catalog.py` defines **20 reusable industrial templates** in `COMPONENT_SPECS`:
- **Plates & Blocks:** `mounting_plate`, `metal_plate`, `mechanical_block`
- **Brackets & Mounts:** `l_bracket`, `u_bracket`, `conveyor_side_guide`, `sensor_bracket`
- **Rotating & Power Transmission:** `conveyor_roller`, `sprocket`, `drive_shaft`, `bearing_housing`, `pillow_block`, `flange`, `coupling`
- **Structural Frames:** `conveyor_frame`, `structural_support`, `custom_conveyor`
- **Hardware & Accessories:** `spacer`, `bush`, `washer`

`build_component_script(comp_type, merged_params)` injects the merged parameters as top-level Python constants so that `app/parametric.py` (`extract_parameters()`) can later parse them via Python's `ast` module and expose UI sliders.

### STEP 8 – Geometry Generation
In `app/cad_engine.py`, `CADEngine.generate_from_plan(plan, output_id, export_subfolder)` executes the plan:
- **Python / build123d / OpenCascade / OCP Stack:** Python executes the `build123d` DSL inside a controlled namespace (`_execute_python_script()`), which constructs parametric features (`BuildSketch`, `Rectangle`, `Circle`, `SlotOverall`, `Polygon`, `extrude`, `revolve`, `Locations`, `PolarLocations`, `fillet`, `chamfer`, `Mode.ADD`, `Mode.SUBTRACT`, `bd.Compound`) and compiles them into OpenCascade `OCP` `TopoDS_Shape` / `TopoDS_Solid` B-Rep objects.
- **Compatibility Guards:** `app/cad_engine.py` monkeypatches `bd.Box`, `bd.Cylinder`, `bd.SlotOverall`, `bd.Polyline`, `bd.Locations`, and `bd.Compound` to prevent common LLM syntax errors (e.g., negative dimensions, `length` vs `width` keyword swaps, or `None` locations) from crashing OpenCascade.
- **Multi-Format Export:** Calls `bd.export_step()`, `bd.export_stl()`, and `bd.export_gltf(solid_obj, glb_path, binary=True)`, and saves `model.py`.

![build123d / OpenCascade Geometry Generation](TECHNICAL_ARCHITECTURE_DIAGRAMS/05_build123d_opencascade_geometry_generation.png)

### STEP 9 – Geometry Validation
`CADValidator.validate_solid_and_step()` (`app/cad_validator.py`) performs a 2-stage verification:
1. **Native Solid Checks:** Checks `solid_obj.is_valid`, `volume > 0.0`, `surface_area_mm2`, `bounding_box()` (`min/max/size_x/y/z`), `face_count` (`>= 4`), `edge_count`, `vertex_count`, and `solid_count`.
2. **STEP Round-Trip Verification:** Re-imports the exported `.step` file using `OCP.STEPControl.STEPControl_Reader` (`IFSelect_RetDone`), transfers roots, and runs `OCP.BRepCheck.BRepCheck_Analyzer(step_shape).IsValid()` plus `bd.import_step(step_path)` volume comparison (`|volume - step_volume| < 0.1` or `step_volume > 0`).
3. **Closed-Loop Self-Repair:** If validation fails or an exception occurs, `TextToCADPipeline.run()` invokes `llm_client.repair_cad_code()` up to **3 retries**, passing the failed script and full traceback.

![Geometry Validation and Error Recovery](TECHNICAL_ARCHITECTURE_DIAGRAMS/06_geometry_validation_and_error_recovery.png)

### STEP 10 – Model Storage and Versioning
`ProjectManager.add_version()` (`app/project_manager.py`) persists every verified generation:
- **Directory Layout:** `exports/projects/<project_id>/v00N/` containing `model.step`, `model.stl`, `model.glb`, `model.py`, `plan.json`, `validation.json`, `fea_report.json`, and `fea_stress_plot.png`.
- **Project Metadata:** `exports/projects/<project_id>/project.json` stores `ProjectInfo` (`project_id`, `name`, `created_at`, `updated_at`, `current_version`, `versions: List[VersionInfo]`).
- **Undo / Redo:** `undo_version()` and `redo_version()` maintain per-project `_active_cursor` and `_redo_stacks` in memory, allowing instant non-destructive rollback between `v001`, `v002`, etc.

### STEP 11 – 3D Visualization
Once `ChatResponse` returns `glb_url` and `stl_url`, `app/static/app.js` updates the Three.js viewport:
- **Mesh Loading:** Prefers `GLTFLoader` on `model.glb` (falling back to `STLLoader` on `model.stl`) and applies `THREE.MeshStandardMaterial`.
- **Scene & Controls:** Uses `WebGLRenderer` with `PCFSoftShadowMap`, `PerspectiveCamera` / `OrthographicCamera` toggle, `OrbitControls` (orbit, zoom, pan), `GridHelper`, `AxesHelper`, XY/XZ/YZ reference planes, `Raycaster` for face measurement/selection, and a synchronized 3D axis gizmo.

### STEP 12 – Conversational Modification
When the user submits a follow-up prompt (e.g., `"Add four mounting holes"` or `"Increase thickness to 10 mm"`):
1. `generate_project_version()` detects modification intent via `classify_prompt_intent(req.prompt, has_previous_code=True)` and loads `previous_code` from the latest version's `model.py`.
2. **Fast-Path 1 (`ParametricModifier.modify_script()`):** Deterministically updates numeric constants (e.g., `thickness = 10.0`) or injects corner/grid hole patterns in `< 1 ms` without an LLM call.
3. **LLM Modification Fallback:** For complex topological edits, `LLMClient` sends `MODIFICATION_SYSTEM_PROMPT` + `previous_code` to Gemma-4-31B.
4. The updated script is re-executed by `CADEngine`, re-validated by `CADValidator`, saved as `v00(N+1)` by `ProjectManager`, and reloaded in Three.js.

![Conversational Modification Workflow](TECHNICAL_ARCHITECTURE_DIAGRAMS/07_conversational_modification_workflow.png)

### STEP 13 – Final CAD Export
When the user clicks **Export STEP**, **STL**, **GLB**, or **Python**, `app/static/app.js` triggers `downloadCurrentFile(fileName)`, requesting `GET /api/projects/{project_id}/versions/{version_label}/files/{file_name}` (`app/api.py:get_version_file()`), which streams the validated file with appropriate MIME types (`application/step`, `model/stl`, `model/gltf-binary`, `text/plain`). For Autodesk Inventor, `auto_push_to_inventor()` or `POST /api/projects/{project_id}/versions/{version_label}/inventor` dispatches the STEP URL to `192.168.11.150:8001` for native `.ipt` / `.iam` import.

![Frontend Visualization and Export Workflow](TECHNICAL_ARCHITECTURE_DIAGRAMS/08_frontend_visualization_and_export_workflow.png)

---

## Section 3: Complete Architecture Diagrams

All 10 high-resolution architecture and workflow diagrams have been generated and stored in `/Users/admin/Desktop/CAD/TECHNICAL_ARCHITECTURE_DIAGRAMS/`:

1. `01_overall_application_architecture.png` — Overall application architecture
2. `02_text_prompt_to_3d_workflow.png` — Text prompt to 3D model workflow (Steps 1–13)
3. `03_ai_inference_and_intent_recognition.png` — AI inference and mechanical intent recognition
4. `04_structured_cad_planning_pipeline.png` — Structured CAD planning pipeline
5. `05_build123d_opencascade_geometry_generation.png` — build123d / OpenCascade geometry generation
6. `06_geometry_validation_and_error_recovery.png` — Geometry validation and error recovery
7. `07_conversational_modification_workflow.png` — Conversational modification workflow
8. `08_frontend_visualization_and_export_workflow.png` — Frontend visualization and export workflow
9. `09_complete_deployment_architecture.png` — Complete deployment architecture (Current vs. Proposed)
10. `10_external_integrations_and_data_flow.png` — External integrations and data flow

---

## Section 4: Technology Stack

| Layer | Actual Technology Implemented | Responsibility |
| :--- | :--- | :--- |
| **Frontend** | Vanilla JS (ES Modules), HTML5, CSS3 (`app/static/index.html`, `app.js`, `style.css`) | Chat UI, parametric sliders, version history, WebSocket client, file downloads |
| **Backend** | Python 3, FastAPI (`>=0.115.0`), Uvicorn (`>=0.34.0`), Pydantic v2 (`>=2.10.0`), `httpx` | REST API, WebSocket stage streaming, pipeline orchestration, sequential agent locking |
| **AI Inference** | `google/gemma-4-31B-it` via vLLM (`:8000`) & `gemma4:31b` via Ollama (`:11434`) *(Mistral not implemented)* | Mechanical reasoning, `build123d` Python synthesis, self-repair *(temp=0.1, seed=42)* |
| **CAD Planning** | `MechanicalIntentEngine`, `ParametricModifier`, `CADPlan` (`app/intent_engine.py`, `llm_client.py`, `schemas.py`) | Intent classification, provisional dimension inference, AST/regex modification, JSON schema |
| **Parametric Library** | `component_library/catalog.py` (`COMPONENT_SPECS`, 20 categories) | Standardized industrial templates & deterministic `build123d` script generators |
| **Geometry Engine** | `build123d >= 0.11.0` (`app/cad_engine.py`) | Parametric sketches, extrusions, boolean cuts, fillets, chamfers, `Compound` assemblies |
| **Geometry Kernel** | OpenCascade (`cadquery-ocp >= 7.9.3.1.1`) + `BRepCheck_Analyzer` + `STEPControl_Reader` | Exact B-Rep solid modeling, topological validity checks, STEP round-trip verification |
| **Visualization** | Three.js (`GLTFLoader`, `STLLoader`, `OrbitControls`, `Raycaster`) | Interactive 3D WebGL viewport, camera modes, face inspection, axis gizmo |
| **Storage** | Local File System (`ProjectManager` -> `exports/projects/<id>/v00N/`) *(PostgreSQL/Redis config-only)* | Versioned `.step`, `.stl`, `.glb`, `.py`, `plan.json`, `validation.json`, `fea_report.json` |
| **Export & FEA** | `bd.export_step()`, `export_stl()`, `export_gltf()`, `FEAEngine` (`scipy`, `numpy`) | ISO 10303 STEP, STL, GLB, Python export + baseline structural FEA stress plots |
| **Integration** | `MCPToolRegistry` (`POST /mcp`), `InventorClient`, `workstation_agent` (`pywin32` COM), OpenWebUI tool | JSON-RPC 2.0 MCP tools, Autodesk Inventor `.ipt`/`.iam`/`.idw` automation on `192.168.11.150:8001` |

---

## Section 5: Actual Codebase Mapping

| Workflow Stage | Source File | Module / Class | Function / Method | Input | Output | Key Dependencies | Internal Processing |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Frontend Input** | `app/static/app.js` | `OmniCADApp` | `sendPrompt()` / `fetch()` | User text, `project_id`, `session_id` | HTTP `POST` to `/api/projects/{id}/versions` | Browser `fetch`, `WebSocket` | Captures prompt, disables input, listens on `/ws/{session_id}` |
| **API Routing** | `app/api.py` | FastAPI `app` | `generate_project_version()` | `project_id`, `ChatRequest` | `ChatResponse` | `agent_router`, `pipeline`, `project_manager` | Handles undo/redo, acquires lock, injects `previous_code`, runs pipeline |
| **Intent & Fast-Path** | `app/intent_engine.py` | `MechanicalIntentEngine` | `analyze()`, `classify_component()` | `prompt: str` | `MechanicalIntentResult` (`CADPlan`) | `COMPONENT_SPECS`, `re` | Matches 20 `KEYWORD_RULES`, extracts named dims, merges defaults |
| **AI Inference** | `app/llm_client.py` | `LLMClient` | `generate_cad_code()`, `_call_vllm()` | `prompt`, `context` | `(CADPlan, py_code)` | `httpx`, `ParametricModifier`, `intent_engine` | Routes Fast-Path 1/2, calls vLLM/Ollama, parses JSON or fallback |
| **AST Parameters** | `app/parametric.py` | Module functions | `extract_parameters()`, `apply_parameters()` | `python_script` | `List[ParamDefinition]`, updated script | Python `ast` | Parses top-level numeric constants for zero-LLM UI sliders |
| **Pipeline & Repair** | `app/pipeline.py` | `TextToCADPipeline` | `run()` | `prompt`, `job_id`, `context` | `PipelineResult` | `llm_client`, `cad_engine` | Executes `generate_from_plan()` with up to 3 `repair_cad_code()` retries |
| **Geometry Gen** | `app/cad_engine.py` | `CADEngine` | `generate_from_plan()`, `_execute_python_script()` | `CADPlan`, `output_id` | `(solid_obj, CADValidationReport)` | `build123d`, `OCP`, `cad_validator` | Runs script with patched `bd` wrappers; exports STEP, STL, GLB, PY |
| **Validation** | `app/cad_validator.py` | `CADValidator` | `validate_solid_and_step()` | `solid_obj`, `step_path` | `CADValidationReport` | `OCP.BRepCheck`, `STEPControl_Reader` | Checks volume/bbox/faces, re-imports STEP, runs `BRepCheck_Analyzer` |
| **Storage & Undo** | `app/project_manager.py` | `ProjectManager` | `add_version()`, `undo_version()`, `redo_version()` | `project_id`, `plan`, `validation` | `VersionInfo` | `json`, `shutil`, `FEAEngine` | Copies artifacts to `v00N/`, computes FEA baseline, updates `project.json` |
| **3D Preview** | `app/static/app.js` | `OmniCADApp` | `loadModel()` | `glb_url` / `stl_url` | WebGL 3D mesh | `Three.js`, `GLTFLoader`, `STLLoader` | Loads binary GLB/STL, centers camera, enables `OrbitControls` & `Raycaster` |
| **Export & MCP** | `app/api.py`, `app/mcp_server.py` | `MCPToolRegistry`, `InventorClient` | `get_version_file()`, `mcp_jsonrpc()`, `dispatch_version_to_inventor()` | `project_id`, `version_label`, `file_name` | `FileResponse` / `InventorDispatchResponse` | `httpx`, `inventor_client` | Streams STEP/STL/GLB or dispatches STEP URL to `192.168.11.150:8001` |

---

## Section 6: Example End-to-End Execution

### 6.1 Initial Creation: `"Create a metal mounting plate."`

1. **Original Input:** `"Create a metal mounting plate."`
2. **API Request:** `POST /api/projects/proj_default/versions` with `{"prompt": "Create a metal mounting plate.", "session_id": "global"}`.
3. **AI Interpretation:** `classify_prompt_intent()` returns `(is_new_design=True, is_mod=False)`. `ParametricModifier.parse_units_in_text()` finds `0` explicit dimensions, triggering **Fast-Path 2 (`MechanicalIntentEngine`)**.
4. **Component Classification:** `classify_component()` matches `"mounting plate"` → `component_type = "mounting_plate"`, category `"plates"`.
5. **Default Parameter Selection:** `COMPONENT_SPECS["mounting_plate"]["defaults"]` supplies `length_mm=150.0`, `width_mm=100.0`, `thickness_mm=6.0`, `hole_count=0`, `hole_diameter_mm=8.0`, `corner_radius_mm=0.0`.
6. **Structured CAD JSON:** `CADPlan` is created with `tool="intent_engine.parametric"`, `shape_type="mounting_plate"`, and `python_script` containing `bd.Box(150.0, 100.0, 6.0)`.
7. **Geometry Generation:** `CADEngine._execute_python_script()` builds the `150 × 100 × 6 mm` solid in OpenCascade and exports `model.step`, `model.stl`, `model.glb`, and `model.py`.
8. **Validation Results:** `CADValidator` verifies `is_valid=True`, `is_solid=True`, `volume_mm3=90000.0`, `bounding_box=150.0 × 100.0 × 6.0 mm`, `face_count=6`, `edge_count=12`, `brep_check_status=True`, `step_import_verified=True`.
9. **Model Preview:** `ProjectManager` saves `v001`; Three.js `GLTFLoader` renders `model.glb` in the viewport.
10. **STEP Export:** Available at `/api/projects/proj_default/versions/v001/files/model.step`.

![Plate Demo Screenshot](PROJECT_EVIDENCE/cad_demo_1_plate.png)

### 6.2 Conversational Modification: `"Add four 8 mm mounting holes and increase thickness to 10 mm."`

1. **Context Retrieval:** `generate_project_version()` detects modification intent (`"add four ... holes"`, `"increase thickness"`), loads `v001`'s `model.py` into `context["previous_code"]`.
2. **Fast-Path 1 (`ParametricModifier.modify_script()`):** Parses `thickness = 6.0` → updates to `10.0`, and injects 4 corner hole subtractions (`diameter = 8.0 mm`, `mode=bd.Mode.SUBTRACT`) into the `BuildPart` block in `< 1 ms`.
3. **Regeneration & Validation:** `CADEngine` rebuilds the `150 × 100 × 10 mm` plate with 4 through-holes (`volume_mm3 ≈ 147989.38 mm³`, `face_count = 10`), `CADValidator` passes `BRepCheck_Analyzer` and STEP re-import, and `ProjectManager` stores `v002`.

![Conversational Progression](PROJECT_EVIDENCE/cad_conv_progression.png)

### 6.3 Verified Benchmark Evidence (`benchmark/CAD_BENCHMARK_REPORT.md`)
Across 10 standardized industrial CAD tests (30 independent runs) using `google/gemma-4-31B-it` (`temperature=0.1`, `seed=42`):
- **Overall Score:** Improved from **53.26%** (baseline) to **94.03%** (post-fix, **+40.77%** gain), with **7 / 10 tests (21 / 30 runs)** passing 100% of geometric and topological checks.
- **Verified Passing Parts:** Chain Sprocket (`96.67%`, `99.875 × 99.875 × 8.0 mm`), Conveyor Roller (`100.00%`, 4 solids), Bearing Housing (`100.00%`), Side Guide Bracket (`100.00%`), Stepped Shaft (`100.00%`), Circular Flange (`100.00%`), Pillow Block (`100.00%`).

![Benchmark Before and After](PROJECT_EVIDENCE/chart_benchmark_before_after.png)

---

## Section 7: Performance and Resource Flow

- **GPU Inference Location:** `google/gemma-4-31B-it` runs on an external/local **vLLM** server (`127.0.0.1:8000/v1` or LAN GPU host `192.168.11.86:8000/v1`), with an Ollama fallback (`:11434`, `gemma4:31b`). Inference is **not** executed inside the FastAPI Python process. *(Mistral is not configured in `app/config.py` or `app/llm_client.py`.)*
- **Observed Inference & Pipeline Timings (from `benchmark/v2_gemma_summary.json` & `app/llm_client.py`):**
  - **Deterministic Fast-Paths (`ParametricModifier` / `MechanicalIntentEngine`):** `< 1 ms` LLM time (zero network round-trip).
  - **Full Gemma-4-31B + OpenCascade Generation:** For `CAD-001` (20-tooth Industrial Chain Sprocket, 90 faces, 264 edges), total end-to-end `duration_ms` was **`8,988.08 ms` (~9.0 s)** in `attempt-01`, including LLM synthesis, `build123d`/OCP B-Rep construction, STEP/STL/GLB export, and STEP round-trip `BRepCheck_Analyzer` validation.
  - **LLM Timeout Budget:** `LLM_TIMEOUT_SECONDS = 120.0s`, `max_tokens = 2400`.
- **CPU & Memory during Geometry Generation:** OpenCascade (`cadquery-ocp 7.9`) and `build123d` execute synchronously on the FastAPI host CPU. Simple plates/brackets require negligible RAM (`< 100 MB` per job), while multi-solid assemblies and tessellation (`export_stl` / `export_gltf`) are CPU-bound during mesh triangulation.
- **API Communication & Storage:** Frontend-backend uses JSON REST + WebSocket (`/ws/{session_id}`). Artifacts are stored locally on disk under `exports/projects/<project_id>/v00N/`.
- **Browser Rendering:** Three.js renders binary `.glb` meshes on the client GPU via WebGL (`PCFSoftShadowMap`, `OrbitControls`).

---

## Section 8: Failure Handling

| Failure Scenario | Detection Mechanism | Recovery / Fallback Behavior |
| :--- | :--- | :--- |
| **AI returns invalid JSON / syntax** | `json.loads()` exception or missing `BuildPart`/`bd.` in `_parse_llm_cad_response()` | Extracts fenced ` ```python ` block; if still invalid, invokes `ParametricModifier` (if mod) or `_synthesize_fallback_script()` |
| **Component recognition fails** | `MechanicalIntentEngine.classify_component()` returns `None` | Bypasses Fast-Path 2 and routes prompt directly to `Gemma-4-31B-it` (`GEMMA_CAD_SYSTEM_PROMPT`) |
| **Dimensions are missing** | `len(parse_units_in_text(prompt)) == 0` | `MechanicalIntentEngine` injects provisional engineering defaults from `COMPONENT_SPECS` and logs `assumptions` |
| **Geometry generation fails** | Python/OCP exception in `_execute_python_script()` | `TextToCADPipeline.run()` captures traceback and invokes `llm_client.repair_cad_code()` (up to **3 retries**) |
| **OpenCascade invalid topology** | `BRepCheck_Analyzer.IsValid() == False` or `volume <= 0` | Triggers the same 3-retry `repair_cad_code()` loop with validation failure message |
| **STEP export / re-import fails** | `STEPControl_Reader.ReadFile() != IFSelect_RetDone` or `FileNotFoundError` | Marks `step_import_verified=False`, triggers repair loop; returns `PipelineResult(success=False)` if all 3 retries fail |
| **Browser preview fails** | Missing `glb_url` or `GLTFLoader` error in `app/static/app.js` | Falls back to `STLLoader` (`model.stl`); STEP/PY downloads remain available |
| **Inference server unavailable** | `httpx` timeout (`120s`) or `ConnectError` across `candidate_endpoints` | `_call_vllm()` returns `""`, triggering deterministic `_synthesize_fallback_script()` for standard ATS components |

---

## Section 9: Deployment Architecture

![Deployment Architecture](TECHNICAL_ARCHITECTURE_DIAGRAMS/09_complete_deployment_architecture.png)

![External Integrations and Data Flow](TECHNICAL_ARCHITECTURE_DIAGRAMS/10_external_integrations_and_data_flow.png)

### Current Implemented Deployment (Local / Engineering LAN)
- **Workbench Server (`0.0.0.0:9999`):** Runs FastAPI + `build123d` + OpenCascade 7.9 + `ProjectManager` (file-system JSON/artifacts) + `JobManager` (in-memory async tasks) + `AgentRouter` (in-memory workstation locks).
- **AI Inference Node (`127.0.0.1:8000` or `192.168.11.86:8000`):** Runs vLLM serving `google/gemma-4-31B-it` over HTTP OpenAI-compatible API.
- **Windows CAD Workstation (`192.168.11.150:8001`):** Runs `workstation_agent/inventor_agent.py` (or `inventor_agent.ps1`), receiving `POST /api/inventor/open` with the workbench STEP URL, downloading `model.step`, and driving active Autodesk Inventor via `pywin32` COM to save `.ipt` / `.iam` / `.idw`.
- **MCP & OpenWebUI:** `POST /mcp` exposes 11+ Inventor tools via JSON-RPC 2.0 (`app/mcp_server.py`); `openwebui_tools/omnicad_tool.py` bridges OpenWebUI chats to `/api/chat`.

### Proposed Future Enterprise Deployment (Configured / Planned)
- **PostgreSQL (`192.168.11.86:5432`) & Redis (`192.168.11.86:6380`):** Connection strings (`DATABASE_URL`, `REDIS_URL`) and drivers (`asyncpg`, `SQLAlchemy`, `redis`) are present in `app/config.py` and `requirements.txt`, but not yet wired into `ProjectManager` or `JobManager`.
- **Modern CAD Commercial MCP:** `MODERN_CAD_MCP_ENABLED` (`False` by default) in `app/config.py` and `InventorMCPAdapter` in `app/integrations/inventor/` allow future pluggable commercial MCP routing.
- **Multi-Model Router (Gemma 31B + Mistral):** Planned expansion for specialized reasoning/coding fallback.

---

## Section 10: Final Technical Summary

1. **Complete System Workflow:** User prompt (`app.js`) → FastAPI (`api.py`) → Intent/Parametric Fast-Path or `Gemma-4-31B-it` (`llm_client.py`) → `CADPlan` (`schemas.py`) → `build123d` / OpenCascade 7.9 (`cad_engine.py`) → `BRepCheck_Analyzer` + STEP round-trip (`cad_validator.py`) → 3-retry self-repair (`pipeline.py`) → Versioned storage + FEA (`project_manager.py`) → Three.js WebGL preview & STEP/STL/Inventor export.
2. **AI vs. CAD Engine Responsibilities:** AI (`Gemma-4-31B-it`, `MechanicalIntentEngine`) handles semantic interpretation, provisional dimension inference, and `build123d` script synthesis/repair. The CAD engine (`build123d` + OpenCascade) owns exact B-Rep geometry construction, boolean operations, tessellation, and mathematical manifold validation.
3. **Current Limitations:** File-system JSON storage (no active DB transactions yet), in-memory undo/redo and job queues, single-model LLM configuration (Gemma 4 31B only), and occasional LLM script failures on complex multi-member `Compound` assemblies (e.g., `CAD-008` in benchmark).
4. **Future Architecture Improvements:** Activating PostgreSQL + Redis persistence, expanding `COMPONENT_SPECS` for multi-member frames, enabling `MODERN_CAD_MCP_ENABLED`, and adding multi-model LLM routing.
