"""
Automated tests for:
1. Drawing preprocessing (DXF & PNG)
2. Dimension extraction
3. Hole & slot detection
4. Structured CAD plan validation
5. 3D geometry generation & STEP export
6. Drawing-to-3D validation engine
7. Inventor connection & command routing (mocked; real Windows Inventor marked pending)
8. MCP tool registry & JSON-RPC 2.0 endpoint
9. Background job queue & audit history
"""

import os
import sys
import asyncio
import ezdxf
import pytest
from PIL import Image, ImageDraw
from fastapi.testclient import TestClient

from app.api import app
from app.cad_engine import cad_engine
from app.drawing_intelligence import drawing_intelligence
from app.drawing_validator import drawing_validator
from app.integrations.inventor.inventor_client import InventorClient
from app.integrations.inventor.inventor_config import InventorConfig
from app.mcp_server import mcp_registry
from app.job_manager import job_manager

client = TestClient(app)


def _create_sample_dxf(path: str) -> None:
    doc = ezdxf.new("R2010")
    msp = doc.modelspace()
    # 120 x 80 plate centered at (60, 40)
    msp.add_lwpolyline([(0, 0), (120, 0), (120, 80), (0, 80), (0, 0)])
    # 4 corner holes of diameter 10mm (radius 5mm)
    for cx, cy in [(15, 15), (105, 15), (15, 65), (105, 65)]:
        msp.add_circle((cx, cy), radius=5.0)
    msp.add_text("120", dxfattribs={"height": 3.5}).set_placement((55, -10))
    msp.add_text("80", dxfattribs={"height": 3.5}).set_placement((-12, 38))
    msp.add_text("Ø10", dxfattribs={"height": 3.5}).set_placement((15, 22))
    doc.saveas(path)


def _create_sample_png(path: str) -> None:
    img = Image.new("L", (400, 300), color=255)
    draw = ImageDraw.Draw(img)
    # Outer plate rectangle
    draw.rectangle([40, 40, 360, 260], outline=0, width=4)
    # Two circular holes
    draw.ellipse([80, 80, 120, 120], outline=0, width=3)
    draw.ellipse([280, 180, 320, 220], outline=0, width=3)
    img.save(path)


def test_dimension_extraction_patterns():
    d1 = drawing_intelligence.parse_dimension_text("Ø12.5")
    d2 = drawing_intelligence.parse_dimension_text("M10x1.5")
    d3 = drawing_intelligence.parse_dimension_text("R4")
    d4 = drawing_intelligence.parse_dimension_text("C2")
    d5 = drawing_intelligence.parse_dimension_text("100 ±0.1")

    assert d1 and d1.dim_type == "diameter" and d1.value_mm == 12.5
    assert d2 and d2.dim_type == "thread" and d2.value_mm == 10.0
    assert d3 and d3.dim_type == "radius" and d3.value_mm == 4.0
    assert d4 and d4.dim_type == "chamfer" and d4.value_mm == 2.0
    assert d5 and d5.dim_type == "tolerance" and d5.value_mm == 100.0


def test_dxf_drawing_intelligence_and_3d_validation(tmp_path):
    dxf_path = str(tmp_path / "bracket_plate.dxf")
    _create_sample_dxf(dxf_path)

    analysis = drawing_intelligence.analyze_drawing(dxf_path, extra_notes="120, 80, 12")
    assert analysis.file_type == "dxf"
    assert len(analysis.structured_plan.holes) == 4
    assert analysis.cad_plan.length_mm == 120.0
    assert analysis.cad_plan.width_mm == 80.0
    assert analysis.cad_plan.height_mm == 12.0

    solid_obj, cad_val = cad_engine.generate_from_plan(analysis.cad_plan, output_id="test_dwg_dxf")
    assert cad_val.is_valid
    assert cad_val.step_import_verified
    assert os.path.exists(cad_val.step_path)

    dwg_val = drawing_validator.validate(analysis, cad_val, solid_obj=solid_obj)
    assert dwg_val.geometry_valid is True
    assert dwg_val.is_mathematically_verified_accuracy is False
    assert len(dwg_val.missing_features) == 0
    assert len(dwg_val.incorrect_dimensions) == 0


