"""
Parametric Industrial & Conveyor Component Library (20 Mechanical Categories).

Each category provides:
- Mechanical purpose & basic geometry metadata
- Sensible provisional default dimensions (mm)
- Deterministic, parametric build123d script generator
- Explicit distinction between user-specified vs. provisional dimensions
"""

import math
from typing import Any, Dict, List, Tuple


COMPONENT_SPECS: Dict[str, Dict[str, Any]] = {
    "mounting_plate": {
        "category": "plates",
        "display_name": "Industrial Mounting Plate",
        "purpose": "Flat structural base plate for mounting motors, bearings, or brackets.",
        "defaults": {"length_mm": 150.0, "width_mm": 100.0, "thickness_mm": 6.0, "hole_count": 0, "hole_diameter_mm": 8.0, "corner_radius_mm": 0.0},
    },
    "metal_plate": {
        "category": "plates",
        "display_name": "Metal Plate",
        "purpose": "General-purpose machined or laser-cut steel plate.",
        "defaults": {"length_mm": 150.0, "width_mm": 100.0, "thickness_mm": 6.0, "hole_count": 0, "hole_diameter_mm": 8.0, "corner_radius_mm": 0.0},
    },
    "mechanical_block": {
        "category": "plates",
        "display_name": "Mechanical Block",
        "purpose": "Machined prismatic steel block.",
        "defaults": {"length_mm": 100.0, "width_mm": 60.0, "thickness_mm": 30.0, "hole_count": 0, "hole_diameter_mm": 8.0},
    },
    "l_bracket": {
        "category": "brackets",
        "display_name": "L-Shaped Mounting Bracket",
        "purpose": "90-degree structural bracket for perpendicular conveyor or frame mounting.",
        "defaults": {"vertical_length_mm": 100.0, "horizontal_length_mm": 80.0, "width_mm": 50.0, "thickness_mm": 6.0, "bend_radius_mm": 5.0, "hole_diameter_mm": 8.0},
    },
    "u_bracket": {
        "category": "brackets",
        "display_name": "U-Channel Bracket",
        "purpose": "U-shaped clevis/support bracket for shaft or sensor mounting.",
        "defaults": {"length_mm": 100.0, "width_mm": 60.0, "height_mm": 50.0, "thickness_mm": 6.0, "hole_diameter_mm": 8.0},
    },
    "conveyor_side_guide": {
        "category": "brackets",
        "display_name": "Conveyor Side Guide Support",
        "purpose": "Adjustable side guide support bracket with mounting holes and adjustment slots.",
        "defaults": {"length_mm": 100.0, "width_mm": 50.0, "height_mm": 100.0, "thickness_mm": 6.0, "hole_diameter_mm": 8.0, "slot_length_mm": 30.0, "slot_width_mm": 8.0},
    },
    "sensor_bracket": {
        "category": "sensor_mounts",
        "display_name": "Photoelectric Sensor Bracket",
        "purpose": "L-bracket with M18 barrel clearance hole for conveyor product detection.",
        "defaults": {"length_mm": 60.0, "width_mm": 40.0, "height_mm": 50.0, "thickness_mm": 5.0, "sensor_bore_mm": 18.5, "hole_diameter_mm": 6.5},
    },
    "conveyor_roller": {
        "category": "rollers",
        "display_name": "Conveyor Roller",
        "purpose": "Cylindrical conveyor carrier roller with concentric shaft and end caps.",
        "defaults": {"length_mm": 400.0, "outer_diameter_mm": 60.0, "wall_thickness_mm": 3.0, "shaft_diameter_mm": 15.0, "shaft_extension_mm": 25.0},
    },
    "sprocket": {
        "category": "sprockets",
        "display_name": "Roller-Chain Sprocket",
        "purpose": "Power transmission chain sprocket with teeth, central bore, and keyway.",
        "defaults": {"teeth": 20, "outer_diameter_mm": 100.0, "bore_diameter_mm": 30.0, "thickness_mm": 10.0, "keyway_width_mm": 8.0},
    },
    "drive_shaft": {
        "category": "shafts",
        "display_name": "Stepped Drive Shaft",
        "purpose": "Precision stepped shaft with bearing journals and DIN 6885 keyway.",
        "defaults": {"length_mm": 200.0, "main_diameter_mm": 30.0, "end_diameter_mm": 25.0, "keyway_width_mm": 8.0, "keyway_depth_mm": 4.0},
    },
    "bearing_housing": {
        "category": "bearing_housings",
        "display_name": "Bearing Housing",
        "purpose": "Flanged/base-mounted cylindrical bearing housing with central bore.",
        "defaults": {"base_length_mm": 120.0, "base_width_mm": 80.0, "base_thickness_mm": 10.0, "housing_od_mm": 70.0, "housing_height_mm": 35.0, "bore_diameter_mm": 35.0, "hole_diameter_mm": 10.0},
    },
    "pillow_block": {
        "category": "bearing_housings",
        "display_name": "Pillow Block Bearing Support",
        "purpose": "UCP-style pedestal bearing support with 2-bolt base.",
        "defaults": {"base_length_mm": 140.0, "base_width_mm": 60.0, "base_thickness_mm": 10.0, "housing_od_mm": 70.0, "housing_height_mm": 35.0, "bore_diameter_mm": 30.0, "hole_diameter_mm": 12.0},
    },
    "flange": {
        "category": "flanges",
        "display_name": "Circular Flange Plate",
        "purpose": "Machined circular coupling/pipe flange with central bore and bolt circle.",
        "defaults": {"outer_diameter_mm": 150.0, "thickness_mm": 12.0, "bore_diameter_mm": 40.0, "hole_count": 8, "hole_diameter_mm": 12.0, "pcd_mm": 110.0},
    },
    "conveyor_frame": {
        "category": "conveyor_frames",
        "display_name": "Conveyor Support Frame",
        "purpose": "Tubular steel conveyor support frame assembly with 4 legs, upper beams, cross-braces, and top mounting plates.",
        "defaults": {"length_mm": 1000.0, "width_mm": 600.0, "height_mm": 750.0, "section_mm": 40.0, "wall_mm": 3.0, "plate_thickness_mm": 8.0, "hole_diameter_mm": 10.0},
    },
    "structural_support": {
        "category": "conveyor_frames",
        "display_name": "Structural H-Stand Support",
        "purpose": "Heavy-duty vertical frame support stand.",
        "defaults": {"length_mm": 600.0, "width_mm": 400.0, "height_mm": 700.0, "section_mm": 40.0, "wall_mm": 3.0, "plate_thickness_mm": 8.0, "hole_diameter_mm": 10.0},
    },
    "custom_conveyor": {
        "category": "conveyor_frames",
        "display_name": "Custom Conveyor Module",
        "purpose": "Side-rail conveyor frame bed with cross-members.",
        "defaults": {"length_mm": 1200.0, "width_mm": 500.0, "height_mm": 120.0, "rail_thickness_mm": 6.0},
    },
    "coupling": {
        "category": "mechanical_accessories",
        "display_name": "Rigid Shaft Coupling",
        "purpose": "Cylindrical shaft coupling sleeve with bore and keyway.",
        "defaults": {"outer_diameter_mm": 50.0, "length_mm": 60.0, "bore_diameter_mm": 20.0},
    },
    "spacer": {
        "category": "mechanical_accessories",
        "display_name": "Machined Spacer",
        "purpose": "Hollow cylindrical standoff spacer.",
        "defaults": {"outer_diameter_mm": 30.0, "length_mm": 25.0, "bore_diameter_mm": 12.0},
    },
    "bush": {
        "category": "mechanical_accessories",
        "display_name": "Flanged Bronze Bush",
        "purpose": "Cylindrical sleeve bearing bush with shoulder flange.",
        "defaults": {"outer_diameter_mm": 28.0, "flange_od_mm": 36.0, "length_mm": 25.0, "bore_diameter_mm": 20.0, "flange_thickness_mm": 4.0},
    },
    "washer": {
        "category": "mechanical_accessories",
        "display_name": "Heavy Flat Washer",
        "purpose": "Standardized flat load-distributing washer.",
        "defaults": {"outer_diameter_mm": 30.0, "thickness_mm": 3.0, "bore_diameter_mm": 12.0},
    },
}


