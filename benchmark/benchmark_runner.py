"""
Reproducible Text-to-3D CAD Benchmark Runner (per test1.txt).

Executes all 10 standardized CAD test cases x 3 independent attempts = 30 runs,
performs OpenCascade B-Rep & STEP round-trip geometry inspection, renders 3D previews,
scores each attempt using the weighted rubric, and outputs structured reports.
"""

import os
import sys
import json
import time
import shutil
import asyncio
import logging
import traceback
from typing import Any, Dict, List, Optional, Tuple

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib_cad_bench")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np
import trimesh
import build123d as bd
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE, TopAbs_SHELL, TopAbs_SOLID
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.STEPControl import STEPControl_Reader
from OCP.IFSelect import IFSelect_RetDone

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.config import settings
from app.pipeline import pipeline
from app.parametric import extract_parameters

logger = logging.getLogger("cad_benchmark")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

BENCHMARK_DIR = os.path.dirname(os.path.abspath(__file__))

# Standardized 10 Test Cases from test1.txt (exact prompts, never altered)
TEST_CASES: List[Dict[str, Any]] = [
    {
        "test_id": "CAD-001",
        "name": "Industrial Chain Sprocket",
        "prompt": "Create a parametric industrial roller-chain sprocket with 20 equally spaced teeth, 100 mm outside diameter, 30 mm central bore, 8 mm thickness and a 6 mm wide keyway. Include four equally spaced mounting holes of 5 mm diameter on a 60 mm pitch-circle diameter. Use a mechanically consistent chain sprocket tooth profile, with the tooth geometry clearly distinguishable. All dimensions are in millimetres.",
        "expected_dims_sorted": [100.0, 100.0, 8.0],
        "expected_cyl_radii": [15.0, 2.5],  # 30mm bore (r=15), 5mm holes (r=2.5)
        "expected_hole_groups": [{"diameter_mm": 30.0, "min_count": 1}, {"diameter_mm": 5.0, "min_count": 4}],
        "expected_min_solids": 1,
        "expected_max_solids": 1,
        "notes": "20 teeth, 100mm OD, 30mm bore, 8mm thickness, 6mm keyway, 4x 5mm holes on 60mm PCD.",
    },
    {
        "test_id": "CAD-002",
        "name": "L-Shaped Mounting Bracket",
        "prompt": "Create an L-shaped mechanical mounting bracket with 100 mm vertical length, 80 mm horizontal length, 40 mm width and 5 mm material thickness. Add two 3 mm diameter holes on the vertical plate and two 3 mm diameter holes on the horizontal plate. Position the holes symmetrically with 20 mm edge clearance and equal spacing. Use a 5 mm internal bend radius. Generate a single continuous solid.",
        "expected_dims_sorted": [100.0, 80.0, 40.0],
        "expected_cyl_radii": [1.5, 5.0],  # 3mm holes (r=1.5), 5mm bend radius
        "expected_hole_groups": [{"diameter_mm": 3.0, "min_count": 4}],
        "expected_min_solids": 1,
        "expected_max_solids": 1,
        "notes": "L-bracket 100x80x40x5mm, 4x 3mm holes, 5mm internal bend radius, single continuous solid.",
    },
    {
        "test_id": "CAD-003",
        "name": "Conveyor Roller",
        "prompt": "Generate an industrial conveyor roller with a cylindrical outer tube of 500 mm length, 89 mm outer diameter and 3 mm wall thickness. Include a hollow internal shaft of 20 mm outer diameter and 12 mm inner diameter extending 25 mm beyond both ends. Add circular end caps connecting the tube to the shaft. Keep the tube and shaft concentric.",
        "expected_dims_sorted": [550.0, 89.0, 89.0],
        "expected_cyl_radii": [44.5, 41.5, 10.0, 6.0],  # OD 89, ID 83, shaft OD 20, shaft ID 12
        "expected_hole_groups": [{"diameter_mm": 12.0, "min_count": 1}],
        "expected_min_solids": 1,
        "expected_max_solids": 5,
        "notes": "500mm tube OD 89mm (3mm wall), hollow shaft OD 20 / ID 12 extending 25mm each side (550mm total), end caps.",
    },
    {
        "test_id": "CAD-004",
        "name": "Bearing Housing",
        "prompt": "Create a mechanical bearing housing with a base plate measuring 120 mm by 80 mm and 10 mm thickness. Add a raised central housing with an external diameter of 70 mm and height of 35 mm. Create a central through bore of 35 mm diameter. Add four 10 mm diameter mounting holes in the base plate, positioned symmetrically with 90 mm spacing along the length and 50 mm spacing along the width. Add 3 mm fillets to the external housing edges.",
        "expected_dims_sorted": [120.0, 80.0, 45.0],  # 10mm base + 35mm raised = 45mm (or 35mm if overlapping)
        "expected_cyl_radii": [35.0, 17.5, 5.0],  # 70mm OD (r=35), 35mm bore (r=17.5), 4x10mm holes (r=5)
        "expected_hole_groups": [{"diameter_mm": 35.0, "min_count": 1}, {"diameter_mm": 10.0, "min_count": 4}],
        "expected_min_solids": 1,
        "expected_max_solids": 1,
        "notes": "Base 120x80x10mm, housing OD 70x35mm, bore 35mm, 4x10mm holes (90x50mm spacing), 3mm fillets.",
    },
    {
        "test_id": "CAD-005",
        "name": "Conveyor Side Guide Bracket",
        "prompt": "Create an adjustable conveyor side guide support bracket with a 100 mm long, 50 mm wide and 6 mm thick base plate. Add a vertical support plate measuring 100 mm high, 50 mm wide and 6 mm thick. Provide four 8 mm diameter mounting holes on the base plate, arranged symmetrically. Add two vertical adjustment slots, each 8 mm wide and 30 mm long, with rounded ends, on the vertical support plate. Use a 90-degree connection between the plates.",
        "expected_dims_sorted": [100.0, 100.0, 50.0],
        "expected_cyl_radii": [4.0],  # 8mm holes & 8mm slot end radii (r=4)
        "expected_hole_groups": [{"diameter_mm": 8.0, "min_count": 4}],
        "expected_min_solids": 1,
        "expected_max_solids": 1,
        "notes": "100x50x6mm base + 100x50x6mm vertical, 4x 8mm holes, 2x vertical 8x30mm rounded slots.",
    },
    {
        "test_id": "CAD-006",
        "name": "Stepped Shaft with Keyway",
        "prompt": "Generate a stepped industrial drive shaft with an overall length of 200 mm. The main shaft section must have a diameter of 30 mm and a length of 120 mm. Add two end sections of 40 mm length each with a diameter of 25 mm. Create a 8 mm wide, 4 mm deep keyway on the main shaft section with a length of 80 mm. Add 2 mm chamfers on both external shaft ends.",
        "expected_dims_sorted": [200.0, 30.0, 30.0],
        "expected_cyl_radii": [15.0, 12.5],  # 30mm main (r=15), 25mm ends (r=12.5)
        "expected_hole_groups": [],
        "expected_min_solids": 1,
        "expected_max_solids": 1,
        "notes": "200mm total (120mm @ Ø30 + 2x40mm @ Ø25), 8x4x80mm keyway, 2mm end chamfers.",
    },
    {
        "test_id": "CAD-007",
        "name": "Circular Flange Plate",
        "prompt": "Create a circular mechanical flange plate with an outside diameter of 150 mm and thickness of 12 mm. Add a central through bore of 40 mm diameter. Create eight equally spaced through holes of 12 mm diameter on a pitch-circle diameter of 110 mm. Add four equally spaced shallow counterbores of 18 mm diameter and 3 mm depth, concentric with four alternating mounting holes.",
        "expected_dims_sorted": [150.0, 150.0, 12.0],
        "expected_cyl_radii": [75.0, 20.0, 6.0, 9.0],  # OD 150, bore 40, 8x12mm holes, 4x18mm cbore
        "expected_hole_groups": [{"diameter_mm": 40.0, "min_count": 1}, {"diameter_mm": 12.0, "min_count": 8}, {"diameter_mm": 18.0, "min_count": 4}],
        "expected_min_solids": 1,
        "expected_max_solids": 1,
        "notes": "150mm OD x 12mm thick, 40mm bore, 8x12mm holes on 110mm PCD, 4x18mmx3mm counterbores.",
    },
    {
        "test_id": "CAD-008",
        "name": "Conveyor Support Frame",
        "prompt": "Create a rectangular conveyor support frame with an overall length of 1000 mm, width of 600 mm and height of 750 mm. Use square hollow structural sections measuring 40 mm by 40 mm with 3 mm wall thickness. Include four vertical legs, two longitudinal upper beams, two transverse upper beams and four lower cross-braces. Add 8 mm thick mounting plates at the top of each vertical leg with two 10 mm mounting holes per plate. Model the frame as an assembly with separate structural members and mounting plates.",
        "expected_dims_sorted": [1000.0, 750.0, 600.0],
        "expected_cyl_radii": [5.0],  # 8x 10mm mounting holes
        "expected_hole_groups": [{"diameter_mm": 10.0, "min_count": 8}],
        "expected_min_solids": 12,  # 4 legs + 4 upper beams + 4 cross-braces + 4 plates = 16
        "expected_max_solids": 24,
        "notes": "1000x600x750mm SHS 40x40x3mm frame assembly: 4 legs, 4 upper beams, 4 cross-braces, 4 top plates w/ 2x10mm holes each.",
    },
    {
        "test_id": "CAD-009",
        "name": "Pillow Block Bearing Support",
        "prompt": "Create a pillow block bearing support with a base plate of 140 mm length, 60 mm width and 10 mm thickness. Add a raised bearing housing measuring 70 mm in diameter and 35 mm in height. Create a central bore of 30 mm diameter. Add two 12 mm diameter mounting holes on the base plate, with 100 mm centre-to-centre spacing. Make the housing symmetric about the base plate centreline.",
        "expected_dims_sorted": [140.0, 70.0, 45.0],
        "expected_cyl_radii": [35.0, 15.0, 6.0],  # 70mm OD, 30mm bore, 2x12mm holes
        "expected_hole_groups": [{"diameter_mm": 30.0, "min_count": 1}, {"diameter_mm": 12.0, "min_count": 2}],
        "expected_min_solids": 1,
        "expected_max_solids": 1,
        "notes": "Base 140x60x10mm, housing Ø70x35mm, bore Ø30mm, 2x Ø12mm holes @ 100mm spacing.",
    },
    {
        "test_id": "CAD-010",
        "name": "Conveyor Drive Assembly",
        "prompt": "Generate a parametric conveyor drive assembly consisting of a 300 mm long drive shaft with a 30 mm main diameter, two bearing support housings, two 20-tooth chain sprockets with 100 mm outside diameter and 30 mm central bore, and a conveyor drive roller measuring 400 mm length and 89 mm outside diameter. Include mounting brackets for the bearing housings. Position the sprockets symmetrically near the two ends of the shaft and ensure the shaft, sprockets, bearing housings and roller are correctly aligned. Represent each major component as a separate assembly component.",
        "expected_dims_sorted": [400.0, 100.0, 100.0],
        "expected_cyl_radii": [44.5, 15.0],  # 89mm roller OD, 30mm shaft/bore
        "expected_hole_groups": [{"diameter_mm": 30.0, "min_count": 2}],
        "expected_min_solids": 5,  # shaft + roller + 2 sprockets + 2 housings (+ brackets)
        "expected_max_solids": 16,
        "notes": "300mm Ø30 shaft, 400mm Ø89 roller, 2x 20T Ø100/Ø30 sprockets, 2x bearing housings + brackets.",
    },
]


