import pytest
from fastapi.testclient import TestClient
from app.api import app
from app.parametric import extract_parameters, apply_parameters, apply_parameters_to_plan
from app.schemas import CADPlan, HoleDefinition
from app.cad_engine import cad_engine
from app.project_manager import project_manager


SAMPLE_SCRIPT = """import build123d as bd

length = 40.0  # Plate length
width = 30.0
thickness = 10.0
num_holes = 4
_internal = 99

with bd.BuildPart() as p:
    bd.Box(length, width, thickness)

result = p.part
"""


def test_extract_and_apply_ast_parameters():
    params = extract_parameters(python_script=SAMPLE_SCRIPT)
    names = [p.name for p in params]
    assert names == ["length", "width", "thickness", "num_holes"]
    assert "_internal" not in names

    num_holes = next(p for p in params if p.name == "num_holes")
    assert num_holes.is_int is True
    assert num_holes.unit == ""

    length = next(p for p in params if p.name == "length")
    assert length.is_int is False
    assert length.unit == "mm"

    rewritten = apply_parameters(SAMPLE_SCRIPT, {"length": 65.5, "num_holes": 6})
    assert "length = 65.5  # Plate length" in rewritten
    assert "num_holes = 6" in rewritten
    assert "width = 30.0" in rewritten


def test_structured_plan_fallback_parameters():
    plan = CADPlan(
        shape_type="box_with_holes",
        length_mm=80.0,
        width_mm=50.0,
        height_mm=12.0,
        holes=[HoleDefinition(diameter_mm=8.0, count=1, pattern_type="single")],
    )
    params = extract_parameters(python_script=None, plan=plan)
    assert [p.name for p in params] == ["length_mm", "width_mm", "height_mm", "hole_1_diameter_mm"]

    updated = apply_parameters_to_plan(plan, {"length_mm": 100.0, "hole_1_diameter_mm": 12.0})
    assert updated.length_mm == 100.0
    assert updated.holes[0].diameter_mm == 12.0


def test_parametric_api_endpoints_zero_llm(tmp_path):
    proj = project_manager.create_project(name="Parametric Test Part")
    plan = CADPlan(
        shape_type="box",
        length_mm=20.0,
        width_mm=20.0,
        height_mm=20.0,
        python_script=(
            "import build123d as bd\n"
            "length = 20.0\n"
            "width = 20.0\n"
            "height = 20.0\n"
            "with bd.BuildPart() as p:\n"
            "    bd.Box(length, width, height)\n"
            "result = p.part\n"
        ),
    )
    job_id = "test_param_init"
    _, validation = cad_engine.generate_from_plan(plan, output_id=job_id)
    v_info = project_manager.add_version(
        project_id=proj.project_id,
        prompt="20mm cube",
        job_id=job_id,
        plan=plan,
        validation=validation,
        duration_ms=10.0,
    )

    client = TestClient(app)
    try:
        # 1. GET parameters
        get_res = client.get(f"/api/projects/{proj.project_id}/versions/{v_info.version_label}/parameters")
        assert get_res.status_code == 200
        get_data = get_res.json()
        assert get_data["success"] is True
        assert [p["name"] for p in get_data["parameters"]] == ["length", "width", "height"]

        # 2. POST update in-place (30 x 20 x 20 = 12000 mm3)
        post_res = client.post(
            f"/api/projects/{proj.project_id}/versions/{v_info.version_label}/parameters",
            json={"parameters": {"length": 30.0}, "save_as_new_version": False},
        )
        assert post_res.status_code == 200
        post_data = post_res.json()
        assert post_data["success"] is True
        assert post_data["version_label"] == v_info.version_label
        assert abs(post_data["validation"]["volume_mm3"] - 12000.0) < 1.0

        # 3. POST update as new version (30 x 30 x 20 = 18000 mm3)
        new_res = client.post(
            f"/api/projects/{proj.project_id}/versions/{v_info.version_label}/parameters",
            json={"parameters": {"width": 30.0}, "save_as_new_version": True},
        )
        assert new_res.status_code == 200
        new_data = new_res.json()
        assert new_data["version_label"] == "v002"
        assert abs(new_data["validation"]["volume_mm3"] - 18000.0) < 1.0
    finally:
        project_manager.delete_version(proj.project_id, "v001")
        project_manager.delete_version(proj.project_id, "v002")
