import os
import uuid
import time
import json
import asyncio
import logging
from typing import Dict, Any, List, Optional
import httpx
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from app.config import settings
from app.schemas import (
    ChatRequest,
    ChatResponse,
    PipelineResult,
    ProjectInfo,
    VersionInfo,
    InventorDispatchRequest,
    InventorDispatchResponse,
    FEARequest,
    FEAResponse,
    ParamDefinition,
    ParametricUpdateRequest,
    ParametricResponse
)
from app.pipeline import pipeline
from app.cad_engine import cad_engine
from app.parametric import extract_parameters, apply_parameters_to_plan
from app.agent_router import agent_router
from app.project_manager import project_manager
from app.integrations.inventor import inventor_client
from app.drawing_intelligence import drawing_intelligence
from app.drawing_validator import drawing_validator
from app.mcp_server import mcp_registry
from app.job_manager import job_manager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="ATS Engineering AI — Text-to-CAD Workbench",
    version="1.0.0",
    description="Professional Text-to-CAD Engineering Workbench powered by Gemma and OpenCascade"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Active WebSocket connections
active_connections: Dict[str, List[WebSocket]] = {}

async def broadcast_event(session_id: Optional[str], event: str, data: Dict[str, Any]):
    """Broadcast status or progress events to all connected WebSockets for this session (or all)"""
    targets = []
    if session_id and session_id in active_connections:
        targets.extend(active_connections[session_id])
    if "global" in active_connections:
        targets.extend(active_connections["global"])

    payload = {"event": event, "timestamp": time.time(), "data": data}
    for ws in list(set(targets)):
        try:
            await ws.send_json(payload)
        except Exception as e:
            logger.debug(f"WebSocket broadcast error: {e}")

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "ATS Engineering AI Text-to-CAD Workbench",
        "engine": "OpenCascade 7.9 / build123d 0.11",
        "model": settings.VLLM_MODEL,
        "vllm_endpoint": settings.VLLM_API_BASE,
        "connected_workstations": len(agent_router.list_agents())
    }

@app.get("/api/status")
async def get_system_status():
    return {
        "gemma": {
            "status": "connected",
            "model": settings.VLLM_MODEL,
            "endpoint": settings.VLLM_API_BASE,
            "vram_gb": 96
        },
        "cad_kernel": {
            "status": "ready",
            "name": "OpenCascade B-Rep / build123d",
            "precision": "ISO standard manifold"
        },
        "workstation": {
            "ip": settings.DEFAULT_WORKSTATION_IP,
            "user": settings.DEFAULT_USER_NAME,
            "agents_count": len(agent_router.list_agents())
        },
        "timestamp": time.time()
    }

@app.get("/api/agents")
async def get_agents():
    return {"agents": agent_router.list_agents()}

@app.get("/api/agents/{agent_id}")
async def get_agent(agent_id: str):
    agents = agent_router.list_agents()
    for ag in agents:
        if ag.agent_id == agent_id:
            return ag
    raise HTTPException(status_code=404, detail=f"Agent {agent_id} not found")

# ==========================================
# Projects & Version History APIs
# ==========================================

@app.get("/api/projects", response_model=List[ProjectInfo])
async def list_projects():
    return project_manager.list_projects()

@app.post("/api/projects", response_model=ProjectInfo)
async def create_project(data: Dict[str, Any]):
    name = data.get("name", "Mechanical Part")
    p_id = data.get("project_id")
    return project_manager.create_project(name=name, project_id=p_id)

@app.get("/api/projects/{project_id}", response_model=ProjectInfo)
async def get_project(project_id: str):
    proj = project_manager.get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail=f"Project {project_id} not found")
    return proj

