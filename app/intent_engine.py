"""
Mechanical Intent Recognition & Provisional Dimension Inference Engine.

Interprets non-technical natural-language prompts (e.g. "Create a metal plate",
"Make an L-shaped bracket") into structured mechanical component plans with
sensible provisional defaults and explicit dimension provenance.
"""

import re
from typing import Any, Dict, List, Optional, Tuple
from pydantic import BaseModel, Field
from app.schemas import CADPlan
from component_library.catalog import COMPONENT_SPECS, build_component_script


class MechanicalIntentResult(BaseModel):
    recognized: bool
    component_type: str
    category: str
    display_name: str
    mechanical_purpose: str
    specified_dimensions: Dict[str, Any] = Field(default_factory=dict)
    assumed_dimensions: Dict[str, Any] = Field(default_factory=dict)
    assumptions: List[str] = Field(default_factory=list)
    feature_tree: List[Dict[str, Any]] = Field(default_factory=list)
    cad_plan: Optional[CADPlan] = None


class MechanicalIntentEngine:
    """Classifies natural-language mechanical requests and infers provisional dimensions."""

    KEYWORD_RULES: List[Tuple[str, Tuple[str, ...]]] = [
        ("conveyor_frame", ("support frame", "conveyor frame", "mounting frame", "shs frame")),
        ("structural_support", ("structural support", "h-stand", "support stand")),
        ("sensor_bracket", ("sensor bracket", "sensor mount", "photoelectric")),
        ("conveyor_side_guide", ("side guide", "guide bracket", "guide support")),
        ("l_bracket", ("l-bracket", "l bracket", "l-shaped", "l shaped", "angle bracket")),
        ("u_bracket", ("u-bracket", "u bracket", "u-channel", "clevis")),
        ("pillow_block", ("pillow block", "ucp", "bearing support")),
        ("bearing_housing", ("bearing housing", "bearing block")),
        ("sprocket", ("sprocket", "chain wheel")),
        ("conveyor_roller", ("conveyor roller", "idler roller", "drive roller", "roller")),
        ("drive_shaft", ("drive shaft", "stepped shaft", "shaft")),
        ("flange", ("flange", "pipe flange", "circular flange")),
        ("coupling", ("coupling", "shaft coupler")),
        ("spacer", ("spacer", "standoff")),
        ("bush", ("bush", "bushing", "sleeve bearing")),
        ("washer", ("washer",)),
        ("mounting_plate", ("mounting plate", "base plate", "mounting bracket")),
        ("metal_plate", ("metal plate", "steel plate", "plate")),
        ("mechanical_block", ("mechanical block", "steel block")),
        ("custom_conveyor", ("conveyor",)),
    ]

    @staticmethod
    def _extract_named_dims(prompt: str) -> Dict[str, Any]:
        p = prompt.lower()
        found: Dict[str, Any] = {}

        # 3D AxBxC pattern
        m3 = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(?:mm)?", p)
        if m3:
            found["length_mm"] = float(m3.group(1))
            found["width_mm"] = float(m3.group(2))
            found["thickness_mm"] = float(m3.group(3))

        patterns = [
            ("length_mm", r"(?:length|long)\s*(?:of|=|:|to)?\s*(\d+(?:\.\d+)?)\s*mm"),
            ("width_mm", r"(?:width|wide)\s*(?:of|=|:|to)?\s*(\d+(?:\.\d+)?)\s*mm"),
            ("thickness_mm", r"(?:thickness|thick)\s*(?:of|=|:|to)?\s*(\d+(?:\.\d+)?)\s*mm"),
            ("height_mm", r"(?:height|tall|high)\s*(?:of|=|:|to)?\s*(\d+(?:\.\d+)?)\s*mm"),
            ("outer_diameter_mm", r"(?:outer diameter|outside diameter|od|diameter)\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)\s*mm"),
            ("bore_diameter_mm", r"(?:bore|inner diameter|id)\s*(?:of|=|:)?\s*(\d+(?:\.\d+)?)\s*mm"),
            ("teeth", r"(\d+)\s*(?:teeth|tooth)\b"),
            ("hole_count", r"\b(\d+|four|two|one)\s*(?:mounting\s+)?holes?\b"),
            ("hole_diameter_mm", r"(\d+(?:\.\d+)?)\s*mm\s*(?:diameter\s+)?(?:mounting\s+)?holes?"),
        ]
        word_nums = {"one": 1, "two": 2, "four": 4}
        for key, pat in patterns:
            m = re.search(pat, p)
            if m and key not in found:
                raw = m.group(1)
                found[key] = word_nums.get(raw, float(raw) if key not in ("teeth", "hole_count") else int(float(raw)))

        return found

    def classify_component(self, prompt: str) -> Optional[str]:
        p = (prompt or "").lower().strip()
        for comp_type, keywords in self.KEYWORD_RULES:
            if any(kw in p for kw in keywords):
                return comp_type
        return None

    def analyze(self, prompt: str) -> Optional[MechanicalIntentResult]:
        comp_type = self.classify_component(prompt)
        if not comp_type:
            return None

        spec = COMPONENT_SPECS[comp_type]
        defaults = dict(spec["defaults"])
        specified = self._extract_named_dims(prompt)

        assumed: Dict[str, Any] = {}
        assumptions: List[str] = []
        merged_params: Dict[str, Any] = {}

        for k, default_val in defaults.items():
            if k in specified:
                merged_params[k] = specified[k]
            else:
                merged_params[k] = default_val
                assumed[k] = default_val
                assumptions.append(f"{k}: {default_val} (provisional default)")

        for k, v in specified.items():
            if k not in defaults:
                merged_params[k] = v

        if not specified:
            assumptions.insert(0, f"No explicit dimensions provided; generated standard provisional {spec['display_name']}.")
        elif assumptions:
            assumptions.insert(0, f"User specified {len(specified)} parameter(s); remaining dimensions use provisional defaults.")

        py_code, feature_tree = build_component_script(comp_type, merged_params)

        plan = CADPlan(
            tool="intent_engine.parametric",
            shape_type=comp_type,
            length_mm=float(merged_params.get("length_mm", merged_params.get("base_length_mm", 0.0))) or None,
            width_mm=float(merged_params.get("width_mm", merged_params.get("base_width_mm", 0.0))) or None,
            height_mm=float(merged_params.get("thickness_mm", merged_params.get("height_mm", 0.0))) or None,
            diameter_mm=float(merged_params.get("outer_diameter_mm", 0.0)) or None,
            parameters={
                **merged_params,
                "component_type": comp_type,
                "display_name": spec["display_name"],
                "mechanical_purpose": spec["purpose"],
                "specified_dimensions": specified,
                "assumed_dimensions": assumed,
                "assumptions": assumptions,
                "feature_tree": feature_tree,
            },
            python_script=py_code,
            explanation=(
                f"{spec['display_name']} ({spec['purpose']}) — "
                + (f"Specified: {specified}. " if specified else "Using provisional engineering defaults. ")
                + f"Assumptions: {len(assumed)} default parameter(s)."
            ),
        )

        return MechanicalIntentResult(
            recognized=True,
            component_type=comp_type,
            category=spec["category"],
            display_name=spec["display_name"],
            mechanical_purpose=spec["purpose"],
            specified_dimensions=specified,
            assumed_dimensions=assumed,
            assumptions=assumptions,
            feature_tree=feature_tree,
            cad_plan=plan,
        )


intent_engine = MechanicalIntentEngine()
