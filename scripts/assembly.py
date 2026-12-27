"""Turn finished parts into voxels, place the models and draw the assembly picture.

Axes: x to the right, y away from the viewer (front is low y), z up. One voxel is one bead.
"""
from __future__ import annotations

import math

from reportlab.lib.colors import HexColor, black, white

from hama_palette import COLORS

HEX = {c[0]: c[2] for c in COLORS}


def model_voxels(model: dict, parts: dict) -> dict:
    """Voxels {(x, y, z): colour code} in the model's own coordinates."""
    voxels: dict = {}
    kind = model["type"]
    if kind == "cross":
        a, b = model["slots"]
        height = 1 + max(r for p in parts.values() for _, r in p)
        for (c, r), code in parts["part_1"].items():
            voxels[(c - a, 0, height - 1 - r)] = code
        for (c, r), code in parts["part_2"].items():
            voxels[(0, c - b, height - 1 - r)] = code
    elif kind == "finial":
        voxels = finial_voxels(model["size"], parts["main"], parts["half_1"])
    elif kind == "pyramid" and model.get("style") == "smooth":
        w, code = model["width"], next(iter(parts["wide_1"].values()))
        rows = 1 + max(r for _, r in parts["wide_1"])
        # Height of a sloped face with slant length "rows" over half the base.
        levels = max(1, round(math.sqrt(rows ** 2 - (w / 2) ** 2)))
        for z in range(levels):
            inset = int(z * (w / 2) / levels)
            for x in range(inset, w - inset):
                for y in range(inset, w - inset):
                    if min(x - inset, y - inset, w - 1 - inset - x, w - 1 - inset - y) == 0:
                        voxels[(x, y, z)] = code
    elif kind == "pyramid":
        for index, key in enumerate(parts):
            inset = index // model["step_height"]
            for (c, r), code in parts[key].items():
                voxels[(c + inset, r + inset, index)] = code
    else:
        w, d, h = model["width"], model["depth"], model["height"]
        gable = (d + 1) // 2 if kind == "house" else 0
        for face in ("front", "back", "left", "right", "floor"):
            if face not in parts:
                continue
            top = h + gable if face in ("left", "right") else h
            for (c, r), code in parts[face].items():
                z = top - 1 - r
                point = {"front": (c, 0, z), "back": (w - 1 - c, d - 1, z), "left": (0, d - 1 - c, z),
                         "right": (w - 1, c, z), "floor": (c, d - 1 - r, 0)}[face]
                voxels[point] = code
        if kind == "house":
            # The sloped roof is drawn as steps resting on the gables.
            roof = next(iter(parts["roof_front"].values()))
            over = 1 if model.get("overhang", True) else 0
            for x in range(-over, w + over):
                for k in range(0, (d + 1) // 2 + 1):
                    z = h + k
                    voxels[(x, k - 1, z)] = roof
                    voxels[(x, d - k, z)] = roof
        for number, dormer in enumerate(model.get("dormers_placed") or [], 1):
            voxels.update(dormer_voxels(dormer, parts, f"dormer{number}", d, h))
        if "lid" in parts:
            over = model.get("cornice", 0)
            for (c, r), code in parts["lid"].items():
                voxels[(c - over, d - 1 + over - r, h)] = code
        if model.get("turret_placed"):
            turret_voxels(model["turret_placed"], parts, voxels, d)
    return voxels


def finial_voxels(size: int, main: dict, half: dict) -> dict:
    """The full silhouette faces front; the two half balls point to the front and the back."""
    mid = size // 2
    height = 1 + max(r for _, r in main)
    voxels = {(c, mid, height - 1 - r): code for (c, r), code in main.items()}
    ball_top = height - size
    for (c, r), code in half.items():
        z = height - 1 - (ball_top + r)
        voxels[(mid, c, z)] = voxels[(mid, size - 1 - c, z)] = code
    return voxels


def turret_voxels(turret: dict, parts: dict, voxels: dict, d: int) -> None:
    """Add the ridge turret to the house. Its cut walls straddle the ridge, so the roof wins overlaps."""
    size, x0 = turret["size"], turret["x"]
    ridge = max(z for _, _, z in voxels)
    base = ridge + 1 - turret["cut"]
    top = turret["height"] + turret["cut"]
    y0 = (d - size) // 2
    for face in ("front", "back", "left", "right"):
        for (c, r), code in parts[f"turret_{face}"].items():
            x, y = {"front": (c, 0), "back": (size - 1 - c, size - 1), "left": (0, size - 1 - c),
                    "right": (size - 1, c)}[face]
            voxels.setdefault((x0 + x, y0 + y, base + top - 1 - r), code)
    level, inset = base + top, 0
    layers = [k for k in parts if k.startswith("turret_layer_")]
    for index, key in enumerate(layers):
        inset = index // turret["step"]
        for (c, r), code in parts[key].items():
            voxels[(x0 + inset + c, y0 + inset + r, level)] = code
        level += 1
    if "turret_finial_main" in parts:
        shift = (size - 5) // 2
        for (x, y, z), code in finial_voxels(5, parts["turret_finial_main"], parts["turret_finial_half_1"]).items():
            voxels[(x0 + shift + x, y0 + shift + y, level + z)] = code


def dormer_voxels(dormer: dict, parts: dict, prefix: str, d: int, h: int) -> dict:
    """The dormer's front is at the eave; its base sits just above the stepped main roof."""
    x0, dw, dh = dormer["x"], dormer["width"], dormer["height"]
    gable = (dw + 1) // 2
    base = h + 2
    voxels = {}
    for (c, r), code in parts[f"{prefix}_front"].items():
        voxels[(x0 + c, 0, base + dh + gable - 1 - r)] = code
    wall = next(iter(parts[f"{prefix}_side_right"].values()))
    for y in range(1, dh):
        for z in range(base + y, base + dh):
            voxels[(x0, y, z)] = voxels[(x0 + dw - 1, y, z)] = wall
    roof = next(iter(parts[f"{prefix}_roof_left"].values()))
    for k in range(gable + 1):
        z = base + dh - 1 + k
        for y in range(0, z - h - 1):
            voxels[(x0 + k - 1, y, z)] = voxels[(x0 + dw - k, y, z)] = roof
    if dormer["side"] == "back":
        voxels = {(x, d - 1 - y, z): v for (x, y, z), v in voxels.items()}
    return voxels


def normalise(voxels: dict, rotate: int) -> dict:
    """Rotate in quarter turns around z and move the footprint to start at 0, 0."""
    if rotate % 90:
        raise ValueError("rotate måste vara 0, 90, 180 eller 270.")
    for _ in range(rotate // 90 % 4):
        voxels = {(-y, x, z): v for (x, y, z), v in voxels.items()}
    min_x = min(x for x, _, _ in voxels)
    min_y = min(y for _, y, _ in voxels)
    return {(x - min_x, y - min_y, z): v for (x, y, z), v in voxels.items()}


def footprint(voxels: dict) -> tuple[int, int]:
    return 1 + max(x for x, _, _ in voxels), 1 + max(y for _, y, _ in voxels)


def place(built: list) -> list:
    """Return [(name, voxels)] in common coordinates. "at", "on" and "rotate" come from the spec."""
    placed: dict = {}
    occupied: set = set()
    result = []
    next_x = 0
    for model, parts in built:
        voxels = normalise(model_voxels(model, parts), model.get("rotate", 0))
        width, depth = footprint(voxels)
        base_z, at = 0, model.get("at")
        if model.get("on"):
            if model["on"] not in placed:
                raise ValueError(f"on: {model['on']!r} måste vara en modell som står före i listan.")
            below = placed[model["on"]]
            base_z = 1 + max(z for _, _, z in below)
            if at is None:
                xs = [x for x, _, _ in below]
                ys = [y for _, y, _ in below]
                at = [(min(xs) + max(xs) + 1 - width) // 2, (min(ys) + max(ys) + 1 - depth) // 2]
        if at is None:
            at = [next_x, 0]
        moved = {(x + at[0], y + at[1], z + base_z): v for (x, y, z), v in voxels.items()}
        if occupied & set(moved):
            raise ValueError(f"{model['name']} krockar med en annan modell. Flytta den med \"at\" "
                             "eller ta bort takutsprånget med \"overhang\": false.")
        occupied |= set(moved)
        placed[model["name"]] = moved
        next_x = max(next_x, max(x for x, _, _ in moved) + 3)
        result.append((model["name"], moved))
    return result


def shade(hex_colour: str, factor: float):
    base = HexColor(hex_colour)
    return type(base)(base.red * factor, base.green * factor, base.blue * factor)


def draw_isometric(pdf, placed: list, left: float, bottom: float, width: float, height: float) -> None:
    """Draw the models seen from the front right and above (painter's algorithm)."""
    voxels = {k: v for _, part in placed for k, v in part.items()}
    cos = math.cos(math.radians(30))

    def project(x, y, z):
        return (x + y) * cos, z + (y - x) * 0.5

    corners = [project(x + i, y + j, z + k) for x, y, z in voxels for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    min_x, max_x = min(c[0] for c in corners), max(c[0] for c in corners)
    min_y, max_y = min(c[1] for c in corners), max(c[1] for c in corners)
    scale = min(width / (max_x - min_x), height / (max_y - min_y))
    off_x = left + (width - (max_x - min_x) * scale) / 2 - min_x * scale
    off_y = bottom + (height - (max_y - min_y) * scale) / 2 - min_y * scale

    faces = (  # neighbour that hides the face, corner offsets, light
        ((0, -1, 0), ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)), 0.88),
        ((1, 0, 0), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)), 0.72),
        ((0, 0, 1), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)), 1.0),
    )
    pdf.setLineWidth(0.2)
    pdf.setStrokeColor(HexColor("#666666"))
    for x, y, z in sorted(voxels, key=lambda v: v[0] - v[1] + v[2]):
        for (dx, dy, dz), offsets, light in faces:
            if (x + dx, y + dy, z + dz) in voxels:
                continue
            path = pdf.beginPath()
            for number, (i, j, k) in enumerate(offsets):
                px, py = project(x + i, y + j, z + k)
                point = (off_x + px * scale, off_y + py * scale)
                (path.moveTo if number == 0 else path.lineTo)(*point)
            path.close()
            pdf.setFillColor(shade(HEX[voxels[(x, y, z)]], light))
            pdf.drawPath(path, fill=1, stroke=1)


def draw_plan(pdf, placed: list, left: float, bottom: float, width: float, height: float) -> None:
    """Ground plan seen from above, numbered. The front is at the bottom."""
    boxes = []
    for name, voxels in placed:
        xs = [x for x, _, _ in voxels]
        ys = [y for _, y, _ in voxels]
        boxes.append((name, min(xs), min(ys), max(xs) + 1, max(ys) + 1))
    min_x, min_y = min(b[1] for b in boxes), min(b[2] for b in boxes)
    scale = min(width / (max(b[3] for b in boxes) - min_x), height / (max(b[4] for b in boxes) - min_y), 6)
    for number, (_, x0, y0, x1, y1) in enumerate(boxes, 1):
        x, y = left + (x0 - min_x) * scale, bottom + (y0 - min_y) * scale
        pdf.setStrokeColor(black)
        pdf.setFillColor(white)
        pdf.setLineWidth(0.8)
        pdf.rect(x, y, (x1 - x0) * scale, (y1 - y0) * scale, fill=0)
        pdf.setFillColor(black)
        pdf.setFont("Helvetica-Bold", 10)
        # Stacked models share a footprint, so the labels are spread sideways.
        pdf.drawString(x + 2 + (number - 1) * 9, y + 2, str(number))