def inspect_step_geometry(step_path: str) -> Dict[str, Any]:
    """Deep OpenCascade inspection of re-imported STEP geometry."""
    info: Dict[str, Any] = {
        "step_reimport_ok": False,
        "brep_valid": False,
        "volume_mm3": 0.0,
        "surface_area_mm2": 0.0,
        "bounding_box": {},
        "solid_count": 0,
        "shell_count": 0,
        "face_count": 0,
        "edge_count": 0,
        "cylindrical_faces": [],
        "detected_cyl_radii_mm": [],
    }
    if not step_path or not os.path.exists(step_path):
        return info

    reader = STEPControl_Reader()
    if reader.ReadFile(step_path) != IFSelect_RetDone:
        return info
    reader.TransferRoots()
    ocp_shape = reader.OneShape()
    info["step_reimport_ok"] = True
    info["brep_valid"] = bool(BRepCheck_Analyzer(ocp_shape).IsValid())

    # Count solids & shells via TopExp_Explorer
    solids = 0
    exp_s = TopExp_Explorer(ocp_shape, TopAbs_SOLID)
    while exp_s.More():
        solids += 1
        exp_s.Next()
    shells = 0
    exp_sh = TopExp_Explorer(ocp_shape, TopAbs_SHELL)
    while exp_sh.More():
        shells += 1
        exp_sh.Next()
    info["solid_count"] = solids
    info["shell_count"] = shells

    # Inspect cylindrical faces (radii and axis positions)
    cyl_faces: List[Dict[str, Any]] = []
    exp_f = TopExp_Explorer(ocp_shape, TopAbs_FACE)
    while exp_f.More():
        face_shape = exp_f.Current()
        try:
            from OCP.TopoDS import TopoDS
            face = TopoDS.Face_s(face_shape)
            adaptor = BRepAdaptor_Surface(face)
            if adaptor.GetType() == GeomAbs_Cylinder:
                cyl = adaptor.Cylinder()
                loc = cyl.Location()
                axis_dir = cyl.Axis().Direction()
                cyl_faces.append({
                    "radius_mm": round(float(cyl.Radius()), 3),
                    "diameter_mm": round(2.0 * float(cyl.Radius()), 3),
                    "origin": [round(float(loc.X()), 2), round(float(loc.Y()), 2), round(float(loc.Z()), 2)],
                    "axis": [round(float(axis_dir.X()), 3), round(float(axis_dir.Y()), 3), round(float(axis_dir.Z()), 3)],
                })
        except Exception:
            pass
        exp_f.Next()
    info["cylindrical_faces"] = cyl_faces
    info["detected_cyl_radii_mm"] = sorted({c["radius_mm"] for c in cyl_faces})

    try:
        imported = bd.import_step(step_path)
        info["volume_mm3"] = round(float(getattr(imported, "volume", 0.0)), 3)
        area = float(getattr(imported, "area", 0.0))
        if area == 0.0 and hasattr(imported, "faces"):
            area = sum(float(f.area) for f in imported.faces())
        info["surface_area_mm2"] = round(area, 3)
        bbox = imported.bounding_box()
        info["bounding_box"] = {
            "size_x": round(float(bbox.size.X), 3),
            "size_y": round(float(bbox.size.Y), 3),
            "size_z": round(float(bbox.size.Z), 3),
            "min": [round(float(bbox.min.X), 2), round(float(bbox.min.Y), 2), round(float(bbox.min.Z), 2)],
            "max": [round(float(bbox.max.X), 2), round(float(bbox.max.Y), 2), round(float(bbox.max.Z), 2)],
        }
        info["face_count"] = len(imported.faces()) if hasattr(imported, "faces") else 0
        info["edge_count"] = len(imported.edges()) if hasattr(imported, "edges") else 0
    except Exception as exc:
        info["import_error"] = str(exc)

    return info


