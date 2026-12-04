"""
End-to-End Conversational Mechanical CAD & Demo Readiness Tests (prompt3.txt).

Tests:
1. All 10 natural-language mechanical prompts without explicit dimensions
2. Manager conversational modification workflow (add holes, thickness, round edges, length, undo, redo, STEP download)
3. Conversational modifications on L-bracket and Bearing Housing
4. Component library & intent analysis APIs
"""

import os
import time
import pytest
from fastapi.testclient import TestClient

from app.api import app
from app.intent_engine import intent_engine
from app.cad_engine import cad_engine

client = TestClient(app)


DEMO_10_PROMPTS = [
    "Create a metal plate.",
    "Create an industrial mounting bracket.",
    "Create an L-shaped bracket.",
    "Create a conveyor roller.",
    "Create a sprocket.",
    "Create a bearing housing.",
    "Create a circular flange.",
    "Create a conveyor support frame.",
    "Create a sensor mounting bracket.",
    "Create a stepped shaft.",
]


@pytest.mark.parametrize("prompt", DEMO_10_PROMPTS)
def test_10_natural_language_prompts_generate_valid_solids(prompt):
    res = intent_engine.analyze(prompt)
    assert res is not None and res.recognized is True
    assert res.cad_plan is not None and res.cad_plan.python_script
    assert len(res.assumptions) >= 1

    solid_obj, val = cad_engine.generate_from_plan(res.cad_plan, output_id=f"p3_{res.component_type}")
    assert val.is_valid is True
    assert val.step_import_verified is True
    assert val.volume_mm3 > 0.0
    assert os.path.exists(val.step_path) and os.path.getsize(val.step_path) > 100
    assert val.stl_path and os.path.exists(val.stl_path)


def test_manager_conversational_workflow_plate_to_step():
    pid = f"demo_mgr_{int(time.time())}"
    r_proj = client.post("/api/projects", json={"name": "Manager Demo Plate", "project_id": pid})
    assert r_proj.status_code == 200

    # 1. Create plate with no dimensions
    r1 = client.post(f"/api/projects/{pid}/versions", json={"prompt": "Create an industrial metal mounting plate."})
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["success"] is True
    assert d1["validation"]["bounding_box"]["size_x"] == pytest.approx(150.0, abs=0.5)
    assert d1["validation"]["bounding_box"]["size_z"] == pytest.approx(6.0, abs=0.5)

    # 2. Add four mounting holes (no diameter given)
    r2 = client.post(f"/api/projects/{pid}/versions", json={"prompt": "Add four mounting holes."})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["success"] is True
    assert d2["validation"]["volume_mm3"] < d1["validation"]["volume_mm3"]

    # 3. Increase thickness to 10 mm
    r3 = client.post(f"/api/projects/{pid}/versions", json={"prompt": "Increase thickness to 10 mm."})
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["success"] is True
    assert d3["validation"]["bounding_box"]["size_z"] == pytest.approx(10.0, abs=0.5)

    # 4. Round the edges (no radius given)
    r4 = client.post(f"/api/projects/{pid}/versions", json={"prompt": "Round the edges."})
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["success"] is True
    assert d4["validation"]["volume_mm3"] < d3["validation"]["volume_mm3"]

    # 5. Increase the length (no number given -> +50mm)
    r5 = client.post(f"/api/projects/{pid}/versions", json={"prompt": "Increase the length."})
    assert r5.status_code == 200
    d5 = r5.json()
    assert d5["success"] is True
    assert d5["validation"]["bounding_box"]["size_x"] == pytest.approx(200.0, abs=0.5)

    # 6. Undo the last modification conversationally
    r_undo = client.post(f"/api/projects/{pid}/versions", json={"prompt": "Undo the last modification."})
    assert r_undo.status_code == 200
    d_undo = r_undo.json()
    assert d_undo["success"] is True
    assert d_undo["validation"]["bounding_box"]["size_x"] == pytest.approx(150.0, abs=0.5)

    # 7. Redo via API
    r_redo = client.post(f"/api/projects/{pid}/redo")
    assert r_redo.status_code == 200
    assert r_redo.json()["version"]["validation"]["bounding_box"]["size_x"] == pytest.approx(200.0, abs=0.5)

    # 8. Download final STEP file
    r_step = client.get(d5["step_url"])
    assert r_step.status_code == 200
    assert b"ISO-10303-21" in r_step.content


def test_conversational_modifications_bracket_and_bearing_housing():
    # L-Bracket -> Make it thicker -> Add two slots
    pid_b = f"demo_brk_{int(time.time())}"
    client.post("/api/projects", json={"name": "Demo L-Bracket", "project_id": pid_b})
    rb1 = client.post(f"/api/projects/{pid_b}/versions", json={"prompt": "Create an L-shaped bracket."})
    assert rb1.status_code == 200 and rb1.json()["success"] is True

    rb2 = client.post(f"/api/projects/{pid_b}/versions", json={"prompt": "Make it thicker."})
    assert rb2.status_code == 200 and rb2.json()["success"] is True
    assert rb2.json()["validation"]["volume_mm3"] > rb1.json()["validation"]["volume_mm3"]

    rb3 = client.post(f"/api/projects/{pid_b}/versions", json={"prompt": "Add two slots."})
    assert rb3.status_code == 200 and rb3.json()["success"] is True

    # Bearing housing -> Make the central hole bigger
    pid_h = f"demo_hsg_{int(time.time())}"
    client.post("/api/projects", json={"name": "Demo Bearing Housing", "project_id": pid_h})
    rh1 = client.post(f"/api/projects/{pid_h}/versions", json={"prompt": "Create a bearing housing."})
    assert rh1.status_code == 200 and rh1.json()["success"] is True

    rh2 = client.post(f"/api/projects/{pid_h}/versions", json={"prompt": "Make the central hole bigger."})
    assert rh2.status_code == 200 and rh2.json()["success"] is True
    assert rh2.json()["validation"]["volume_mm3"] < rh1.json()["validation"]["volume_mm3"]


def test_component_library_and_intent_endpoints():
    r_lib = client.get("/api/components/library")
    assert r_lib.status_code == 200
    cats = r_lib.json()["categories"]
    assert len(cats) >= 20

    r_int = client.post("/api/intent/analyze", json={"prompt": "Create a sprocket."})
    assert r_int.status_code == 200
    assert r_int.json()["component_type"] == "sprocket"
