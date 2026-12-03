# IMPROVEMENTS.md — Root Causes & Reusable Engine Improvements

## 1. Root Causes Identified in Baseline (53.26% → 92.85%)

1. **`"reasoning": null` `TypeError` in `app/llm_client.py`**:
   - vLLM 0.21.0 (`google/gemma-4-31B-it`) returns `"reasoning": null` in `choices[0].message`.
   - `app/llm_client.py` evaluated `"```python" in choice["reasoning"]`, raising `TypeError: argument of type 'NoneType' is not iterable`, which silently discarded every Gemma 4 31B response and fell back to `_synthesize_fallback_script`.
2. **Premature `FAST-PATH 2` Keyword Hijack in `app/llm_client.py`**:
   - `_synthesize_fallback_script` ran *before* Gemma 31B, hijacking `"roller-chain sprocket"` (`CAD-001`) and `"conveyor drive assembly"` (`CAD-010`) into a generic `conveyor_roller` template.
3. **Insufficient Timeout & Token Budget in `app/config.py` / `app/llm_client.py`**:
   - `timeout=4.0s` and `max_tokens=400` truncated complex `build123d` scripts. Updated to `LLM_TEMPERATURE=0.1`, `LLM_SEED=42`, `LLM_MAX_TOKENS=2400`, `LLM_TIMEOUT_SECONDS=120.0`.
4. **`build123d` API Compatibility Gaps in `app/cad_engine.py`**:
   - `_patched_cylinder`, `_patched_box`, `_patched_rect`, `_patched_circle`, and `_patched_slot` passed `center=True` (a `bool`) into `bd.Locations([loc])`, causing `ValueError: Locations doesn't accept type <class 'bool'>` on `CAD-010`. Fixed via `_is_valid_loc()`.
   - Added `BuildPart.cylinder`, `BuildPart.box`, `BuildPart.cone`, `BuildPart.sphere` and `BuildSketch.Polyline`/`Line`/`Arc`/`Spline`/`make_face` compatibility aliases.
5. **Automated OpenCascade Inspection (`benchmark/benchmark_runner.py`)**:
   - Implemented `BRepAdaptor_Surface` (`GeomAbs_Cylinder`) inspection for cylindrical radii/axes, `BRepCheck_Analyzer` manifoldness, `STEPControl_Reader` round-trip verification, and `trimesh` + `matplotlib` 3D STL preview rendering.