def render_stl_preview(stl_path: str, out_png: str, title: str = "") -> bool:
    """Render an isometric 3D preview PNG from an STL mesh using trimesh + matplotlib."""
    if not stl_path or not os.path.exists(stl_path):
        return False
    try:
        mesh = trimesh.load(stl_path, force="mesh")
        if mesh.is_empty or len(mesh.faces) == 0:
            return False
        # Subsample large meshes for fast preview rendering
        faces = mesh.faces
        if len(faces) > 6000:
            step = max(1, len(faces) // 6000)
            faces = faces[::step]
        verts = mesh.vertices
        polys = verts[faces]

        fig = plt.figure(figsize=(6, 5), dpi=140)
        ax = fig.add_subplot(111, projection="3d")
        collection = Poly3DCollection(polys, alpha=0.88, facecolor="#60a5fa", edgecolor="#1e3a8a", linewidths=0.15)
        ax.add_collection3d(collection)

        bounds = mesh.bounds
        center = (bounds[0] + bounds[1]) / 2.0
        span = float(np.max(bounds[1] - bounds[0])) / 2.0 or 10.0
        ax.set_xlim(center[0] - span, center[0] + span)
        ax.set_ylim(center[1] - span, center[1] + span)
        ax.set_zlim(center[2] - span, center[2] + span)
        ax.view_init(elev=28, azim=42)
        ax.set_xlabel("X (mm)")
        ax.set_ylabel("Y (mm)")
        ax.set_zlabel("Z (mm)")
        if title:
            ax.set_title(title, fontsize=9)
        plt.tight_layout()
        plt.savefig(out_png)
        plt.close(fig)
        return True
    except Exception as exc:
        logger.warning(f"Preview render failed for {stl_path}: {exc}")
        return False


def score_attempt(case: Dict[str, Any], occ: Dict[str, Any], plan_dict: Dict[str, Any], stl_ok: bool) -> Dict[str, Any]:
    """Score an attempt using the exact Section 5 weighted rubric (0-100)."""
    critical_failures: List[str] = []

    # 1. Dimensional accuracy (25%)
    bbox = occ.get("bounding_box") or {}
    actual_sorted = sorted(
        [float(bbox.get("size_x", 0.0)), float(bbox.get("size_y", 0.0)), float(bbox.get("size_z", 0.0))],
        reverse=True,
    )
    exp_sorted = sorted(case["expected_dims_sorted"], reverse=True)
    dim_scores: List[float] = []
    for exp_v, act_v in zip(exp_sorted, actual_sorted):
        if exp_v <= 0:
            continue
        err = abs(exp_v - act_v)
        if err <= 0.05:
            dim_scores.append(1.0)
        elif err <= 1.0:
            dim_scores.append(0.8)
        else:
            rel_err = err / exp_v
            dim_scores.append(max(0.0, 1.0 - rel_err))
            if rel_err > 0.15:
                critical_failures.append(f"Dimension mismatch: expected ~{exp_v} mm, got {act_v} mm")
    dim_pct = round(25.0 * (sum(dim_scores) / max(1, len(dim_scores))), 2)

    # 2. Feature completeness (25%)
    cyl_faces = occ.get("cylindrical_faces", [])
    matched_groups = 0
    total_groups = len(case.get("expected_hole_groups", []))
    for grp in case.get("expected_hole_groups", []):
        target_d = grp["diameter_mm"]
        min_cnt = grp["min_count"]
        # Count distinct cylindrical face origins matching diameter within +-0.2mm
        hits = [c for c in cyl_faces if abs(c["diameter_mm"] - target_d) <= 0.2]
        unique_origins = {(round(h["origin"][0], 1), round(h["origin"][1], 1), round(h["origin"][2], 1)) for h in hits}
        if len(unique_origins) >= min_cnt or len(hits) >= min_cnt * 2:
            matched_groups += 1
        else:
            critical_failures.append(f"Missing/incorrect feature: expected >={min_cnt}x Ø{target_d}mm, found {len(unique_origins)} unique")

    if total_groups > 0:
        feat_pct = round(25.0 * (matched_groups / total_groups), 2)
    else:
        # Check expected cylindrical radii for shaft-type parts
        radii = occ.get("detected_cyl_radii_mm", [])
        hits_r = sum(1 for er in case["expected_cyl_radii"] if any(abs(ar - er) <= 0.2 for ar in radii))
        feat_pct = round(25.0 * (hits_r / max(1, len(case["expected_cyl_radii"]))), 2)

    # 3. Shape correctness (20%)
    solids = occ.get("solid_count", 0)
    min_s, max_s = case["expected_min_solids"], case["expected_max_solids"]
    if min_s <= solids <= max_s:
        shape_pct = 20.0
    elif solids > 0:
        shape_pct = 8.0
        critical_failures.append(f"Solid/component count {solids} outside expected [{min_s}, {max_s}]")
    else:
        shape_pct = 0.0
        critical_failures.append("No valid solids produced")

    # 4. Geometric validity (15%)
    geom_valid = bool(occ.get("brep_valid") and occ.get("volume_mm3", 0.0) > 0.0)
    geom_pct = 15.0 if geom_valid else 0.0
    if not geom_valid:
        critical_failures.append("OpenCascade BRepCheck failed or zero volume")

    # 5. Parametric editability (10%)
    py_code = plan_dict.get("python_script") or ""
    params = extract_parameters(python_script=py_code)
    param_pct = 10.0 if len(params) >= 2 else (5.0 if len(params) == 1 else 0.0)

    # 6. Export integrity (5%)
    export_pct = 5.0 if (occ.get("step_reimport_ok") and stl_ok) else (2.5 if occ.get("step_reimport_ok") else 0.0)

    total = round(dim_pct + feat_pct + shape_pct + geom_pct + param_pct + export_pct, 2)
    passed = bool(geom_valid and not critical_failures and total >= 80.0)

    return {
        "total_score": total,
        "passed": passed,
        "breakdown": {
            "dimensional_accuracy_25": dim_pct,
            "feature_completeness_25": feat_pct,
            "shape_correctness_20": shape_pct,
            "geometric_validity_15": geom_pct,
            "parametric_editability_10": param_pct,
            "export_integrity_5": export_pct,
        },
        "expected_dims_sorted_mm": exp_sorted,
        "actual_dims_sorted_mm": actual_sorted,
        "critical_failures": critical_failures,
    }


async def run_benchmark(test_ids: Optional[List[str]] = None, attempts: int = 3) -> Dict[str, Any]:
    cases = [c for c in TEST_CASES if not test_ids or c["test_id"] in test_ids]
    summary: Dict[str, Any] = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "llm_settings": {
            "model": settings.VLLM_MODEL,
            "endpoint": settings.VLLM_API_BASE,
            "fallback_endpoints": settings.FALLBACK_VLLM_ENDPOINTS,
            "temperature": getattr(settings, "LLM_TEMPERATURE", 0.1),
            "seed": getattr(settings, "LLM_SEED", 42),
        },
        "tests": {},
    }

    for case in cases:
        tid = case["test_id"]
        t_dir = os.path.join(BENCHMARK_DIR, tid)
        os.makedirs(t_dir, exist_ok=True)
        attempt_results: List[Dict[str, Any]] = []

        for att_idx in range(1, attempts + 1):
            att_name = f"attempt-{att_idx:02d}"
            att_dir = os.path.join(t_dir, att_name)
            os.makedirs(att_dir, exist_ok=True)

            with open(os.path.join(att_dir, "prompt.txt"), "w", encoding="utf-8") as f:
                f.write(case["prompt"] + "\n")

            log_lines = [f"[{tid} {att_name}] Starting fresh generation..."]
            t0 = time.perf_counter()
            res = None
            err_str = None
            try:
                res = await pipeline.run(
                    prompt=case["prompt"],
                    job_id=f"bench_{tid.lower()}_{att_name}",
                    export_subfolder=f"benchmark_tmp/{tid}/{att_name}",
                )
            except Exception as exc:
                err_str = f"{type(exc).__name__}: {exc}\n{traceback.format_exc()}"
                log_lines.append(err_str)

            dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            plan_dict = res.plan.model_dump() if (res and res.plan) else {}
            with open(os.path.join(att_dir, "cad_plan.json"), "w", encoding="utf-8") as f:
                json.dump(plan_dict, f, indent=2)

            with open(os.path.join(att_dir, "parameters.json"), "w", encoding="utf-8") as f:
                json.dump({
                    "llm_settings": summary["llm_settings"],
                    "plan_parameters": plan_dict.get("parameters", {}),
                    "shape_type": plan_dict.get("shape_type"),
                    "tool": plan_dict.get("tool"),
                }, f, indent=2)

            step_dest = os.path.join(att_dir, "model.step")
            stl_dest = os.path.join(att_dir, "model.stl")
            val_obj = res.validation if (res and res.validation) else None

            if val_obj and val_obj.step_path and os.path.exists(val_obj.step_path):
                shutil.copy2(val_obj.step_path, step_dest)
            if val_obj and val_obj.stl_path and os.path.exists(val_obj.stl_path):
                shutil.copy2(val_obj.stl_path, stl_dest)

            occ = inspect_step_geometry(step_dest)
            stl_ok = os.path.exists(stl_dest) and os.path.getsize(stl_dest) > 0
            preview_ok = render_stl_preview(stl_dest, os.path.join(att_dir, "preview.png"), f"{tid} {att_name}")
            score = score_attempt(case, occ, plan_dict, stl_ok)

            if res and res.error:
                log_lines.append(f"Pipeline error: {res.error}")
            log_lines.append(f"Duration: {dur_ms} ms | Score: {score['total_score']}% | Passed: {score['passed']}")
            if score["critical_failures"]:
                log_lines.append("Critical failures: " + "; ".join(score["critical_failures"]))

            with open(os.path.join(att_dir, "logs.txt"), "w", encoding="utf-8") as f:
                f.write("\n".join(log_lines) + "\n")

            val_record = {
                "test_id": tid,
                "attempt": att_name,
                "duration_ms": dur_ms,
                "pipeline_success": bool(res and res.success),
                "preview_generated": preview_ok,
                "occ_inspection": occ,
                "score": score,
                "error": err_str or (res.error if res else None),
            }
            with open(os.path.join(att_dir, "validation.json"), "w", encoding="utf-8") as f:
                json.dump(val_record, f, indent=2)

            attempt_results.append(val_record)
            logger.info(f"{tid} {att_name}: score={score['total_score']}% passed={score['passed']} ({dur_ms} ms)")

        avg_score = round(sum(a["score"]["total_score"] for a in attempt_results) / len(attempt_results), 2)
        pass_count = sum(1 for a in attempt_results if a["score"]["passed"])
        test_summary = {
            "test_id": tid,
            "name": case["name"],
            "prompt": case["prompt"],
            "notes": case["notes"],
            "attempts_run": len(attempt_results),
            "attempts_passed": pass_count,
            "average_score": avg_score,
            "attempts": attempt_results,
        }
        with open(os.path.join(t_dir, "results.json"), "w", encoding="utf-8") as f:
            json.dump(test_summary, f, indent=2)
        summary["tests"][tid] = test_summary

    all_avgs = [t["average_score"] for t in summary["tests"].values()]
    summary["overall_average_score"] = round(sum(all_avgs) / max(1, len(all_avgs)), 2)
    summary["total_tests"] = len(summary["tests"])
    summary["tests_passing_all_attempts"] = sum(1 for t in summary["tests"].values() if t["attempts_passed"] == attempts)

    with open(os.path.join(BENCHMARK_DIR, "benchmark_summary.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    return summary


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--tests", nargs="*", help="Specific test IDs e.g. CAD-001 CAD-002")
    parser.add_argument("--attempts", type=int, default=3)
    args = parser.parse_args()
    asyncio.run(run_benchmark(test_ids=args.tests, attempts=args.attempts))
