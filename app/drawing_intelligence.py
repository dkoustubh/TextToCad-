"""
Multi-Stage 2D Engineering Drawing Intelligence Engine.

Stage 1: Drawing Preprocessing (DXF, Image, PDF text/preview, enhancement, view segmentation)
Stage 2: Geometric Feature Extraction (holes, circles, slots, rectangles, arcs, fillets,
         chamfers, threads, centerlines, hidden lines, dimensions & tolerances)
Stage 3: Multi-View Understanding (cross-view correlation between Front/Top/Side/Iso)
Stage 4: Structured AI CAD Planning (validated JSON plan + safe CADPlan synthesis)
"""

import os
import re
import math
import json
import logging
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
from PIL import Image, ImageOps, ImageFilter
from scipy import ndimage
import ezdxf
from pydantic import BaseModel, Field
from app.schemas import CADPlan, HoleDefinition

logger = logging.getLogger(__name__)


class DetectedDimension(BaseModel):
    raw_text: str
    value_mm: Optional[float] = None
    dim_type: str = "linear"  # linear | diameter | radius | thread | chamfer | tolerance
    tolerance: Optional[str] = None
    view_name: str = "unknown"
    confidence: float = 0.8


class ExtractedFeature(BaseModel):
    feature_id: str
    feature_type: str  # hole | circle | slot | rectangle | arc | fillet | chamfer | centerline | hidden_line
    x_mm: float = 0.0
    y_mm: float = 0.0
    width_mm: Optional[float] = None
    height_mm: Optional[float] = None
    diameter_mm: Optional[float] = None
    radius_mm: Optional[float] = None
    view_name: str = "front"
    layer: str = "0"
    confidence: float = 0.8


class DrawingViewInfo(BaseModel):
    view_name: str  # front | top | side | isometric | section | unknown
    bbox_px: Tuple[int, int, int, int] = (0, 0, 0, 0)
    bbox_mm: Optional[Tuple[float, float, float, float]] = None
    feature_count: int = 0


class StructuredCADPlan(BaseModel):
    part_dimensions: Dict[str, float] = Field(default_factory=dict)
    units: str = "mm"
    material_assumptions: str = "Structural Steel (ASTM A36 / S235JR)"
    feature_tree: List[Dict[str, Any]] = Field(default_factory=list)
    sketch_definitions: List[Dict[str, Any]] = Field(default_factory=list)
    extrusion_depths: List[float] = Field(default_factory=list)
    holes: List[HoleDefinition] = Field(default_factory=list)
    cutouts: List[Dict[str, Any]] = Field(default_factory=list)
    fillets: List[Dict[str, Any]] = Field(default_factory=list)
    chamfers: List[Dict[str, Any]] = Field(default_factory=list)
    geometric_constraints: List[str] = Field(default_factory=list)
    confidence_score: float = Field(0.75, description="Heuristic AI confidence (0.0-1.0), NOT verified accuracy")
    unresolved_ambiguities: List[str] = Field(default_factory=list)


class DrawingAnalysisResult(BaseModel):
    source_file: str
    file_type: str
    preprocessed_preview_path: Optional[str] = None
    views: List[DrawingViewInfo] = Field(default_factory=list)
    dimensions: List[DetectedDimension] = Field(default_factory=list)
    features: List[ExtractedFeature] = Field(default_factory=list)
    structured_plan: StructuredCADPlan
    cad_plan: CADPlan
    explanation: str = ""


