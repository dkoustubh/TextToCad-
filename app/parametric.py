"""
Parametric AST Extractor & Rewriter for Zero-LLM CAD Tweaking.

Extracts top-level numeric parameters from build123d Python scripts (or CADPlan
objects) and safely rewrites them in-place so engineers can tweak dimensions
via UI sliders without calling the LLM.
"""

import ast
import copy
import re
from typing import Dict, List, Optional, Tuple
from app.schemas import CADPlan, ParamDefinition


_SKIP_NAMES = {
    "result", "part", "solid", "p", "sk", "wp", "obj", "model",
    "pi", "tau", "e", "inf", "nan",
}

_INT_HINTS = (
    "teeth", "num_", "n_", "count", "qty", "holes", "bolts", "ribs",
    "spokes", "slots", "segments", "sides",
)

_UNITLESS_HINTS = (
    "teeth", "num_", "n_", "count", "qty", "ratio", "factor", "scale",
    "sides", "segments", "module",
)

_ANGLE_HINTS = ("angle", "deg", "degree", "degrees", "tilt", "slope")


def _infer_param_metadata(name: str, val: float, was_int: bool) -> Tuple[str, float, float, float, bool, str]:
    """Infer human-friendly label, slider bounds, step, int flag, and unit."""
    lower = name.lower()
    is_int = was_int and any(h in lower for h in _INT_HINTS)

    if any(h in lower for h in _ANGLE_HINTS):
        unit = "deg"
    elif any(h in lower for h in _UNITLESS_HINTS) or is_int:
        unit = ""
    else:
        unit = "mm"

    label = re.sub(r"_(mm|deg|cm|in)$", "", name, flags=re.IGNORECASE)
    label = label.replace("_", " ").strip().title()

    abs_v = abs(val)
    if is_int:
        min_val = 1.0 if val >= 0 else float(int(val * 3) - 5)
        max_val = float(max(int(abs_v * 3), 24))
        step = 1.0
    else:
        if unit == "deg":
            min_val = -180.0 if val < 0 else 0.0
            max_val = 360.0 if abs_v <= 360 else round(abs_v * 2.0, 2)
            step = 1.0
        else:
            min_val = 0.5 if val > 0 else round(val * 3.0 - 10.0, 2)
            if 0 < abs_v < 2.0:
                min_val = 0.1
                step = 0.1
            elif abs_v < 20.0:
                step = 0.5
            else:
                step = 1.0
            max_val = round(max(abs_v * 3.0, 100.0), 2)

    return label, min_val, max_val, step, is_int, unit