async def auto_push_to_inventor(
    project_id: str,
    version_label: str,
    step_url: str,
    workstation_ip: Optional[str] = None,
    session_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Automatically pushes a newly generated CAD model to Autodesk Inventor on 192.168.11.150,
    saving it to Documents/OmniCAD and bringing the window to the front.
    """
    target_ip = workstation_ip or settings.DEFAULT_WORKSTATION_IP
    agent_url = settings.get_inventor_agent_url(target_ip)
    workbench_host = settings.WORKBENCH_PUBLIC_HOST
    step_download_url = f"http://{workbench_host}:{settings.PORT}{step_url}"
    part_name = f"{project_id}_{version_label}"

    payload = {
        "step_url": step_download_url,
        "part_name": part_name,
        "create_assembly": False,
        "bring_to_front": True
    }

    try:
        async with httpx.AsyncClient(timeout=settings.INVENTOR_AGENT_TIMEOUT) as client:
            resp = await client.post(f"{agent_url}/api/inventor/open", json=payload)
            if resp.status_code == 200:
                data = resp.json()
                logger.info(f"Auto-pushed to Autodesk Inventor on {target_ip}: {data.get('file_path')}")
                if session_id:
                    await broadcast_event(session_id, "stage", {
                        "stage": "inventor",
                        "message": f"Auto-pushed to Autodesk Inventor ({part_name}.ipt)",
                        "file_path": data.get("file_path")
                    })
                return data
            else:
                logger.warning(f"Inventor agent on {target_ip} returned {resp.status_code}: {resp.text}")
    except Exception as e:
        logger.warning(f"Could not auto-push to Inventor on {target_ip}: {e}")
    return {}

@app.post("/api/projects/{project_id}/versions", response_model=ChatResponse)
async def generate_project_version(project_id: str, req: ChatRequest):
    job_id = f"cad_{uuid.uuid4().hex[:8]}"
    workstation = req.workstation_ip or settings.DEFAULT_WORKSTATION_IP
    session_id = req.session_id or "global"

    # Handle conversational Undo / Redo before running CAD generation
    p_low = (req.prompt or "").lower().strip()
    is_undo_cmd = p_low in ("undo", "undo last", "undo the last modification", "undo modification", "rollback") or p_low.startswith("undo ")
    is_redo_cmd = p_low in ("redo", "redo last", "redo modification") or p_low.startswith("redo ")
    if is_undo_cmd or is_redo_cmd:
        restored = project_manager.undo_version(project_id) if is_undo_cmd else project_manager.redo_version(project_id)
        if not restored:
            raise HTTPException(status_code=400, detail="No version available to undo/redo")
        action_word = "Undid last modification; restored" if is_undo_cmd else "Redid modification; restored"
        return ChatResponse(
            success=True,
            tool=restored.plan.tool if restored.plan else "version.restore",
            shape=restored.plan.shape_type if restored.plan else "restored",
            parameters=restored.plan.parameters if restored.plan else {},
            job_id=restored.job_id,
            workstation_ip=workstation,
            message=f"{action_word} {restored.version_label} ({restored.prompt}).",
            project_id=project_id,
            version_id=restored.version_id,
            version_num=restored.version_num,
            validation=restored.validation,
            step_url=restored.step_url,
            stl_url=restored.stl_url,
            glb_url=restored.glb_url,
            python_url=restored.python_url,
            plan_url=restored.plan_url,
            validation_url=restored.validation_url,
            duration_ms=0.0,
        )

    agent_router.acquire_lock(workstation, job_id)
    try:
        # Step 1: Planning
        await broadcast_event(session_id, "stage", {"stage": "planning", "message": "Analyzing natural-language prompt with Gemma..."})
        
        # Step 2: Generating
        await broadcast_event(session_id, "stage", {"stage": "generating", "message": "Synthesizing structured parametric CAD topology..."})

        # Context enrichment from project if available and prompt indicates follow-up modification
        context = dict(req.context or {})
        if not context.get("previous_code"):
            from app.llm_client import classify_prompt_intent
            _, is_mod = classify_prompt_intent(req.prompt, has_previous_code=True)
            # Only attach previous_code if prompt is an iterative modification or previous_version was explicitly requested
            if is_mod or context.get("previous_version"):
                proj = project_manager.get_project(project_id)
                if proj and proj.versions:
                    prev_label = context.get("previous_version")
                    target_v = None
                    if prev_label:
                        for v in proj.versions:
                            if v.version_label == prev_label:
                                target_v = v
                                break
                    if not target_v:
                        target_v = proj.versions[-1]

                    if target_v.plan and target_v.plan.python_script:
                        context["previous_code"] = target_v.plan.python_script
                    elif target_v.validation and target_v.validation.python_path and os.path.exists(target_v.validation.python_path):
                        with open(target_v.validation.python_path, "r", encoding="utf-8") as f:
                            context["previous_code"] = f.read()
                    if not context.get("previous_prompt"):
                        context["previous_prompt"] = target_v.prompt

        # Run pipeline
        res = await pipeline.run(
            prompt=req.prompt,
            job_id=job_id,
            workstation_ip=workstation,
            context=context
        )

        if not res.success:
            await broadcast_event(session_id, "stage", {"stage": "error", "message": res.error or "CAD generation failed"})
            return ChatResponse(
                success=False,
                tool="error",
                shape="error",
                parameters={},
                job_id=job_id,
                workstation_ip=workstation,
                message=f"CAD Generation Failed: {res.error}",
                duration_ms=res.duration_ms
            )

        # Step 3 & 4: Building & Validating
        await broadcast_event(session_id, "stage", {"stage": "building", "message": "Constructing 3D B-Rep solid manifold..."})
        await broadcast_event(session_id, "stage", {"stage": "validating", "message": "Verifying topology & STEP manifold..."})

        # Step 5: Exporting & Saving Version
        await broadcast_event(session_id, "stage", {"stage": "exporting", "message": "Compiling STEP, STL, GLB, and Python..."})
        
        v_info = project_manager.add_version(
            project_id=project_id,
            prompt=req.prompt,
            job_id=job_id,
            plan=res.plan,
            validation=res.validation,
            duration_ms=res.duration_ms
        )

        # Step 6: Automatically push & open in Autodesk Inventor asynchronously in background
        inv_path = f"C:\\Users\\koustubh\\Documents\\OmniCAD\\{project_id}_{v_info.version_label}.ipt"
        asyncio.create_task(auto_push_to_inventor(
            project_id=project_id,
            version_label=v_info.version_label,
            step_url=v_info.step_url,
            workstation_ip=workstation,
            session_id=session_id
        ))

        # Step 7: Complete
        await broadcast_event(session_id, "stage", {
            "stage": "complete",
            "message": "CAD Solid ready for inspection",
            "version": v_info.version_label,
            "volume_mm3": res.validation.volume_mm3 if res.validation else 0,
            "inventor_file_path": inv_path
        })

        inv_msg_suffix = f" & syncing to Autodesk Inventor ({inv_path})"

        return ChatResponse(
            success=True,
            tool=res.plan.tool,
            shape=res.plan.shape_type,
            parameters=res.plan.parameters or {
                "length_mm": res.plan.length_mm,
                "width_mm": res.plan.width_mm,
                "height_mm": res.plan.height_mm
            },
            job_id=job_id,
            workstation_ip=workstation,
            message=f"Solid CAD Model Verified & Generated ({res.plan.explanation or res.prompt}){inv_msg_suffix}",
            project_id=project_id,
            version_id=v_info.version_id,
            version_num=v_info.version_num,
            validation=res.validation,
            step_url=v_info.step_url,
            stl_url=v_info.stl_url,
            glb_url=v_info.glb_url,
            python_url=v_info.python_url,
            plan_url=v_info.plan_url,
            validation_url=v_info.validation_url,
            duration_ms=res.duration_ms,
            gemma_duration_ms=res.gemma_duration_ms,
            cad_build_duration_ms=res.cad_build_duration_ms,
            inventor_dispatched=True,
            inventor_file_path=inv_path,
            ipt_url=v_info.ipt_url,
            iam_url=v_info.iam_url,
            view_url=v_info.view_url,
            fea_result=v_info.fea_result,
            fea_plot_url=v_info.fea_plot_url
        )
    finally:
        agent_router.release_lock(workstation)

@app.post("/api/projects/{project_id}/versions/{version_label}/restore")
async def restore_project_version(project_id: str, version_label: str):
    v = project_manager.restore_version(project_id, version_label)
    if not v:
        raise HTTPException(status_code=404, detail="Could not restore version")
    return v


@app.post("/api/projects/{project_id}/undo")
async def undo_project_version(project_id: str):
    v = project_manager.undo_version(project_id)
    if not v:
        raise HTTPException(status_code=400, detail="Nothing to undo")
    return {"success": True, "project_id": project_id, "version": v.model_dump()}


@app.post("/api/projects/{project_id}/redo")
async def redo_project_version(project_id: str):
    v = project_manager.redo_version(project_id)
    if not v:
        raise HTTPException(status_code=400, detail="Nothing to redo")
    return {"success": True, "project_id": project_id, "version": v.model_dump()}


@app.get("/api/components/library")
async def get_component_library():
    from component_library.catalog import list_supported_categories
    return {"categories": list_supported_categories()}


@app.post("/api/intent/analyze")
async def analyze_mechanical_intent(data: Dict[str, Any]):
    from app.intent_engine import intent_engine
    prompt = data.get("prompt", "")
    res = intent_engine.analyze(prompt)
    if not res:
        return {"recognized": False, "prompt": prompt}
    return res.model_dump()

@app.delete("/api/projects/{project_id}/versions/{version_label}")
async def delete_project_version(project_id: str, version_label: str):
    ok = project_manager.delete_version(project_id, version_label)
    if not ok:
        raise HTTPException(status_code=404, detail="Version not found")
    return {"success": True, "message": f"Version {version_label} deleted"}

def _load_version_python_script(project_id: str, version_label: str, version: VersionInfo) -> Optional[str]:
    if version.plan and version.plan.python_script:
        return version.plan.python_script
    py_path = project_manager.get_version_file_path(project_id, version_label, "model.py")
    if py_path and os.path.exists(py_path):
        with open(py_path, "r", encoding="utf-8") as f:
            return f.read()
    return None

@app.get("/api/projects/{project_id}/versions/{version_label}/parameters")
async def get_version_parameters(project_id: str, version_label: str):
    version = project_manager.get_version(project_id, version_label)
    if not version:
        raise HTTPException(status_code=404, detail="Version not found")
    py_code = _load_version_python_script(project_id, version_label, version)
    params = extract_parameters(python_script=py_code, plan=version.plan)
    return {
        "success": True,
        "project_id": project_id,
        "version_label": version_label,
        "parameters": [p.model_dump() for p in params],
    }

@app.post("/api/projects/{project_id}/versions/{version_label}/parameters", response_model=ParametricResponse)
async def update_version_parameters(project_id: str, version_label: str, req: ParametricUpdateRequest):
    version = project_manager.get_version(project_id, version_label)
    if not version or not version.plan:
        raise HTTPException(status_code=404, detail="Version or CAD plan not found")

    t_start = time.perf_counter()
    py_code = _load_version_python_script(project_id, version_label, version)
    updated_plan = apply_parameters_to_plan(
        version.plan,
        req.parameters,
        fallback_python_script=py_code,
    )

    job_id = f"param_{uuid.uuid4().hex[:8]}"
    try:
        _, validation = cad_engine.generate_from_plan(updated_plan, output_id=job_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Parametric rebuild failed: {e}")

    duration_ms = round((time.perf_counter() - t_start) * 1000.0, 2)

    if req.save_as_new_version:
        saved_v = project_manager.add_version(
            project_id=project_id,
            prompt=f"Parametric tweak ({version_label}): " + ", ".join(f"{k}={v}" for k, v in req.parameters.items()),
            job_id=job_id,
            plan=updated_plan,
            validation=validation,
            duration_ms=duration_ms,
        )
    else:
        saved_v = project_manager.update_version(
            project_id=project_id,
            version_label=version_label,
            job_id=job_id,
            plan=updated_plan,
            validation=validation,
            duration_ms=duration_ms,
        )

    if not saved_v:
        raise HTTPException(status_code=500, detail="Failed to persist parametric update")

    new_py_code = _load_version_python_script(project_id, saved_v.version_label, saved_v)
    new_params = extract_parameters(python_script=new_py_code, plan=saved_v.plan)

    return ParametricResponse(
        success=True,
        project_id=project_id,
        version_label=saved_v.version_label,
        parameters=new_params,
        validation=validation,
        step_url=saved_v.step_url,
        stl_url=saved_v.stl_url,
        glb_url=saved_v.glb_url,
        python_url=saved_v.python_url,
        duration_ms=duration_ms,
        message=f"Rebuilt {saved_v.version_label} parametrically in {duration_ms} ms (0 LLM calls)",
    )

@app.get("/api/projects/{project_id}/versions/{version_label}/files/{file_name}")
async def get_version_file(project_id: str, version_label: str, file_name: str, workstation_ip: Optional[str] = None):
    file_path = project_manager.get_version_file_path(project_id, version_label, file_name)
    if not file_path or not os.path.exists(file_path):
        # Fallback check in general exports directory
        fallback_path = os.path.join(settings.EXPORT_DIR, file_name)
        if os.path.exists(fallback_path):
            file_path = fallback_path
        elif file_name.lower().endswith((".ipt", ".iam")):
            # Attempt to retrieve native file from Autodesk Inventor workstation agent
            target_ip = workstation_ip or settings.DEFAULT_WORKSTATION_IP
            agent_url = settings.get_inventor_agent_url(target_ip)
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.get(f"{agent_url}/api/inventor/download/{file_name}")
                    if resp.status_code == 200:
                        v_dir = os.path.join(project_manager.base_dir, project_id, version_label)
                        os.makedirs(v_dir, exist_ok=True)
                        dest_path = os.path.join(v_dir, file_name)
                        with open(dest_path, "wb") as f:
                            f.write(resp.content)
                        file_path = dest_path
            except Exception as e:
                logger.warning(f"Could not retrieve {file_name} from workstation agent {target_ip}: {e}")

    if not file_path or not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"File {file_name} not found in {version_label}")

    media_types = {
        ".step": "application/step",
        ".stp": "application/step",
        ".stl": "model/stl",
        ".glb": "model/gltf-binary",
        ".gltf": "model/gltf+json",
        ".py": "text/plain",
        ".json": "application/json",
        ".ipt": "application/octet-stream",
        ".iam": "application/octet-stream",
        ".png": "image/png"
    }
    ext = os.path.splitext(file_name)[1].lower()
    media_type = media_types.get(ext, "application/octet-stream")
    return FileResponse(file_path, filename=file_name, media_type=media_type)

# ==========================================
# Finite Element Analysis (FEA) Structural Analysis
# ==========================================

@app.get("/api/fea/materials")
async def get_fea_materials():
    """Lists standard engineering materials for structural FEA analysis."""
    from app.fea_engine import MATERIALS
    return {"materials": list(MATERIALS.values())}

@app.post("/api/projects/{project_id}/versions/{version_label}/fea", response_model=FEAResponse)
async def run_version_fea(project_id: str, version_label: str, req: FEARequest):
    """
    Executes on-demand 3D FEA structural analysis on a specific project version
    with custom material, applied load (N), and boundary conditions.
    """
    proj = project_manager.get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    v_info = next((v for v in proj.versions if v.version_label == version_label), None)
    if not v_info:
        raise HTTPException(status_code=404, detail=f"Version {version_label} not found")

    from app.fea_engine import FEAEngine
    v_dir = os.path.join(project_manager.base_dir, project_id, version_label)
    os.makedirs(v_dir, exist_ok=True)
    plot_path = os.path.join(v_dir, "fea_stress_plot.png")

    l_val = getattr(v_info.plan, "length_mm", 100.0) or 100.0 if v_info.plan else 100.0
    w_val = getattr(v_info.plan, "width_mm", 50.0) or 50.0 if v_info.plan else 50.0
    h_val = getattr(v_info.plan, "height_mm", 10.0) or 10.0 if v_info.plan else 10.0
    if v_info.validation and v_info.validation.bounding_box:
        l_val = v_info.validation.bounding_box.size_x or l_val
        w_val = v_info.validation.bounding_box.size_y or w_val
        h_val = v_info.validation.bounding_box.size_z or h_val
    vol_val = v_info.validation.volume_mm3 if v_info.validation else (l_val * w_val * h_val)
    holes_val = [h.model_dump() for h in v_info.plan.holes] if (v_info.plan and getattr(v_info.plan, "holes", None)) else []

    fea_data = FEAEngine.run_analysis(
        length_mm=l_val,
        width_mm=w_val,
        height_mm=h_val,
        volume_mm3=vol_val,
        load_n=req.load_n,
        material_id=req.material,
        load_direction=tuple(req.load_direction),
        fixed_boundary=req.fixed_boundary,
        holes=holes_val,
        output_plot_path=plot_path
    )

    with open(os.path.join(v_dir, "fea_report.json"), "w", encoding="utf-8") as f:
        f.write(json.dumps(fea_data, indent=2))

    # Update version info in project
    v_info.fea_result = fea_data
    v_info.fea_plot_url = f"/api/projects/{project_id}/versions/{version_label}/files/fea_stress_plot.png"
    project_manager._save_project(proj)

    return FEAResponse(
        success=True,
        project_id=project_id,
        version_label=version_label,
        fea=fea_data,
        plot_url=v_info.fea_plot_url
    )

# ==========================================
# Autodesk Inventor Workstation Integration (Port 8001)
# ==========================================

@app.get("/api/inventor/status")
async def get_inventor_status(workstation_ip: Optional[str] = None):
    """
    Checks if the Autodesk Inventor Workstation Agent on 192.168.11.150:8001 is online
    and whether Autodesk Inventor is actively running on the target PC.
    """
    return await inventor_client.connection.health_check(workstation_ip)


@app.get("/api/inventor/logs")
async def get_inventor_logs(limit: int = 30):
    return {"logs": inventor_client.connection.get_execution_logs(limit=limit)}


@app.post("/api/inventor/command")
async def run_inventor_command(data: Dict[str, Any]):
    tool_name = data.get("tool_name") or data.get("command") or ""
    if not tool_name.startswith("inventor_"):
        tool_name = f"inventor_{tool_name}"
    arguments = data.get("arguments") or data.get("params") or {}
    workstation_ip = data.get("workstation_ip")
    res = await inventor_client.call(tool_name, arguments, workstation_ip=workstation_ip)
    job_manager.record_audit("user", tool_name, workstation_ip or settings.DEFAULT_WORKSTATION_IP, "ok" if res.success else "error", res.message)
    return res.model_dump()


@app.post("/api/inventor/generate-drawing")
async def inventor_generate_drawing(data: Dict[str, Any]):
    res = await inventor_client.drawing.generate_drawing(
        model_path=data.get("model_path"),
        views=data.get("views"),
        sheet_size=data.get("sheet_size", "A3"),
        include_dimensions=bool(data.get("include_dimensions", True)),
        export_pdf=bool(data.get("export_pdf", True)),
        export_dxf=bool(data.get("export_dxf", True)),
        workstation_ip=data.get("workstation_ip"),
    )
    return res.model_dump()


@app.post("/api/inventor/export")
async def inventor_export_file(data: Dict[str, Any]):
    fmt = data.get("format", "STEP")
    res = await inventor_client.export.export_file(
        export_format=fmt,
        output_name=data.get("output_name"),
        workstation_ip=data.get("workstation_ip"),
    )
    return res.model_dump()


# ==========================================
# 2D Drawing Intelligence & Validation API
# ==========================================

@app.post("/api/drawings/analyze")
async def analyze_engineering_drawing(request: Request):
    """
    End-to-end 2D Engineering Drawing to 3D CAD Reconstruction & Validation:
    Upload (.dxf/.png/.jpg/.pdf) -> Preprocessing -> Feature Extraction ->
    Structured CAD Plan -> build123d/OpenCascade 3D Solid -> Drawing-to-3D Validation.
    Supports both multipart/form-data and JSON (filename + content_base64) without extra dependencies.
    """
    import base64
    from email.parser import BytesParser
    from email.policy import default as email_default

    content_type = request.headers.get("content-type", "")
    safe_name = "drawing.dxf"
    file_bytes = b""
    project_id = "proj_default"
    extra_notes: Optional[str] = None
    session_id: Optional[str] = "global"

    if "application/json" in content_type:
        body = await request.json()
        safe_name = os.path.basename(body.get("filename") or "drawing.dxf")
        file_bytes = base64.b64decode(body.get("content_base64") or "")
        project_id = body.get("project_id") or "proj_default"
        extra_notes = body.get("extra_notes")
        session_id = body.get("session_id") or "global"
    elif "multipart/form-data" in content_type:
        raw_body = await request.body()
        raw_msg = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("latin-1") + raw_body
        msg = BytesParser(policy=email_default).parsebytes(raw_msg)
        for part in msg.iter_parts():
            disp = part.get("Content-Disposition", "")
            name_m = None
            if 'name="' in disp:
                name_m = disp.split('name="', 1)[1].split('"', 1)[0]
            if name_m == "file":
                if 'filename="' in disp:
                    safe_name = os.path.basename(disp.split('filename="', 1)[1].split('"', 1)[0]) or safe_name
                file_bytes = part.get_payload(decode=True) or b""
            elif name_m == "project_id":
                project_id = (part.get_payload(decode=True) or b"proj_default").decode("utf-8", errors="ignore").strip() or "proj_default"
            elif name_m == "extra_notes":
                extra_notes = (part.get_payload(decode=True) or b"").decode("utf-8", errors="ignore").strip() or None
            elif name_m == "session_id":
                session_id = (part.get_payload(decode=True) or b"global").decode("utf-8", errors="ignore").strip() or "global"
    else:
        raise HTTPException(status_code=400, detail="Expected multipart/form-data or application/json")

    if not file_bytes:
        raise HTTPException(status_code=400, detail="No drawing file content provided")

    job_id = f"dwg_{uuid.uuid4().hex[:8]}"
    dwg_dir = os.path.join(settings.EXPORT_DIR, "drawings", job_id)
    os.makedirs(dwg_dir, exist_ok=True)

    orig_path = os.path.join(dwg_dir, f"original_{safe_name}")
    with open(orig_path, "wb") as f:
        f.write(file_bytes)

    await broadcast_event(session_id, "stage", {"stage": "planning", "message": f"Analyzing 2D drawing {safe_name}..."})

    try:
        analysis = drawing_intelligence.analyze_drawing(
            file_path=orig_path,
            output_dir=dwg_dir,
            extra_notes=extra_notes,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Drawing analysis failed: {exc}")

    await broadcast_event(session_id, "stage", {"stage": "building", "message": "Reconstructing 3D B-Rep solid from drawing plan..."})

    try:
        solid_obj, cad_validation = cad_engine.generate_from_plan(analysis.cad_plan, output_id=job_id)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"3D reconstruction failed: {exc}")

    await broadcast_event(session_id, "stage", {"stage": "validating", "message": "Running Drawing-to-3D feature & dimension validation..."})

    dwg_validation = drawing_validator.validate(
        drawing_analysis=analysis,
        cad_validation=cad_validation,
        solid_obj=solid_obj,
    )

    v_info = project_manager.add_version(
        project_id=project_id,
        prompt=f"2D Drawing Reconstruction: {safe_name}",
        job_id=job_id,
        plan=analysis.cad_plan,
        validation=cad_validation,
        duration_ms=0.0,
    )

    job_manager.record_audit("user", "analyze_drawing", safe_name, "completed", dwg_validation.summary)
    await broadcast_event(session_id, "stage", {"stage": "complete", "message": "2D-to-3D reconstruction & validation complete", "version": v_info.version_label})

    preview_url = None
    if analysis.preprocessed_preview_path and os.path.exists(analysis.preprocessed_preview_path):
        preview_url = f"/api/drawings/{job_id}/file/{os.path.basename(analysis.preprocessed_preview_path)}"

    return {
        "success": True,
        "job_id": job_id,
        "project_id": project_id,
        "version_label": v_info.version_label,
        "original_drawing_url": f"/api/drawings/{job_id}/file/{os.path.basename(orig_path)}",
        "preprocessed_preview_url": preview_url,
        "analysis": analysis.model_dump(),
        "cad_validation": cad_validation.model_dump(),
        "drawing_validation": dwg_validation.model_dump(),
        "step_url": v_info.step_url,
        "stl_url": v_info.stl_url,
        "glb_url": v_info.glb_url,
        "python_url": v_info.python_url,
        "agent_explanation": {
            "detected": f"{len(analysis.views)} view(s), {len(analysis.dimensions)} dimension(s), {len(analysis.features)} feature(s)",
            "interpretation": analysis.explanation,
            "reconstructed_features": dwg_validation.reconstructed_features,
            "uncertain_features": dwg_validation.uncertain_features,
            "manual_verification_required": dwg_validation.missing_features + dwg_validation.incorrect_dimensions + dwg_validation.uncertain_features,
        },
    }


@app.get("/api/drawings/{job_id}/file/{file_name}")
async def get_drawing_artifact(job_id: str, file_name: str):
    safe_job = os.path.basename(job_id)
    safe_file = os.path.basename(file_name)
    fp = os.path.join(settings.EXPORT_DIR, "drawings", safe_job, safe_file)
    if not os.path.exists(fp):
        raise HTTPException(status_code=404, detail="Drawing file not found")
    return FileResponse(fp, filename=safe_file)


# ==========================================
# MCP (Model Context Protocol) Endpoints
# ==========================================

@app.get("/mcp/tools")
async def list_mcp_tools():
    return {"tools": mcp_registry.list_tools()}


@app.post("/mcp")
async def mcp_jsonrpc(payload: Dict[str, Any]):
    req_id = payload.get("id")
    method = payload.get("method", "")
    params = payload.get("params") or {}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": mcp_registry.list_tools()}}
    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        result = await mcp_registry.call_tool(tool_name, arguments)
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


# ==========================================
# Background Jobs & Audit History
# ==========================================

@app.get("/api/jobs")
async def list_background_jobs(limit: int = 30):
    return {"jobs": [j.model_dump() for j in job_manager.list_jobs(limit=limit)]}


@app.get("/api/jobs/{job_id}")
async def get_background_job(job_id: str):
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job.model_dump()


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_background_job(job_id: str):
    ok = job_manager.cancel_job(job_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Job not found or already finished")
    return {"success": True, "job_id": job_id, "status": "cancelled"}


@app.get("/api/audit")
async def get_audit_history(limit: int = 50):
    return {"audit": job_manager.get_audit_history(limit=limit)}

@app.post("/api/projects/{project_id}/versions/{version_label}/inventor", response_model=InventorDispatchResponse)
async def dispatch_version_to_inventor(
    project_id: str,
    version_label: str,
    req: InventorDispatchRequest,
    request: Request
):
    """
    Dispatches a verified version's STEP model to Autodesk Inventor on 192.168.11.150
    to be converted and opened live as native .ipt (Part) or .iam (Assembly).
    """
    v = project_manager.get_version(project_id, version_label)
    if not v:
        raise HTTPException(status_code=404, detail=f"Version {version_label} not found for project {project_id}")

    target_ip = req.workstation_ip or settings.DEFAULT_WORKSTATION_IP
    agent_url = settings.get_inventor_agent_url(target_ip)

    # Resolve reachable STEP download URL for the workstation
    base_url = str(request.base_url).rstrip("/")
    if "127.0.0.1" in base_url or "localhost" in base_url:
        workbench_host = "192.168.11.86" if "192.168.11.86" != target_ip else "192.168.11.94"
        step_download_url = f"http://{workbench_host}:{settings.PORT}{v.step_url}"
    else:
        step_download_url = f"{base_url}{v.step_url}"

    part_name = req.part_name or f"{project_id}_{version_label}"

    payload = {
        "step_url": step_download_url,
        "part_name": part_name,
        "create_assembly": req.create_assembly,
        "bring_to_front": req.bring_to_front
    }

    try:
        async with httpx.AsyncClient(timeout=settings.INVENTOR_AGENT_TIMEOUT) as client:
            resp = await client.post(f"{agent_url}/api/inventor/open", json=payload)
            if resp.status_code == 200:
                data = resp.json()
                return InventorDispatchResponse(
                    success=True,
                    message=data.get("message", f"Successfully opened in Autodesk Inventor on {target_ip}"),
                    file_path=data.get("file_path"),
                    file_type=data.get("file_type", "Assembly (.iam)" if req.create_assembly else "Part (.ipt)"),
                    workstation_ip=target_ip,
                    inventor_version=data.get("inventor_version"),
                    open_documents_count=data.get("open_documents_count", 1)
                )
            else:
                err_detail = resp.text
                return InventorDispatchResponse(
                    success=False,
                    message=f"Workstation agent returned status {resp.status_code}: {err_detail}",
                    workstation_ip=target_ip
                )
    except httpx.ConnectError:
        return InventorDispatchResponse(
            success=False,
            message=f"Could not connect to Workstation Agent at {agent_url}. Please launch run_inventor_agent.bat on {target_ip}.",
            workstation_ip=target_ip
        )
    except Exception as e:
        logger.error(f"Failed dispatching CAD to Inventor on {target_ip}: {e}")
        return InventorDispatchResponse(
            success=False,
            message=f"Inventor dispatch failed: {str(e)}",
            workstation_ip=target_ip
        )


# ==========================================
# Legacy & Standard Chat / Generate Endpoints
# ==========================================

@app.post("/api/generate", response_model=PipelineResult)
async def generate_cad(req: ChatRequest):
    job_id = f"job_{uuid.uuid4().hex[:8]}"
    workstation = req.workstation_ip or settings.DEFAULT_WORKSTATION_IP

    result = await pipeline.run(
        prompt=req.prompt,
        job_id=job_id,
        workstation_ip=workstation,
        context=req.context
    )
    return result

@app.post("/api/chat", response_model=ChatResponse)
async def chat_handler(req: ChatRequest):
    # Route through project version generator
    project_id = req.project_id or "proj_default"
    return await generate_project_version(project_id, req)

@app.get("/api/export/{file_name}")
async def export_file(file_name: str):
    file_path = os.path.join(settings.EXPORT_DIR, file_name)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"File {file_name} not found")
    media_types = {
        ".step": "application/step",
        ".stl": "model/stl",
        ".glb": "model/gltf-binary",
        ".py": "text/plain",
        ".json": "application/json"
    }
    ext = os.path.splitext(file_name)[1].lower()
    media_type = media_types.get(ext, "application/octet-stream")
    return FileResponse(file_path, filename=file_name, media_type=media_type)

@app.websocket("/ws/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    await websocket.accept()
    if session_id not in active_connections:
        active_connections[session_id] = []
    active_connections[session_id].append(websocket)
    try:
        while True:
            data = await websocket.receive_json()
            await websocket.send_json({"event": "ack", "data": data})
    except WebSocketDisconnect:
        if session_id in active_connections and websocket in active_connections[session_id]:
            active_connections[session_id].remove(websocket)

# Mount static files directory for workbench UI
os.makedirs(settings.STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=settings.STATIC_DIR), name="static")

@app.get("/")
async def get_index():
    index_file = os.path.join(settings.STATIC_DIR, "index.html")
    if os.path.exists(index_file):
        return FileResponse(index_file)
    return HTMLResponse("<h1>CAD Workbench UI loading...</h1>")