def test_raster_png_preprocessing_and_hole_detection(tmp_path):
    png_path = str(tmp_path / "plate.png")
    _create_sample_png(png_path)

    analysis = drawing_intelligence.analyze_drawing(png_path, output_dir=str(tmp_path / "out"))
    assert analysis.preprocessed_preview_path is not None
    assert os.path.exists(analysis.preprocessed_preview_path)
    assert len(analysis.views) >= 1
    assert any(f.feature_type == "hole" for f in analysis.features)


def test_api_drawings_analyze_endpoint(tmp_path):
    dxf_path = str(tmp_path / "api_plate.dxf")
    _create_sample_dxf(dxf_path)

    with open(dxf_path, "rb") as f:
        resp = client.post(
            "/api/drawings/analyze",
            files={"file": ("api_plate.dxf", f, "application/dxf")},
            data={"project_id": "proj_default", "extra_notes": "120, 80, 10"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert body["drawing_validation"]["geometry_valid"] is True
    assert body["step_url"].endswith("model.step")


def test_inventor_connection_mocked_and_non_windows_guard(monkeypatch):
    inv_client = InventorClient(InventorConfig(workstation_ip="127.0.0.1", agent_port=8001))
    if not sys.platform.startswith("win"):
        local_info = inv_client.connection.detect_local_windows_com()
        assert local_info["available"] is False

    async def fake_health(ws_ip=None):
        return {
            "online": True,
            "workstation_ip": "127.0.0.1",
            "inventor_connected": True,
            "inventor_version": "Mocked Inventor 2026",
            "active_documents": 1,
            "mode": "mocked_test",
        }

    monkeypatch.setattr(inv_client.connection, "health_check", fake_health)
    res = asyncio.run(inv_client.call("inventor_health_check"))
    assert res.success is True
    assert res.data["inventor_version"] == "Mocked Inventor 2026"


def test_inventor_import_export_mocked(monkeypatch):
    inv_client = InventorClient(InventorConfig(workstation_ip="127.0.0.1", agent_port=8001))

    async def fake_cmd(command, payload=None, workstation_ip=None, endpoint="/api/inventor/command"):
        return type("Res", (), {
            "success": True,
            "operation": command,
            "provider": "mocked_agent",
            "message": f"Mocked {command}",
            "data": payload or {},
            "file_path": f"C:\\OmniCAD\\out.{command.split('_')[-1]}",
            "workstation_ip": "127.0.0.1",
            "error": None,
            "model_dump": lambda self: {
                "success": self.success,
                "operation": self.operation,
                "provider": self.provider,
                "message": self.message,
                "file_path": self.file_path,
            },
        })()

    monkeypatch.setattr(inv_client.connection, "execute_agent_command", fake_cmd)
    r_part = asyncio.run(inv_client.call("inventor_create_part", {"part_name": "Flange"}))
    r_dwg = asyncio.run(inv_client.call("inventor_generate_drawing", {"sheet_size": "A3"}))
    r_exp = asyncio.run(inv_client.call("inventor_export_dxf", {"output_name": "Flange"}))
    assert r_part.success and r_dwg.success and r_exp.success


def test_mcp_tools_list_and_call(monkeypatch):
    resp_list = client.get("/mcp/tools")
    assert resp_list.status_code == 200
    tools = resp_list.json()["tools"]
    names = {t["name"] for t in tools}
    for required in [
        "inventor_connect",
        "inventor_health_check",
        "inventor_import_step",
        "inventor_create_part",
        "inventor_extrude",
        "inventor_create_hole",
        "inventor_generate_drawing",
        "inventor_export_step",
        "inventor_export_dxf",
        "inventor_export_pdf",
    ]:
        assert required in names

    resp_rpc = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert resp_rpc.status_code == 200
    assert len(resp_rpc.json()["result"]["tools"]) >= 17


def test_background_job_queue_and_audit():
    async def _run():
        async def _work(jid):
            job_manager.update_progress(jid, 50, "working", "Halfway")
            await asyncio.sleep(0.01)
            return {"ok": True}

        rec = job_manager.submit_job("test_job", _work)
        await asyncio.sleep(0.05)
        done = job_manager.get_job(rec.job_id)
        assert done is not None and done.status == "completed" and done.progress == 100

    asyncio.run(_run())
    resp = client.get("/api/audit")
    assert resp.status_code == 200
    assert "audit" in resp.json()


@pytest.mark.skip(reason="Requires live Windows workstation with Autodesk Inventor COM active")
def test_real_windows_inventor_com_integration():
    """Pending real Windows Inventor workstation verification."""
    assert False
