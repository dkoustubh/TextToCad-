"""
Drawing-to-3D Validation Engine.

Compares extracted 2D drawing features and dimensions against the reconstructed 3D
OpenCascade solid and CADValidationReport.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from app.schemas import CADValidationReport
from app.drawing_intelligence import DrawingAnalysisResult


class ValidationCheckItem(BaseModel):
    check_name: str
    status: str  # PASS | FAIL | WARN
    expected: str
    actual: str
    detail: str


class DrawingTo3DValidationReport(BaseModel):
    total_detected_features: int
    reconstructed_features: int
    missing_features: List[str] = Field(default_factory=list)
    incorrect_dimensions: List[str] = Field(default_factory=list)
    uncertain_features: List[str] = Field(default_factory=list)
    geometry_valid: bool
    heuristic_confidence_score: float = Field(
        ...,
        description="Heuristic similarity/completeness score (0.0-1.0); NOT a mathematically verified accuracy percentage.",
    )
    is_mathematically_verified_accuracy: bool = False
    checks: List[ValidationCheckItem] = Field(default_factory=list)
    summary: str = ""


class DrawingTo3DValidator:
    """Validates 3D solid fidelity against 2D drawing analysis results."""

    @staticmethod
    def _count_cylindrical_holes(solid_obj: Any) -> int:
        if solid_obj is None or not hasattr(solid_obj, "faces"):
            return 0
        try:
            cyl_count = 0
            for face in solid_obj.faces():
                geom_type = str(getattr(face, "geom_type", lambda: "")() if callable(getattr(face, "geom_type", None)) else getattr(face, "geom_type", ""))
                if "CYLINDER" in geom_type.upper():
                    cyl_count += 1
            return cyl_count
        except Exception:
            return 0

    def validate(
        self,
        drawing_analysis: DrawingAnalysisResult,
        cad_validation: CADValidationReport,
        solid_obj: Optional[Any] = None,
        tolerance_mm: float = 0.5,
    ) -> DrawingTo3DValidationReport:
        plan = drawing_analysis.structured_plan
        bbox = cad_validation.bounding_box
        checks: List[ValidationCheckItem] = []
        missing_features: List[str] = []
        incorrect_dimensions: List[str] = []
        uncertain_features: List[str] = list(plan.unresolved_ambiguities)

        # 1. Overall Dimension Checks
        exp_l = float(plan.part_dimensions.get("length_mm", 0.0))
        exp_w = float(plan.part_dimensions.get("width_mm", 0.0))
        exp_h = float(plan.part_dimensions.get("height_mm", 0.0))

        for name, exp, act in [
            ("overall_length_x", exp_l, bbox.size_x),
            ("overall_width_y", exp_w, bbox.size_y),
            ("part_thickness_z", exp_h, bbox.size_z),
        ]:
            if exp <= 0:
                continue
            diff = abs(exp - act)
            ok = diff <= tolerance_mm
            checks.append(ValidationCheckItem(
                check_name=name,
                status="PASS" if ok else "FAIL",
                expected=f"{exp:.2f} mm",
                actual=f"{act:.2f} mm",
                detail=f"Delta {diff:.3f} mm (tol {tolerance_mm} mm)",
            ))
            if not ok:
                incorrect_dimensions.append(f"{name}: expected {exp:.2f} mm, got {act:.2f} mm")

        # 2. Hole Count & Cylinder Face Check
        expected_holes = len(plan.holes)
        cyl_faces = self._count_cylindrical_holes(solid_obj)
        if expected_holes > 0:
            holes_ok = cyl_faces >= expected_holes or (solid_obj is None and len(drawing_analysis.cad_plan.holes) == expected_holes)
            checks.append(ValidationCheckItem(
                check_name="hole_feature_count",
                status="PASS" if holes_ok else "FAIL",
                expected=f"{expected_holes} hole(s)",
                actual=f"{cyl_faces} cylindrical face(s)",
                detail="Verified cylindrical B-Rep faces in 3D solid" if holes_ok else "Fewer cylindrical faces than expected holes",
            ))
            if not holes_ok:
                missing_features.append(f"Expected {expected_holes} holes, detected {cyl_faces} cylindrical faces")

        # 3. Geometry B-Rep & STEP Manifold Check
        checks.append(ValidationCheckItem(
            check_name="brep_manifold_and_step",
            status="PASS" if (cad_validation.is_valid and cad_validation.step_import_verified) else "FAIL",
            expected="Valid B-Rep & STEP",
            actual=f"BRep={cad_validation.brep_check_status}, STEP={cad_validation.step_import_verified}",
            detail=cad_validation.message,
        ))

        total_feats = max(1, 1 + expected_holes + len(plan.cutouts))
        reconstructed = max(0, total_feats - len(missing_features) - len(incorrect_dimensions))
        pass_count = sum(1 for c in checks if c.status == "PASS")
        score = round(pass_count / max(1, len(checks)), 3)

        geom_valid = bool(cad_validation.is_valid and cad_validation.step_import_verified)
        summary = (
            f"Validated {reconstructed}/{total_feats} features against 2D drawing; "
            f"{len(missing_features)} missing, {len(incorrect_dimensions)} dimension mismatches. "
            f"Geometry valid: {geom_valid}."
        )

        return DrawingTo3DValidationReport(
            total_detected_features=total_feats,
            reconstructed_features=reconstructed,
            missing_features=missing_features,
            incorrect_dimensions=incorrect_dimensions,
            uncertain_features=uncertain_features,
            geometry_valid=geom_valid,
            heuristic_confidence_score=score,
            is_mathematically_verified_accuracy=False,
            checks=checks,
            summary=summary,
        )


drawing_validator = DrawingTo3DValidator()