def _extract_numeric_node(node: ast.AST) -> Optional[Tuple[float, bool]]:
    """Return (float_value, is_int) if AST node is a numeric literal or -literal."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return float(node.value), isinstance(node.value, int)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = _extract_numeric_node(node.operand)
        if inner is not None:
            return -inner[0], inner[1]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd):
        return _extract_numeric_node(node.operand)
    return None


def extract_parameters(python_script: Optional[str] = None, plan: Optional[CADPlan] = None) -> List[ParamDefinition]:
    """
    Extract editable numeric parameters from a build123d Python script's
    top-level assignments, falling back to structured CADPlan fields.
    """
    params: List[ParamDefinition] = []
    seen: set = set()

    if python_script:
        try:
            tree = ast.parse(python_script)
            for stmt in tree.body:
                target_name: Optional[str] = None
                value_node: Optional[ast.AST] = None

                if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                    target_name = stmt.targets[0].id
                    value_node = stmt.value
                elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
                    target_name = stmt.target.id
                    value_node = stmt.value

                if not target_name or value_node is None:
                    continue
                if target_name.startswith("_") or target_name.lower() in _SKIP_NAMES:
                    continue
                if target_name in seen:
                    continue

                num = _extract_numeric_node(value_node)
                if num is None:
                    continue

                val, was_int = num
                label, min_val, max_val, step, is_int, unit = _infer_param_metadata(target_name, val, was_int)
                params.append(ParamDefinition(
                    name=target_name,
                    label=label,
                    value=int(val) if is_int else round(val, 4),
                    min_val=min_val,
                    max_val=max_val,
                    step=step,
                    is_int=is_int,
                    unit=unit,
                ))
                seen.add(target_name)
        except SyntaxError:
            pass

    if not params and plan is not None:
        field_map = [
            ("length_mm", "Length", plan.length_mm),
            ("width_mm", "Width", plan.width_mm),
            ("height_mm", "Height", plan.height_mm),
            ("diameter_mm", "Diameter", plan.diameter_mm),
        ]
        for fname, label, fval in field_map:
            if fval is not None and fval > 0:
                _, min_val, max_val, step, is_int, unit = _infer_param_metadata(fname, float(fval), False)
                params.append(ParamDefinition(
                    name=fname,
                    label=label,
                    value=round(float(fval), 4),
                    min_val=min_val,
                    max_val=max_val,
                    step=step,
                    is_int=is_int,
                    unit=unit,
                ))
                seen.add(fname)

        for idx, hole in enumerate(plan.holes or []):
            hname = f"hole_{idx + 1}_diameter_mm"
            hval = float(hole.diameter_mm)
            _, min_val, max_val, step, is_int, unit = _infer_param_metadata(hname, hval, False)
            params.append(ParamDefinition(
                name=hname,
                label=f"Hole #{idx + 1} Diameter",
                value=round(hval, 4),
                min_val=min_val,
                max_val=max_val,
                step=step,
                is_int=is_int,
                unit=unit,
            ))

    return params


def apply_parameters(python_script: str, updates: Dict[str, float]) -> str:
    """
    Safely rewrite matching top-level numeric assignments in `python_script`
    using AST character spans so comments and formatting are preserved.
    """
    if not python_script or not updates:
        return python_script

    tree = ast.parse(python_script)
    lines = python_script.splitlines(keepends=True)

    # Collect (lineno, col_offset, end_lineno, end_col_offset, replacement_str)
    edits: List[Tuple[int, int, int, int, str]] = []

    for stmt in tree.body:
        target_name: Optional[str] = None
        value_node: Optional[ast.AST] = None

        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            target_name = stmt.targets[0].id
            value_node = stmt.value
        elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name) and stmt.value is not None:
            target_name = stmt.target.id
            value_node = stmt.value

        if not target_name or value_node is None or target_name not in updates:
            continue

        num = _extract_numeric_node(value_node)
        if num is None:
            continue

        _, was_int = num
        _, _, _, _, is_int, _ = _infer_param_metadata(target_name, num[0], was_int)
        new_val = updates[target_name]
        rep = str(int(round(new_val))) if is_int else str(round(float(new_val), 4))

        if (
            value_node.lineno is not None
            and value_node.end_lineno is not None
            and value_node.col_offset is not None
            and value_node.end_col_offset is not None
        ):
            edits.append((
                value_node.lineno,
                value_node.col_offset,
                value_node.end_lineno,
                value_node.end_col_offset,
                rep,
            ))

    if not edits:
        return python_script

    # Apply edits in reverse source order so earlier offsets stay valid
    edits.sort(key=lambda e: (e[0], e[1]), reverse=True)
    for lineno, col_start, end_lineno, col_end, rep in edits:
        if lineno == end_lineno:
            line = lines[lineno - 1]
            lines[lineno - 1] = line[:col_start] + rep + line[col_end:]
        else:
            first = lines[lineno - 1][:col_start]
            last = lines[end_lineno - 1][col_end:]
            lines[lineno - 1:end_lineno] = [first + rep + last]

    return "".join(lines)


def apply_parameters_to_plan(
    plan: CADPlan,
    updates: Dict[str, float],
    fallback_python_script: Optional[str] = None,
) -> CADPlan:
    """
    Return a deep copy of `plan` with updated parameter values applied to both
    its `python_script` (if present) and structured fields.
    """
    updated = copy.deepcopy(plan)
    script = updated.python_script or fallback_python_script

    if script:
        updated.python_script = apply_parameters(script, updates)

    for key, val in updates.items():
        if key == "length_mm" and hasattr(updated, "length_mm"):
            updated.length_mm = float(val)
        elif key == "width_mm" and hasattr(updated, "width_mm"):
            updated.width_mm = float(val)
        elif key == "height_mm" and hasattr(updated, "height_mm"):
            updated.height_mm = float(val)
        elif key == "diameter_mm" and hasattr(updated, "diameter_mm"):
            updated.diameter_mm = float(val)
        elif key.startswith("hole_") and key.endswith("_diameter_mm"):
            m = re.match(r"hole_(\d+)_diameter_mm", key)
            if m and updated.holes:
                idx = int(m.group(1)) - 1
                if 0 <= idx < len(updated.holes):
                    updated.holes[idx].diameter_mm = float(val)

        if updated.parameters is None:
            updated.parameters = {}
        updated.parameters[key] = float(val)

    return updated