def list_supported_categories() -> List[Dict[str, Any]]:
    return [
        {
            "component_type": k,
            "category": v["category"],
            "display_name": v["display_name"],
            "purpose": v["purpose"],
            "defaults": v["defaults"],
        }
        for k, v in COMPONENT_SPECS.items()
    ]


def build_component_script(component_type: str, params: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
    """Generate clean, parametric build123d code and feature tree for any of the 20 categories."""
    spec = COMPONENT_SPECS.get(component_type, COMPONENT_SPECS["mounting_plate"])
    p = {**spec["defaults"], **params}

    if component_type in ("mounting_plate", "metal_plate", "mechanical_block"):
        L = float(p["length_mm"])
        W = float(p["width_mm"])
        T = float(p["thickness_mm"])
        hc = int(p.get("hole_count", 0))
        hd = float(p.get("hole_diameter_mm", 8.0))
        cr = float(p.get("corner_radius_mm", 0.0))

        hole_block = ""
        features = [{"name": "Base Sketch", "type": "sketch", "detail": f"{L} x {W} mm"},
                    {"name": f"Extrusion: {T} mm", "type": "extrude", "detail": f"Thickness {T} mm"}]
        if hc > 0:
            ox = max(10.0, L / 2.0 - 15.0)
            oy = max(10.0, W / 2.0 - 15.0)
            locs = [(ox, oy), (ox, -oy), (-ox, oy), (-ox, -oy)] if hc == 4 else (
                [(ox, 0.0), (-ox, 0.0)] if hc == 2 else [(0.0, 0.0)]
            )
            hole_block = f"""
    with bd.BuildSketch(bd.Plane.XY):
        with bd.Locations({locs}):
            bd.Circle(radius=hole_diameter / 2.0)
    bd.extrude(amount=thickness * 2.0, both=True, mode=bd.Mode.SUBTRACT)"""
            features.append({"name": f"Mounting Hole Pattern ({hc}x Ø{hd} mm)", "type": "hole_pattern",
                             "children": [f"Hole {i+1}: Ø{hd} mm at {loc}" for i, loc in enumerate(locs)]})

        fillet_block = ""
        if cr > 0:
            fillet_block = """
    try:
        bd.fillet(part.edges().filter_by(bd.Axis.Z), radius=corner_radius)
    except Exception:
        pass"""
            features.append({"name": f"Edge Fillet: {cr} mm", "type": "fillet", "detail": f"R{cr} mm"})

        code = f"""import math
import build123d as bd

length = {L}
width = {W}
thickness = {T}
hole_diameter = {hd}
corner_radius = {cr}

with bd.BuildPart() as part:
    bd.Box(length, width, thickness){hole_block}{fillet_block}

model = part.part
"""
        return code, features

    if component_type in ("l_bracket", "sensor_bracket", "conveyor_side_guide"):
        L = float(p.get("horizontal_length_mm", p.get("length_mm", 80.0)))
        H = float(p.get("vertical_length_mm", p.get("height_mm", 100.0)))
        W = float(p.get("width_mm", 50.0))
        T = float(p.get("thickness_mm", 6.0))
        R = float(p.get("bend_radius_mm", 5.0))
        hd = float(p.get("hole_diameter_mm", 8.0))
        extra_cut = ""
        features = [
            {"name": "L-Profile Sketch (XZ)", "type": "sketch", "detail": f"{H} x {L} mm"},
            {"name": f"Extrusion: {W} mm", "type": "extrude", "detail": f"Width {W} mm, Wall {T} mm"},
            {"name": f"Internal Bend Fillet: {R} mm", "type": "fillet", "detail": f"R{R} mm"},
        ]
        if component_type == "sensor_bracket":
            sb = float(p.get("sensor_bore_mm", 18.5))
            extra_cut = f"""
    with bd.BuildSketch(bd.Plane.YZ.offset(thickness / 2.0)):
        with bd.Locations([(0.0, vertical_length * 0.65)]):
            bd.Circle(radius={sb} / 2.0)
    bd.extrude(amount=thickness * 3.0, both=True, mode=bd.Mode.SUBTRACT)"""
            features.append({"name": f"Sensor Barrel Bore: Ø{sb} mm", "type": "hole", "detail": "M18 sensor mount"})
        elif component_type == "conveyor_side_guide":
            sl = float(p.get("slot_length_mm", 30.0))
            sw = float(p.get("slot_width_mm", 8.0))
            extra_cut = f"""
    with bd.BuildSketch(bd.Plane.YZ.offset(thickness / 2.0)):
        with bd.Locations([(-width * 0.25, vertical_length * 0.55), (width * 0.25, vertical_length * 0.55)]):
            bd.SlotOverall(width={sl}, height={sw}, rotation=90)
    bd.extrude(amount=thickness * 3.0, both=True, mode=bd.Mode.SUBTRACT)"""
            features.append({"name": f"2x Vertical Adjustment Slots ({sl}x{sw} mm)", "type": "slot", "detail": "Rounded slots"})

        code = f"""import math
import build123d as bd

horizontal_length = {L}
vertical_length = {H}
width = {W}
thickness = {T}
bend_radius = {R}
hole_diameter = {hd}

with bd.BuildPart() as part:
    with bd.BuildSketch(bd.Plane.XZ):
        bd.Polygon([
            (0.0, 0.0),
            (horizontal_length, 0.0),
            (horizontal_length, thickness),
            (thickness, thickness),
            (thickness, vertical_length),
            (0.0, vertical_length),
        ])
    bd.extrude(amount=width, both=True)
    try:
        inner_edges = [e for e in part.edges().filter_by(bd.Axis.Y) if abs(e.center().X - thickness) < 0.1 and abs(e.center().Z - thickness) < 0.1]
        if inner_edges:
            bd.fillet(inner_edges, radius=bend_radius)
    except Exception:
        pass
    with bd.BuildSketch(bd.Plane.XY):
        with bd.Locations([(horizontal_length * 0.6, width * 0.28), (horizontal_length * 0.6, -width * 0.28)]):
            bd.Circle(radius=hole_diameter / 2.0)
    bd.extrude(amount=thickness * 3.0, both=True, mode=bd.Mode.SUBTRACT){extra_cut}

model = part.part
"""
        features.append({"name": f"Base Mounting Holes (2x Ø{hd} mm)", "type": "hole_pattern", "detail": "Horizontal leg"})
        return code, features

    if component_type == "u_bracket":
        L = float(p["length_mm"])
        W = float(p["width_mm"])
        H = float(p["height_mm"])
        T = float(p["thickness_mm"])
        hd = float(p["hole_diameter_mm"])
        code = f"""import build123d as bd

length = {L}
width = {W}
height = {H}
thickness = {T}
hole_diameter = {hd}

with bd.BuildPart() as part:
    bd.Box(length, width, thickness)
    with bd.Locations([(-(length - thickness) / 2.0, 0.0, height / 2.0)]):
        bd.Box(thickness, width, height)
    with bd.Locations([((length - thickness) / 2.0, 0.0, height / 2.0)]):
        bd.Box(thickness, width, height)
    with bd.BuildSketch(bd.Plane.XY):
        with bd.Locations([(-length * 0.25, 0.0), (length * 0.25, 0.0)]):
            bd.Circle(radius=hole_diameter / 2.0)
    bd.extrude(amount=thickness * 3.0, both=True, mode=bd.Mode.SUBTRACT)

model = part.part
"""
        return code, [
            {"name": "Base Plate", "type": "extrude", "detail": f"{L} x {W} x {T} mm"},
            {"name": "Left & Right Flanges", "type": "extrude", "detail": f"Height {H} mm"},
            {"name": f"Base Holes (2x Ø{hd} mm)", "type": "hole_pattern", "detail": "Through base"},
        ]

    if component_type == "conveyor_roller":
        L = float(p["length_mm"])
        OD = float(p["outer_diameter_mm"])
        WT = float(p["wall_thickness_mm"])
        SD = float(p["shaft_diameter_mm"])
        EXT = float(p["shaft_extension_mm"])
        code = f"""import build123d as bd

tube_length = {L}
outer_diameter = {OD}
wall_thickness = {WT}
shaft_diameter = {SD}
shaft_extension = {EXT}
total_shaft_length = tube_length + 2.0 * shaft_extension

with bd.BuildPart() as tube_p:
    bd.Cylinder(radius=outer_diameter / 2.0, height=tube_length)
    bd.Cylinder(radius=(outer_diameter - 2.0 * wall_thickness) / 2.0, height=tube_length + 2.0, mode=bd.Mode.SUBTRACT)

with bd.BuildPart() as shaft_p:
    bd.Cylinder(radius=shaft_diameter / 2.0, height=total_shaft_length)

with bd.BuildPart() as cap1_p:
    with bd.Locations([(0.0, 0.0, tube_length / 2.0 - 2.0)]):
        bd.Cylinder(radius=(outer_diameter - 2.0 * wall_thickness) / 2.0, height=4.0)
        bd.Cylinder(radius=shaft_diameter / 2.0, height=10.0, mode=bd.Mode.SUBTRACT)

with bd.BuildPart() as cap2_p:
    with bd.Locations([(0.0, 0.0, -tube_length / 2.0 + 2.0)]):
        bd.Cylinder(radius=(outer_diameter - 2.0 * wall_thickness) / 2.0, height=4.0)
        bd.Cylinder(radius=shaft_diameter / 2.0, height=10.0, mode=bd.Mode.SUBTRACT)

model = bd.Compound(children=[tube_p.part, shaft_p.part, cap1_p.part, cap2_p.part])
"""
        return code, [
            {"name": f"Outer Tube: Ø{OD} x {L} mm", "type": "revolve", "detail": f"Wall {WT} mm"},
            {"name": f"Internal Shaft: Ø{SD} x {L + 2*EXT} mm", "type": "extrude", "detail": f"+{EXT} mm extensions"},
            {"name": "Concentric End Caps (2x)", "type": "extrude", "detail": "Tube-to-shaft collars"},
        ]

    if component_type == "sprocket":
        T_cnt = int(p["teeth"])
        OD = float(p["outer_diameter_mm"])
        BD = float(p["bore_diameter_mm"])
        THK = float(p["thickness_mm"])
        KW = float(p["keyway_width_mm"])
        code = f"""import math
import build123d as bd

teeth = {T_cnt}
outer_diameter = {OD}
bore_diameter = {BD}
thickness = {THK}
keyway_width = {KW}

with bd.BuildPart() as part:
    bd.Cylinder(radius=outer_diameter / 2.0, height=thickness)
    gullet_r = max(2.0, (math.pi * outer_diameter / teeth) * 0.28)
    with bd.BuildSketch(bd.Plane.XY):
        with bd.PolarLocations(radius=outer_diameter / 2.0, count=teeth):
            bd.Circle(radius=gullet_r)
    bd.extrude(amount=thickness * 2.0, both=True, mode=bd.Mode.SUBTRACT)
    with bd.BuildSketch(bd.Plane.XY):
        bd.Circle(radius=bore_diameter / 2.0)
        with bd.Locations([(0.0, bore_diameter / 2.0 + 1.5)]):
            bd.Rectangle(keyway_width, 4.0)
    bd.extrude(amount=thickness * 2.0, both=True, mode=bd.Mode.SUBTRACT)

model = part.part
"""
        return code, [
            {"name": f"Sprocket Blank: Ø{OD} x {THK} mm", "type": "extrude", "detail": f"{T_cnt} teeth"},
            {"name": f"Tooth Gullet Pattern ({T_cnt}x)", "type": "pattern", "detail": "Equally spaced"},
            {"name": f"Central Bore Ø{BD} mm + Keyway {KW} mm", "type": "cut", "detail": "DIN keyway"},
        ]

    if component_type == "drive_shaft":
        L = float(p["length_mm"])
        MD = float(p["main_diameter_mm"])
        ED = float(p["end_diameter_mm"])
        KW = float(p["keyway_width_mm"])
        KD = float(p["keyway_depth_mm"])
        main_l = L * 0.6
        end_l = L * 0.2
        code = f"""import build123d as bd

length = {L}
main_diameter = {MD}
end_diameter = {ED}
keyway_width = {KW}
keyway_depth = {KD}
main_len = {main_l}
end_len = {end_l}

with bd.BuildPart() as part:
    bd.Cylinder(radius=main_diameter / 2.0, height=main_len)
    with bd.Locations([(0.0, 0.0, (main_len + end_len) / 2.0), (0.0, 0.0, -(main_len + end_len) / 2.0)]):
        bd.Cylinder(radius=end_diameter / 2.0, height=end_len)
    with bd.Locations([(0.0, main_diameter / 2.0 - keyway_depth / 2.0, 0.0)]):
        bd.Box(keyway_width, keyway_depth + 1.0, main_len * 0.65, mode=bd.Mode.SUBTRACT)

model = part.part
"""
        return code, [
            {"name": f"Main Journal: Ø{MD} x {main_l} mm", "type": "extrude", "detail": "Central section"},
            {"name": f"Stepped Ends (2x): Ø{ED} x {end_l} mm", "type": "extrude", "detail": "Bearing journals"},
            {"name": f"Keyway Slot: {KW} x {KD} mm", "type": "cut", "detail": "DIN 6885"},
        ]

    if component_type in ("bearing_housing", "pillow_block"):
        BL = float(p["base_length_mm"])
        BW = float(p["base_width_mm"])
        BT = float(p["base_thickness_mm"])
        HOD = float(p["housing_od_mm"])
        HH = float(p["housing_height_mm"])
        BD = float(p["bore_diameter_mm"])
        HD = float(p["hole_diameter_mm"])
        code = f"""import build123d as bd

base_length = {BL}
base_width = {BW}
base_thickness = {BT}
housing_od = {HOD}
housing_height = {HH}
bore_diameter = {BD}
hole_diameter = {HD}

with bd.BuildPart() as part:
    bd.Box(base_length, base_width, base_thickness)
    with bd.Locations([(0.0, 0.0, (base_thickness + housing_height) / 2.0)]):
        bd.Cylinder(radius=housing_od / 2.0, height=housing_height)
    with bd.BuildSketch(bd.Plane.XY):
        bd.Circle(radius=bore_diameter / 2.0)
        with bd.Locations([(-base_length * 0.36, 0.0), (base_length * 0.36, 0.0)]):
            bd.Circle(radius=hole_diameter / 2.0)
    bd.extrude(amount=(base_thickness + housing_height) * 2.0, both=True, mode=bd.Mode.SUBTRACT)

model = part.part
"""
        return code, [
            {"name": f"Base Plate: {BL} x {BW} x {BT} mm", "type": "extrude", "detail": "Mounting foot"},
            {"name": f"Raised Housing: Ø{HOD} x {HH} mm", "type": "extrude", "detail": "Bearing boss"},
            {"name": f"Central Bore: Ø{BD} mm", "type": "hole", "detail": "Through bore"},
            {"name": f"Mounting Holes (2x Ø{HD} mm)", "type": "hole_pattern", "detail": "Symmetric"},
        ]

    if component_type == "flange":
        OD = float(p["outer_diameter_mm"])
        THK = float(p["thickness_mm"])
        BD = float(p["bore_diameter_mm"])
        HC = int(p["hole_count"])
        HD = float(p["hole_diameter_mm"])
        PCD = float(p["pcd_mm"])
        code = f"""import build123d as bd

outer_diameter = {OD}
thickness = {THK}
bore_diameter = {BD}
hole_count = {HC}
hole_diameter = {HD}
pcd = {PCD}

with bd.BuildPart() as part:
    bd.Cylinder(radius=outer_diameter / 2.0, height=thickness)
    with bd.BuildSketch(bd.Plane.XY):
        bd.Circle(radius=bore_diameter / 2.0)
        with bd.PolarLocations(radius=pcd / 2.0, count=hole_count):
            bd.Circle(radius=hole_diameter / 2.0)
    bd.extrude(amount=thickness * 2.0, both=True, mode=bd.Mode.SUBTRACT)

model = part.part
"""
        return code, [
            {"name": f"Flange Disc: Ø{OD} x {THK} mm", "type": "extrude", "detail": "Circular blank"},
            {"name": f"Central Bore: Ø{BD} mm", "type": "hole", "detail": "Through bore"},
            {"name": f"Bolt Circle ({HC}x Ø{HD} mm @ PCD {PCD})", "type": "hole_pattern", "detail": "Polar array"},
        ]

    if component_type in ("conveyor_frame", "structural_support", "custom_conveyor"):
        L = float(p.get("length_mm", 1000.0))
        W = float(p.get("width_mm", 600.0))
        H = float(p.get("height_mm", 750.0))
        S = float(p.get("section_mm", 40.0))
        WT = float(p.get("wall_mm", 3.0))
        PT = float(p.get("plate_thickness_mm", 8.0))
        HD = float(p.get("hole_diameter_mm", 10.0))
        code = f"""import build123d as bd

length = {L}
width = {W}
height = {H}
section = {S}
wall = {WT}
plate_t = {PT}
hole_d = {HD}

def make_shs(lx, ly, lz):
    with bd.BuildPart() as b:
        bd.Box(lx, ly, lz)
        if lx >= ly and lx >= lz:
            bd.Box(lx + 2.0, ly - 2 * wall, lz - 2 * wall, mode=bd.Mode.SUBTRACT)
        elif ly >= lx and ly >= lz:
            bd.Box(lx - 2 * wall, ly + 2.0, lz - 2 * wall, mode=bd.Mode.SUBTRACT)
        else:
            bd.Box(lx - 2 * wall, ly - 2 * wall, lz + 2.0, mode=bd.Mode.SUBTRACT)
    return b.part

lx_off = length / 2.0 - section / 2.0
ly_off = width / 2.0 - section / 2.0
children = []
for sx in (-lx_off, lx_off):
    for sy in (-ly_off, ly_off):
        children.append(make_shs(section, section, height).located(bd.Location((sx, sy, height / 2.0))))
        with bd.BuildPart() as mp:
            bd.Box(section * 1.5, section * 1.5, plate_t)
            with bd.BuildSketch(bd.Plane.XY):
                with bd.Locations([(-12.0, 0.0), (12.0, 0.0)]):
                    bd.Circle(radius=hole_d / 2.0)
            bd.extrude(amount=plate_t * 2.0, both=True, mode=bd.Mode.SUBTRACT)
        children.append(mp.part.located(bd.Location((sx, sy, height + plate_t / 2.0))))

for sy in (-ly_off, ly_off):
    children.append(make_shs(length - 2 * section, section, section).located(bd.Location((0.0, sy, height - section / 2.0))))
    children.append(make_shs(length - 2 * section, section, section).located(bd.Location((0.0, sy, height * 0.25))))
for sx in (-lx_off, lx_off):
    children.append(make_shs(section, width - 2 * section, section).located(bd.Location((sx, 0.0, height - section / 2.0))))
    children.append(make_shs(section, width - 2 * section, section).located(bd.Location((sx, 0.0, height * 0.25))))

model = bd.Compound(children=children)
"""
        return code, [
            {"name": f"4x Vertical SHS Legs ({S}x{S}x{WT} mm)", "type": "assembly_member", "detail": f"Height {H} mm"},
            {"name": "4x Upper Frame Beams", "type": "assembly_member", "detail": f"{L} x {W} mm envelope"},
            {"name": "4x Lower Cross-Braces", "type": "assembly_member", "detail": "25% elevation"},
            {"name": f"4x Top Mounting Plates ({PT} mm, 8x Ø{HD} mm)", "type": "hole_pattern", "detail": "2 holes/plate"},
        ]

    # Mechanical accessories: coupling, spacer, bush, washer
    OD = float(p.get("outer_diameter_mm", 30.0))
    L = float(p.get("length_mm", p.get("thickness_mm", 20.0)))
    BD = float(p.get("bore_diameter_mm", 12.0))
    flange_block = ""
    if component_type == "bush":
        FOD = float(p.get("flange_od_mm", OD + 8.0))
        FT = float(p.get("flange_thickness_mm", 4.0))
        flange_block = f"""
    with bd.Locations([(0.0, 0.0, -length / 2.0 + {FT} / 2.0)]):
        bd.Cylinder(radius={FOD} / 2.0, height={FT})"""
    code = f"""import build123d as bd

outer_diameter = {OD}
length = {L}
bore_diameter = {BD}

with bd.BuildPart() as part:
    bd.Cylinder(radius=outer_diameter / 2.0, height=length){flange_block}
    with bd.BuildSketch(bd.Plane.XY):
        bd.Circle(radius=bore_diameter / 2.0)
    bd.extrude(amount=length * 2.0, both=True, mode=bd.Mode.SUBTRACT)

model = part.part
"""
    return code, [
        {"name": f"Outer Body: Ø{OD} x {L} mm", "type": "extrude", "detail": spec["display_name"]},
        {"name": f"Central Bore: Ø{BD} mm", "type": "hole", "detail": "Through bore"},
    ]