class DrawingIntelligenceEngine:
    """Multi-stage 2D engineering drawing parser and structured CAD planner."""

    DIM_PATTERNS = [
        (re.compile(r"(?:Ø|DIA\.?|DIAMETER)\s*(\d+(?:\.\d+)?)", re.IGNORECASE), "diameter"),
        (re.compile(r"\bM(\d+(?:\.\d+)?)\s*[xX×]\s*(\d+(?:\.\d+)?)", re.IGNORECASE), "thread"),
        (re.compile(r"\bM(\d+(?:\.\d+)?)\b", re.IGNORECASE), "thread"),
        (re.compile(r"\bR(\d+(?:\.\d+)?)\b"), "radius"),
        (re.compile(r"\bC(\d+(?:\.\d+)?)\b"), "chamfer"),
        (re.compile(r"(\d+(?:\.\d+)?)\s*[±\+\-]+\s*(\d+(?:\.\d+)?)"), "tolerance"),
        (re.compile(r"(\d+(?:\.\d+)?)\s*(?:mm|MM)?"), "linear"),
    ]

    def parse_dimension_text(self, text: str, view_name: str = "unknown") -> Optional[DetectedDimension]:
        cleaned = (text or "").strip()
        if not cleaned:
            return None
        for pattern, dim_type in self.DIM_PATTERNS:
            m = pattern.search(cleaned)
            if m:
                val = float(m.group(1))
                tol = f"±{m.group(2)}" if dim_type == "tolerance" and len(m.groups()) >= 2 else None
                return DetectedDimension(
                    raw_text=cleaned,
                    value_mm=val,
                    dim_type=dim_type,
                    tolerance=tol,
                    view_name=view_name,
                    confidence=0.9 if dim_type != "linear" else 0.75,
                )
        return None

    def preprocess_image(self, image_path: str, output_dir: Optional[str] = None) -> Tuple[np.ndarray, Optional[str]]:
        """Stage 1 (Raster): Load, grayscale, contrast-enhance, denoise, and compute binary edge map."""
        img = Image.open(image_path).convert("L")
        enhanced = ImageOps.autocontrast(img, cutoff=1)
        denoised = enhanced.filter(ImageFilter.MedianFilter(size=3))
        arr = np.asarray(denoised, dtype=np.float32)

        # Invert if background is bright (standard engineering drawing)
        if np.mean(arr) > 127.0:
            norm = 255.0 - arr
        else:
            norm = arr

        thresh = max(35.0, float(np.mean(norm) + 0.8 * np.std(norm)))
        binary = (norm > thresh).astype(np.uint8)

        preview_path = None
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
            base = os.path.splitext(os.path.basename(image_path))[0]
            preview_path = os.path.join(output_dir, f"{base}_preprocessed.png")
            Image.fromarray((binary * 255).astype(np.uint8)).save(preview_path)

        return binary, preview_path

    def _extract_from_raster(self, binary: np.ndarray, scale_mm_per_px: float = 0.5) -> Tuple[List[DrawingViewInfo], List[ExtractedFeature]]:
        """Stage 2 (Raster): Connected-component shape classification for holes, slots, rectangles."""
        h, w = binary.shape
        # Dilate slightly to group view regions
        view_mask = ndimage.binary_dilation(binary, iterations=max(4, min(h, w) // 80))
        view_labels, n_views = ndimage.label(view_mask)

        views: List[DrawingViewInfo] = []
        view_names = ["front", "top", "side", "isometric"]
        v_idx = 0
        for lbl in range(1, n_views + 1):
            ys, xs = np.where(view_labels == lbl)
            if len(xs) < 40:
                continue
            x0, x1 = int(xs.min()), int(xs.max())
            y0, y1 = int(ys.min()), int(ys.max())
            if (x1 - x0) < 20 or (y1 - y0) < 20:
                continue
            v_name = view_names[v_idx] if v_idx < len(view_names) else f"view_{v_idx + 1}"
            views.append(DrawingViewInfo(view_name=v_name, bbox_px=(x0, y0, x1, y1)))
            v_idx += 1

        if not views:
            views.append(DrawingViewInfo(view_name="front", bbox_px=(0, 0, w, h)))

        # Detect interior closed loops (holes, slots, cutouts) via inverted flood-fill
        filled = ndimage.binary_fill_holes(binary)
        holes_mask = (filled.astype(np.uint8) - binary.astype(np.uint8)) > 0
        comp_labels, n_comp = ndimage.label(holes_mask)

        features: List[ExtractedFeature] = []
        feat_i = 1
        for lbl in range(1, n_comp + 1):
            ys, xs = np.where(comp_labels == lbl)
            area = len(xs)
            if area < 12:
                continue
            x0, x1 = int(xs.min()), int(xs.max())
            y0, y1 = int(ys.min()), int(ys.max())
            bw = max(1, x1 - x0 + 1)
            bh = max(1, y1 - y0 + 1)
            cx = (x0 + x1) / 2.0
            cy = (y0 + y1) / 2.0

            # Assign to containing view
            v_name = "front"
            for vw in views:
                vx0, vy0, vx1, vy1 = vw.bbox_px
                if vx0 <= cx <= vx1 and vy0 <= cy <= vy1:
                    v_name = vw.view_name
                    vw.feature_count += 1
                    break

            aspect = max(bw, bh) / max(1, min(bw, bh))
            fill_ratio = area / float(bw * bh)
            cx_mm = round((cx - w / 2.0) * scale_mm_per_px, 2)
            cy_mm = round((h / 2.0 - cy) * scale_mm_per_px, 2)

            if aspect <= 1.25 and 0.62 <= fill_ratio <= 0.90:
                diam_mm = round(((bw + bh) / 2.0) * scale_mm_per_px, 2)
                features.append(ExtractedFeature(
                    feature_id=f"feat_{feat_i}",
                    feature_type="hole",
                    x_mm=cx_mm,
                    y_mm=cy_mm,
                    diameter_mm=diam_mm,
                    view_name=v_name,
                    confidence=0.82,
                ))
                feat_i += 1
            elif aspect > 1.35 and fill_ratio >= 0.55:
                features.append(ExtractedFeature(
                    feature_id=f"feat_{feat_i}",
                    feature_type="slot",
                    x_mm=cx_mm,
                    y_mm=cy_mm,
                    width_mm=round(bw * scale_mm_per_px, 2),
                    height_mm=round(bh * scale_mm_per_px, 2),
                    view_name=v_name,
                    confidence=0.75,
                ))
                feat_i += 1
            elif fill_ratio >= 0.88:
                features.append(ExtractedFeature(
                    feature_id=f"feat_{feat_i}",
                    feature_type="rectangle",
                    x_mm=cx_mm,
                    y_mm=cy_mm,
                    width_mm=round(bw * scale_mm_per_px, 2),
                    height_mm=round(bh * scale_mm_per_px, 2),
                    view_name=v_name,
                    confidence=0.72,
                ))
                feat_i += 1

        return views, features

    def _extract_from_dxf(self, dxf_path: str) -> Tuple[List[DrawingViewInfo], List[ExtractedFeature], List[DetectedDimension], Tuple[float, float]]:
        """Stage 1 & 2 (DXF): Exact vector entity, layer, centerline, hidden line, and dimension extraction."""
        doc = ezdxf.readfile(dxf_path)
        msp = doc.modelspace()

        features: List[ExtractedFeature] = []
        dimensions: List[DetectedDimension] = []
        xs_all: List[float] = []
        ys_all: List[float] = []
        feat_i = 1

        for ent in msp:
            etype = ent.dxftype()
            layer = getattr(ent.dxf, "layer", "0")
            linetype = str(getattr(ent.dxf, "linetype", "CONTINUOUS")).upper()

            if etype == "CIRCLE":
                c = ent.dxf.center
                r = float(ent.dxf.radius)
                xs_all.extend([c.x - r, c.x + r])
                ys_all.extend([c.y - r, c.y + r])
                features.append(ExtractedFeature(
                    feature_id=f"feat_{feat_i}",
                    feature_type="hole",
                    x_mm=round(float(c.x), 3),
                    y_mm=round(float(c.y), 3),
                    diameter_mm=round(2.0 * r, 3),
                    radius_mm=round(r, 3),
                    view_name="front",
                    layer=layer,
                    confidence=0.98,
                ))
                feat_i += 1

            elif etype == "ARC":
                c = ent.dxf.center
                r = float(ent.dxf.radius)
                xs_all.extend([c.x - r, c.x + r])
                ys_all.extend([c.y - r, c.y + r])
                features.append(ExtractedFeature(
                    feature_id=f"feat_{feat_i}",
                    feature_type="fillet" if r <= 15.0 else "arc",
                    x_mm=round(float(c.x), 3),
                    y_mm=round(float(c.y), 3),
                    radius_mm=round(r, 3),
                    view_name="front",
                    layer=layer,
                    confidence=0.9,
                ))
                feat_i += 1

            elif etype == "LINE":
                s = ent.dxf.start
                e = ent.dxf.end
                xs_all.extend([float(s.x), float(e.x)])
                ys_all.extend([float(s.y), float(e.y)])
                if "CENTER" in linetype or "CENTER" in layer.upper():
                    features.append(ExtractedFeature(
                        feature_id=f"feat_{feat_i}",
                        feature_type="centerline",
                        x_mm=round((float(s.x) + float(e.x)) / 2.0, 3),
                        y_mm=round((float(s.y) + float(e.y)) / 2.0, 3),
                        view_name="front",
                        layer=layer,
                        confidence=0.95,
                    ))
                    feat_i += 1
                elif "HIDDEN" in linetype or "DASH" in linetype or "HIDDEN" in layer.upper():
                    features.append(ExtractedFeature(
                        feature_id=f"feat_{feat_i}",
                        feature_type="hidden_line",
                        x_mm=round((float(s.x) + float(e.x)) / 2.0, 3),
                        y_mm=round((float(s.y) + float(e.y)) / 2.0, 3),
                        view_name="front",
                        layer=layer,
                        confidence=0.9,
                    ))
                    feat_i += 1

            elif etype in ("LWPOLYLINE", "POLYLINE"):
                try:
                    pts = list(ent.get_points("xy")) if etype == "LWPOLYLINE" else [(p[0], p[1]) for p in ent.points()]
                except Exception:
                    pts = []
                if pts:
                    pxs = [float(p[0]) for p in pts]
                    pys = [float(p[1]) for p in pts]
                    xs_all.extend(pxs)
                    ys_all.extend(pys)
                    bw = max(pxs) - min(pxs)
                    bh = max(pys) - min(pys)
                    if bw > 0 and bh > 0:
                        features.append(ExtractedFeature(
                            feature_id=f"feat_{feat_i}",
                            feature_type="rectangle",
                            x_mm=round((min(pxs) + max(pxs)) / 2.0, 3),
                            y_mm=round((min(pys) + max(pys)) / 2.0, 3),
                            width_mm=round(bw, 3),
                            height_mm=round(bh, 3),
                            view_name="front",
                            layer=layer,
                            confidence=0.92,
                        ))
                        feat_i += 1

            elif etype in ("TEXT", "MTEXT"):
                txt = ent.dxf.text if etype == "TEXT" else ent.text
                parsed = self.parse_dimension_text(txt, view_name="front")
                if parsed:
                    dimensions.append(parsed)

            elif etype == "DIMENSION":
                val = getattr(ent.dxf, "actual_measurement", None)
                txt = getattr(ent.dxf, "text", "") or (f"{val:.2f}" if val is not None else "")
                parsed = self.parse_dimension_text(txt, view_name="front")
                if parsed:
                    if val is not None and parsed.value_mm is None:
                        parsed.value_mm = round(float(val), 3)
                    dimensions.append(parsed)

        span_x = round(max(xs_all) - min(xs_all), 3) if xs_all else 100.0
        span_y = round(max(ys_all) - min(ys_all), 3) if ys_all else 60.0
        # Recenter coordinates around drawing center
        if xs_all and ys_all:
            cx0 = (min(xs_all) + max(xs_all)) / 2.0
            cy0 = (min(ys_all) + max(ys_all)) / 2.0
            for f in features:
                f.x_mm = round(f.x_mm - cx0, 3)
                f.y_mm = round(f.y_mm - cy0, 3)

        views = [DrawingViewInfo(view_name="front", bbox_mm=(0.0, 0.0, span_x, span_y), feature_count=len(features))]
        return views, features, dimensions, (span_x, span_y)

    def _extract_from_pdf_text(self, pdf_path: str) -> List[DetectedDimension]:
        """Extract ASCII/UTF-8 text tokens & dimensions from PDF content streams without extra dependencies."""
        dims: List[DetectedDimension] = []
        try:
            with open(pdf_path, "rb") as f:
                raw = f.read()
            text_chunks = re.findall(rb"\(([^()]{1,80})\)\s*Tj", raw)
            for chunk in text_chunks:
                decoded = chunk.decode("latin-1", errors="ignore").strip()
                parsed = self.parse_dimension_text(decoded, view_name="pdf")
                if parsed:
                    dims.append(parsed)
        except Exception as exc:
            logger.warning(f"PDF text extraction warning: {exc}")
        return dims

    def analyze_drawing(
        self,
        file_path: str,
        output_dir: Optional[str] = None,
        extra_notes: Optional[str] = None,
    ) -> DrawingAnalysisResult:
        """Execute Stages 1-4 on a 2D engineering drawing (.dxf, .png/.jpg, or .pdf)."""
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"Drawing file not found: {file_path}")

        ext = os.path.splitext(file_path)[1].lower()
        preview_path: Optional[str] = None
        views: List[DrawingViewInfo] = []
        features: List[ExtractedFeature] = []
        dimensions: List[DetectedDimension] = []
        span_x, span_y, thickness_z = 100.0, 60.0, 15.0

        if ext == ".dxf":
            views, features, dimensions, (span_x, span_y) = self._extract_from_dxf(file_path)
        elif ext in (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"):
            binary, preview_path = self.preprocess_image(file_path, output_dir=output_dir)
            views, features = self._extract_from_raster(binary)
            if views:
                vx0, vy0, vx1, vy1 = views[0].bbox_px
                span_x = max(20.0, round((vx1 - vx0) * 0.5, 2))
                span_y = max(20.0, round((vy1 - vy0) * 0.5, 2))
        elif ext == ".pdf":
            dimensions = self._extract_from_pdf_text(file_path)
            views = [DrawingViewInfo(view_name="front", feature_count=len(dimensions))]
        else:
            raise ValueError(f"Unsupported drawing format '{ext}'. Supported: .dxf, .png, .jpg, .pdf")

        # Parse any extra user/OCR notes
        if extra_notes:
            for token in re.split(r"[,;\n]+", extra_notes):
                parsed = self.parse_dimension_text(token, view_name="notes")
                if parsed:
                    dimensions.append(parsed)

        # Stage 3: Multi-view dimension & depth correlation
        unique_linear = sorted(
            {round(d.value_mm, 3) for d in dimensions if d.dim_type in ("linear", "tolerance") and d.value_mm},
            reverse=True,
        )
        if ext != ".dxf":
            if len(unique_linear) >= 1:
                span_x = max(span_x, unique_linear[0])
            if len(unique_linear) >= 2:
                span_y = unique_linear[1]
        if len(unique_linear) >= 3:
            thickness_z = min(unique_linear[2], max(5.0, span_y * 0.5))
        elif unique_linear and unique_linear[-1] < min(span_x, span_y):
            thickness_z = max(1.0, unique_linear[-1])

        holes = [
            HoleDefinition(
                diameter_mm=f.diameter_mm or 8.0,
                x_mm=f.x_mm,
                y_mm=f.y_mm,
                through=True,
                pattern_type="single",
                count=1,
            )
            for f in features
            if f.feature_type == "hole"
        ]
        # Fallback: if diameter dimensions were found without vector holes
        if not holes:
            for d in dimensions:
                if d.dim_type == "diameter" and d.value_mm:
                    holes.append(HoleDefinition(diameter_mm=d.value_mm, x_mm=0.0, y_mm=0.0, through=True))

        cutouts = [
            {
                "type": f.feature_type,
                "x_mm": f.x_mm,
                "y_mm": f.y_mm,
                "width_mm": f.width_mm or 20.0,
                "height_mm": f.height_mm or 8.0,
            }
            for f in features
            if f.feature_type == "slot"
        ]
        fillets = [
            {"radius_mm": f.radius_mm or d.value_mm or 2.0}
            for f in features if f.feature_type == "fillet"
        ] + [
            {"radius_mm": d.value_mm or 2.0}
            for d in dimensions if d.dim_type == "radius"
        ]
        chamfers = [
            {"distance_mm": d.value_mm or 1.0}
            for d in dimensions if d.dim_type == "chamfer"
        ]

        ambiguities: List[str] = []
        if len(views) <= 1:
            ambiguities.append("Single drawing view detected; extrusion depth/thickness relies on dimension notes or default 15mm.")
        if not dimensions and ext in (".png", ".jpg", ".jpeg"):
            ambiguities.append("No text dimensions extracted from raster image; dimensions estimated from pixel scale.")

        feature_tree = [{"id": "base_extrude", "type": "extrude", "length_mm": span_x, "width_mm": span_y, "depth_mm": thickness_z}]
        for idx, h in enumerate(holes, 1):
            feature_tree.append({"id": f"hole_{idx}", "type": "hole", "diameter_mm": h.diameter_mm, "x_mm": h.x_mm, "y_mm": h.y_mm})
        for idx, c in enumerate(cutouts, 1):
            feature_tree.append({"id": f"slot_{idx}", "type": "slot", **c})

        confidence = 0.88 if (ext == ".dxf" and len(views) >= 1) else (0.72 if features else 0.55)

        structured_plan = StructuredCADPlan(
            part_dimensions={"length_mm": round(span_x, 3), "width_mm": round(span_y, 3), "height_mm": round(thickness_z, 3)},
            feature_tree=feature_tree,
            sketch_definitions=[{"plane": "XY", "profile": "rectangle", "length_mm": span_x, "width_mm": span_y}],
            extrusion_depths=[round(thickness_z, 3)],
            holes=holes,
            cutouts=cutouts,
            fillets=fillets,
            chamfers=chamfers,
            geometric_constraints=["coincident_origin", "symmetric_xy"],
            confidence_score=confidence,
            unresolved_ambiguities=ambiguities,
        )

        # Stage 4: Build safe, validated CADPlan (no unrestricted LLM code exec)
        cad_plan = CADPlan(
            tool="drawing_intelligence.reconstruct",
            shape_type="box_with_holes" if holes else "box",
            length_mm=round(span_x, 3),
            width_mm=round(span_y, 3),
            height_mm=round(thickness_z, 3),
            holes=holes,
            features=cutouts,
            parameters={
                "length_mm": round(span_x, 3),
                "width_mm": round(span_y, 3),
                "height_mm": round(thickness_z, 3),
                "hole_count": len(holes),
            },
            explanation=(
                f"Reconstructed from {os.path.basename(file_path)} ({ext}): "
                f"{round(span_x, 2)}x{round(span_y, 2)}x{round(thickness_z, 2)} mm, "
                f"{len(holes)} hole(s), {len(cutouts)} slot(s)."
            ),
        )

        return DrawingAnalysisResult(
            source_file=file_path,
            file_type=ext.lstrip("."),
            preprocessed_preview_path=preview_path,
            views=views,
            dimensions=dimensions,
            features=features,
            structured_plan=structured_plan,
            cad_plan=cad_plan,
            explanation=cad_plan.explanation,
        )


drawing_intelligence = DrawingIntelligenceEngine()
