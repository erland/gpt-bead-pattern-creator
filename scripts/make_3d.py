#!/usr/bin/env python3
"""Make 1:1 scale PDF parts for glued 3D models in Hama Midi: crossed parts, boxes, houses, roofs, finials.

One bead is treated as a 5 mm cube, so a flat part is one unit thick.
Input (--spec) is JSON:
    {"models": [
      {"type": "house", "name": "Stugan", "width": 15, "depth": 12, "height": 10,
       "colors": {"walls": "H05", "roof": "H12", "floor": "H10", "door": "H21", "window": "H09"},
       "door": true, "windows": true,
       "decor": {"front": {"legend": {"y": "H03"}, "rows": ["..yy.."]}}},
      {"type": "box", "width": 10, "depth": 10, "height": 8, "lid": true,
       "colors": {"walls": "H08", "floor": "H08", "lid": "H03"}},
      {"type": "cross", "name": "Granen",
       "parts": [{"legend": {"g": "H10"}, "rows": [...]}, {"legend": {"g": "H10"}, "rows": [...]}]},
      {"type": "pyramid", "name": "Tornspiran", "width": 9, "step_height": 2, "on": "Tornet"},
      {"type": "finial", "name": "Korset", "size": 5, "weathercock": false, "on": "Tornspiran"}
    ]}
Placement for the assembly picture: "at": [x, y] (front left corner), "on": "<name>", "rotate": 90.
A house takes "overhang": false for a roof that ends at the gables, and has no floor unless "floor": true.
A house also takes "turret": {"size": 6, "height": 6} for a ridge turret with spire and cross.
A box takes "floor": false, and "cornice": 1 (with "lid") for a lid that sticks out around the walls.
Sizes are outer sizes in beads. Decor rows are drawn from the top left of a part; "." keeps the base colour.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

from reportlab.lib.colors import HexColor, black
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).resolve().parent))
import assembly  # noqa: E402
import preview  # noqa: E402
from make_pattern import (BOARD, BY_CODE, PITCH_MM, SYMBOLS, available, bead,  # noqa: E402
                          grid_from_spec, profile, ruler)

MIN_SIZE = 6
MAX_SIZE = 2 * BOARD  # a part may span two joined boards in each direction
DEFAULTS = {"walls": "H05", "roof": "H12", "floor": "H10", "door": "H21", "window": "H09", "lid": "H03", "finial": "H03",
            "turret": "H18", "spire": "H18"}
ROOF_SLOPE = 0.7071  # half the depth on a 45 degree slope: depth / 2 * sqrt(2)


def connected(cells) -> bool:
    cells = set(cells)
    if not cells:
        return False
    todo = [next(iter(cells))]
    seen = set(todo)
    while todo:
        x, y = todo.pop()
        for n in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if n in cells and n not in seen:
                seen.add(n)
                todo.append(n)
    return seen == cells


def finger(i: int, n: int) -> bool:
    """True for the first owner of an edge. Teeth are two beads wide and symmetric."""
    return (min(i, n - 1 - i) // 2) % 2 == 0


def shell_owners(w: int, d: int, h: int, floor: bool = True) -> dict:
    """Give every outer voxel of an open-topped box to exactly one face. Front is y=0."""
    owners = {}
    for x in range(w):
        for y in range(d):
            for z in range(h):
                xs, ys = x in (0, w - 1), y in (0, d - 1)
                if not (xs or ys or (floor and z == 0)):
                    continue
                side = "left" if x == 0 else "right"
                end = "front" if y == 0 else "back"
                if floor and z == 0:
                    if xs and not ys:
                        face = "floor" if finger(y - 1, d - 2) else side
                    elif ys and not xs:
                        face = "floor" if finger(x - 1, w - 2) else end
                    else:
                        face = "floor"
                elif xs and ys:
                    face = end if finger(z - floor, h - floor) else side
                else:
                    face = end if ys else side
                owners[(x, y, z)] = face
    return owners


def to_2d(face: str, x: int, y: int, z: int, w: int, d: int, top: int) -> tuple[int, int]:
    """(column, row) as seen from outside, row 0 at the top. The floor is seen from above."""
    if face == "floor":
        return x, d - 1 - y
    column = {"front": x, "back": w - 1 - x, "left": d - 1 - y, "right": y}[face]
    return column, top - 1 - z


def check_size(name: str, value, low=MIN_SIZE, high=MAX_SIZE) -> int:
    if not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{name} måste vara ett heltal mellan {low} och {high}.")
    return value


def colour(model: dict, key: str) -> str:
    code = (model.get("colors") or {}).get(key, DEFAULTS[key])
    available([code])
    return code


def rect(cells: dict, left: int, top: int, width: int, height: int, code: str) -> None:
    for c in range(left, left + width):
        for r in range(top, top + height):
            if (c, r) in cells:
                cells[(c, r)] = code


def add_openings(model: dict, parts: dict, w: int, d: int, h: int, top: int) -> None:
    wall_top = top - h  # first row of the rectangular wall on tall parts
    if model.get("door", True) and h >= 7:
        dw, dh = 3 if w < 12 else 4, min(h - 2, 7)
        ground = 1 if model["floor"] else 0
        rect(parts["front"], (w - dw) // 2, top - ground - dh, dw, dh + 1 - ground, colour(model, "door"))
    if not model.get("windows", True) or h < 7:
        return
    glass = colour(model, "window")
    for face, width in (("front", w), ("back", w), ("left", d), ("right", d)):
        if face == "front":
            if width >= 15:
                for left in (2, width - 5):
                    rect(parts[face], left, wall_top + 2, 3, 3, glass)
        elif width >= 9:
            rect(parts[face], (width - 3) // 2, wall_top + 2, 3, 3, glass)


def apply_decor(model: dict, parts: dict) -> None:
    for face, decor in (model.get("decor") or {}).items():
        if face not in parts:
            raise ValueError(f"Okänd del i decor: {face}. Välj bland {', '.join(parts)}.")
        legend, rows = decor.get("legend") or {}, decor.get("rows") or []
        available(list(legend.values()) or None)
        for r, text in enumerate(rows):
            for c, char in enumerate(text):
                if char in ". ":
                    continue
                if char not in legend:
                    raise ValueError(f"decor {face}: tecknet {char!r} saknas i legend.")
                if (c, r) not in parts[face]:
                    raise ValueError(f"decor {face}: rad {r + 1}, kolumn {c + 1} ligger utanför delen.")
                parts[face][(c, r)] = legend[char]


def add_dormers(model: dict, parts: dict, w: int, d: int, h: int) -> None:
    """Dormers glued on the sloped roof. Both roofs slope 45 degrees, so the sides are stepped triangles."""
    used: dict = {}
    placed = []
    for number, dormer in enumerate(model.get("dormers") or [], 1):
        side = dormer.get("side", "front")
        if side not in ("front", "back"):
            raise ValueError("Takkupans side måste vara front eller back.")
        dw = check_size("takkupans width", dormer.get("width", 5), 5, 11)
        dh = check_size("takkupans height", dormer.get("height", 4), 3, 8)
        gable = (dw + 1) // 2
        need = 2 * (dh + gable + 1) - 1
        if need > d:
            raise ValueError(f"Takkupan får inte plats under nocken: depth måste vara minst {need}, "
                             "eller gör kupan lägre eller smalare.")
        # "x" is the leftmost column of the dormer counted from 1, seen from the front of the house.
        x0 = dormer["x"] - 1 if "x" in dormer else (w - dw) // 2
        if not 1 <= x0 <= w - 1 - dw:
            raise ValueError("Takkupan måste ligga minst en ruta in från gavlarna.")
        columns = set(range(x0 - 1, x0 + dw + 1))
        if used.setdefault(side, set()) & columns:
            raise ValueError("Takkuporna sitter för nära varandra.")
        used[side] |= columns

        walls, roof = colour(model, "walls"), colour(model, "roof")
        front = {(c, r + gable): walls for c in range(dw) for r in range(dh)}
        for k in range(gable):
            for c in range(k, dw - k):
                front[(c, gable - 1 - k)] = walls
        if model.get("windows", True):
            rect(front, (dw - 3) // 2, gable, 3, dh - 1, colour(model, "window"))
        # Cheeks: column j steps back one row and starts one row higher, following the main roof.
        cheek = {(j, r): walls for j in range(dh - 1) for r in range(dh - 1 - j)}
        prefix = f"dormer{number}"
        parts[f"{prefix}_front"] = front
        parts[f"{prefix}_side_left"] = {(dh - 2 - c, r): v for (c, r), v in cheek.items()}  # front edge to the right
        parts[f"{prefix}_side_right"] = dict(cheek)
        slope = round(dw * ROOF_SLOPE) + 1
        for name, rows, mirrored in (("roof_left", slope + 1, True), ("roof_right", slope, False)):
            lengths = [dh + 1 + round(u * ROOF_SLOPE) for u in range(rows)]  # u counts from the eave
            longest = max(lengths)
            parts[f"{prefix}_{name}"] = {
                (longest - 1 - c if mirrored else c, rows - 1 - u): roof
                for u, length in enumerate(lengths) for c in range(length)}
        placed.append({"x": x0, "width": dw, "height": dh, "side": side})
    model["dormers_placed"] = placed


def build_box(model: dict) -> dict:
    house = model["type"] == "house"
    w = check_size("width", model.get("width"), high=MAX_SIZE - 2 if house else MAX_SIZE)
    d = check_size("depth", model.get("depth"))
    h = check_size("height", model.get("height"))
    gable = (d + 1) // 2 if house else 0
    if h + gable > MAX_SIZE:
        raise ValueError(f"Gaveln blir {h + gable} rutor hög; högst {MAX_SIZE} (två hopsatta plattor).")
    floor = bool(model.get("floor", not house))
    model["floor"] = floor
    cornice = model.get("cornice", 0)
    if cornice:
        if house or not model.get("lid"):
            raise ValueError("cornice kräver en box med lid.")
        check_size("cornice", cornice, 1, 2)
        check_size("lockets bredd", max(w, d) + 2 * cornice, high=MAX_SIZE)
    owners = shell_owners(w, d, h, floor)
    for k in range(gable):
        for y in range(k, d - k):
            owners[(0, y, h + k)] = "left"
            owners[(w - 1, y, h + k)] = "right"
    parts = {f: {} for f in ("front", "back", "left", "right", "floor") if floor or f != "floor"}
    base = {f: colour(model, "floor" if f == "floor" else "walls") for f in parts}
    for (x, y, z), face in owners.items():
        top = h + gable if face in ("left", "right") else h
        parts[face][to_2d(face, x, y, z, w, d, top)] = base[face]
    # Openings are placed in wall coordinates; gable parts are taller than the wall.
    for face in ("front", "back"):
        parts[face] = {(c, r + gable): v for (c, r), v in parts[face].items()}
    add_openings(model, parts, w, d, h, h + gable)
    for face in ("front", "back"):
        parts[face] = {(c, r - gable): v for (c, r), v in parts[face].items()}

    if house:
        roof = colour(model, "roof")
        length = round(d * ROOF_SLOPE) + 1
        if length + 1 > MAX_SIZE:
            raise ValueError("Taket får inte plats på en platta. Minska depth.")
        roof_width = w + 2 if model.get("overhang", True) else w
        for name, rows in (("roof_front", length + 1), ("roof_back", length)):
            parts[name] = {(c, r): roof for c in range(roof_width) for r in range(rows)}
        if model.get("dormers"):
            add_dormers(model, parts, w, d, h)
        if model.get("turret"):
            add_turret(model, parts, w, d)
    elif model.get("dormers") or model.get("turret"):
        raise ValueError("Takkupor och takryttare kan bara sitta på ett house.")
    elif model.get("lid"):
        lid = colour(model, "lid")
        parts["lid"] = {(c, r): lid for c in range(w + 2 * cornice) for r in range(d + 2 * cornice)}
        parts["lid_rim"] = {(c, r): lid for c in range(w - 2) for r in range(d - 2)}
    apply_decor(model, parts)
    return parts


def rings(w: int, d: int, step: int, code: str) -> dict:
    """Layers of a stepped roof, bottom first. A single bead cannot be ironed, so it stops before that."""
    parts = {}
    number = 0
    while min(w, d) > 1:
        ring = {(c, r): code for c in range(w) for r in range(d) if min(c, r, w - 1 - c, d - 1 - r) < 2}
        for _ in range(step):
            number += 1
            parts[f"layer_{number}"] = dict(ring)
        w, d = w - 2, d - 2
    return parts


def finial_parts(size: int, cross: bool, weathercock: bool, code: str) -> dict:
    """A ball with a cross: one full silhouette and two half balls glued across it."""
    if size not in (5, 7):
        raise ValueError("Kulans size måste vara 5 eller 7.")
    mid = size // 2
    ball = {(c, r) for c in range(size) for r in range(size)
            if (c - mid) ** 2 + (r - mid) ** 2 <= mid * mid + mid - 1}
    top: list = []
    if weathercock:
        top += [{mid - 2, mid + 1, mid + 2}, {mid - 2, mid - 1, mid, mid + 1}, {mid - 1, mid}, {mid}]
    if cross:
        top += [{mid}, set(range(size)), {mid}, {mid}, {mid}]
    main = {(c, r): code for r, columns in enumerate(top) for c in columns}
    main.update({(c, r + len(top)): code for c, r in ball})
    half = {(c, r): code for c, r in ball if c < mid}
    return {"main": main, "half_1": half, "half_2": dict(half)}


def build_finial(model: dict) -> dict:
    size = model.get("size", 5)
    model["size"] = size
    return finial_parts(size, model.get("cross", True), bool(model.get("weathercock")), colour(model, "finial"))


def add_turret(model: dict, parts: dict, w: int, d: int) -> None:
    """A small square turret astride the ridge: two walls have a V cut that sits on the 45 degree roof."""
    turret = dict(model["turret"])
    size = check_size("takryttarens size", turret.get("size", 6), 5, 9)
    height = check_size("takryttarens height", turret.get("height", 6), 4, 12)
    if size > d - 2:
        raise ValueError("Takryttaren är för bred för taket.")
    x0 = turret["x"] - 1 if "x" in turret else (w - size) // 2
    if not 0 <= x0 <= w - size:
        raise ValueError("Takryttaren måste stå inom husets bredd.")
    step = check_size("spire_step", turret.get("spire_step", 2), 1, 3)
    cut = (size - 1) // 2  # how far the roof drops from the ridge to the turret's outer walls
    total = height + cut
    walls = colour(model, "turret")
    faces: dict = {f: {} for f in ("front", "back", "left", "right")}
    for (x, y, z), face in shell_owners(size, size, total, floor=False).items():
        if z >= min(y, size - 1 - y):
            faces[face][to_2d(face, x, y, z, size, size, total)] = walls
    parts.update({f"turret_{face}": cells for face, cells in faces.items()})
    spire = rings(size, size, step, colour(model, "spire"))
    parts.update({f"turret_{key}": cells for key, cells in spire.items()})
    cross, cock = turret.get("cross", True), bool(turret.get("weathercock"))
    if cross or cock:
        finial = finial_parts(5, cross, cock, colour(model, "finial"))
        parts.update({f"turret_finial_{key}": cells for key, cells in finial.items()})
    model["turret_placed"] = {"x": x0, "size": size, "height": height, "step": step, "cut": cut}


def build_pyramid(model: dict) -> dict:
    """Stepped roof of stacked rings, or four flat triangles with "style": "smooth"."""
    if model.get("style", "stepped") == "smooth":
        return build_smooth_pyramid(model)
    if model.get("style", "stepped") != "stepped":
        raise ValueError("style måste vara stepped eller smooth.")
    w = check_size("width", model.get("width"), high=BOARD)
    d = check_size("depth", model.get("depth", w), high=BOARD)
    step = check_size("step_height", model.get("step_height", 2), 1, 3)
    code = colour(model, "roof")
    model.update(width=w, depth=d, step_height=step)
    return rings(w, d, step, code)


def build_smooth_pyramid(model: dict) -> dict:
    """Four flat triangles. The two narrow ones sit between the two wide ones."""
    w = check_size("width", model.get("width"), high=BOARD)
    if model.get("depth", w) != w:
        raise ValueError("Ett slätt pyramidtak måste vara kvadratiskt (depth = width).")
    step = check_size("step_height", model.get("step_height", 2), 2, 3)  # 1 would lie flat
    code = colour(model, "roof")
    model.update(width=w, depth=w, step_height=step)

    def triangle(base: int) -> dict:
        rows = step * ((base + 1) // 2)
        if rows > BOARD:
            raise ValueError(f"Takets trianglar blir {rows} rutor höga; minska width eller step_height.")
        cells = {}
        for i in range(rows):  # i counts from the bottom
            inset = i // step
            for c in range(inset, base - inset):
                cells[(c, rows - 1 - i)] = code
        return cells

    wide, narrow = triangle(w), triangle(w - 2)
    return {"wide_1": wide, "wide_2": dict(wide), "narrow_1": narrow, "narrow_2": dict(narrow)}


def pack(parts: list) -> list:
    """Place several small parts on as few boards as possible, one empty peg apart."""
    boards: list = []
    x = y = shelf = 0
    for part in sorted(parts, key=lambda p: (-extent(p)[1], -extent(p)[0])):
        width, height = extent(part)
        if boards and x + width > BOARD:
            x, y, shelf = 0, y + shelf + 1, 0
        if not boards or y + height > BOARD:
            boards.append({})
            x = y = shelf = 0
        boards[-1].update({(c + x, r + y): v for (c, r), v in part.items()})
        x, shelf = x + width + 1, max(shelf, height)
    return boards


def part_name(key: str) -> str:
    finial = {"main": "kula och kors", "half_1": "halv kula 1", "half_2": "halv kula 2"}
    if key in finial:
        return finial[key].capitalize()
    if key.startswith("turret_finial_"):
        return f"Takryttaren: {finial[key.removeprefix('turret_finial_')]}"
    if key.startswith("turret_"):
        rest = key.removeprefix("turret_")
        return "Takryttaren: " + (NAMES[rest].lower() if rest in NAMES else part_name(rest).lower())
    kind, _, number = key.partition("_")
    if kind.startswith("dormer"):
        names = {"front": "framsida", "side_left": "vänster sida", "side_right": "höger sida",
                 "roof_left": "vänster tak", "roof_right": "höger tak"}
        return f"Takkupa {kind[6:]}: {names[number]}"
    if kind == "layer":
        return f"Lager {number} (1 = underst)"
    if kind in ("wide", "narrow"):
        return f"{'Bred' if kind == 'wide' else 'Smal'} triangel {number}"
    return NAMES[key]


def pages(model: dict, parts: dict) -> list:
    """(heading, cells) for every board page of a model."""
    if model["type"] == "pyramid":
        small, heading = dict(parts), "Takets delar"
    elif model["type"] == "finial":
        small, heading = dict(parts), "Kulans delar"
    else:
        small = {k: p for k, p in parts.items() if k.startswith("turret_")}
        heading = "Takryttarens delar"
    result = [(part_name(k), p) for k, p in parts.items() if k not in small]
    if small:
        boards = pack(list(small.values()))
        result += [(f"{heading}, platta {n} av {len(boards)}", b) for n, b in enumerate(boards, 1)]
    return result


def tiles(part: dict) -> list:
    """Split a part over joined boards: [(label, cells)] with cells in board coordinates."""
    width, height = extent(part)
    across, down = math.ceil(width / BOARD), math.ceil(height / BOARD)
    left, top = (across * BOARD - width) // 2, (down * BOARD - height) // 2
    result = []
    for j in range(down):
        for i in range(across):
            cells = {(c + left - i * BOARD, r + top - j * BOARD): v for (c, r), v in part.items()
                     if 0 <= c + left - i * BOARD < BOARD and 0 <= r + top - j * BOARD < BOARD}
            if cells:
                label = f"rad {j + 1}, kolumn {i + 1} av {down} x {across} plattor" if across * down > 1 else ""
                result.append((label, cells))
    return result


def build_cross(model: dict) -> dict:
    specs = model.get("parts") or []
    if len(specs) != 2:
        raise ValueError("cross kräver exakt två delar i parts.")
    grids = [grid_from_spec(s) for s in specs]
    if any(max(len(g), len(g[0])) > MAX_SIZE for g in grids):
        raise ValueError(f"En del får vara högst {MAX_SIZE} rutor i varje riktning.")
    cells = [{(c, r): v for r, row in enumerate(g) for c, v in enumerate(row) if v} for g in grids]
    bottoms = [max(r for _, r in part) for part in cells]
    common = max(bottoms)
    cells = [{(c, r + common - b): v for (c, r), v in part.items()} for part, b in zip(cells, bottoms)]
    columns = []
    for spec, grid, part in zip(specs, grids, cells):
        column = spec.get("slot_column", (len(grid[0]) - 1) // 2 + 1) - 1  # 1-based in the spec
        columns.append(column)
        if not connected(part):
            raise ValueError("Varje del måste hänga ihop kant i kant (inte bara på snedden).")
    rows = [{r for c, r in part if c == column} for part, column in zip(cells, columns)]
    shared = sorted(rows[0] & rows[1])
    if len(shared) < 4 or shared != list(range(shared[0], shared[-1] + 1)):
        raise ValueError("Delarna måste ha minst 4 sammanhängande rader gemensamt längs skåran.")
    middle = shared[0] + len(shared) // 2
    # Part 1 is open from the top to the middle, part 2 from the middle to the bottom.
    cut = [{r for r in rows[0] if r < middle}, {r for r in rows[1] if r >= middle}]
    model["slots"] = columns
    parts = {}
    for name, part, column, removed in zip(("part_1", "part_2"), cells, columns, cut):
        rest = {k: v for k, v in part.items() if not (k[0] == column and k[1] in removed)}
        sides = {c > column for c, _ in rest if c != column}
        if len(sides) < 2 or not connected(rest):
            raise ValueError(f"{name} går isär av skåran. Gör figuren bredare runt mitten eller flytta slot_column.")
        parts[name] = rest
    return parts


NAMES = {"front": "Framsida", "back": "Baksida", "left": "Vänster gavel/sida", "right": "Höger gavel/sida",
         "floor": "Botten", "roof_front": "Tak fram", "roof_back": "Tak bak", "lid": "Lock",
         "lid_rim": "Lockets innerkant", "part_1": "Del 1 (skåra uppifrån)", "part_2": "Del 2 (skåra nedifrån)"}
STEPS = {
    "house": ["Ställ fram- och baksidan upp på ett plant bord.",
              "Limma dit gavlarna så att tapparna greppar i varandra. Spetsen ska vara uppåt.",
              "Limma Tak bak (den kortare) mot gavlarnas trappsteg, med nederkanten i höjd med väggens överkant.",
              "Limma Tak fram. Den går omlott över Tak bak i nocken."],
    "box": ["Ställ fram- och baksidan upp på ett plant bord.",
            "Limma dit sidorna så att tapparna greppar i varandra."],
    "finial": ["Limma en halv kula på var sida om kulan, tvärs emot, så att den blir rund runt om.",
               "Limma fast korset mitt på toppen."],
    "lid": ["Limma innerkanten mitt under locket. Locket ligger löst på lådan."],
    "pyramid": ["Limma lagren mitt på varandra, störst underst. Varje storlek finns step_height gånger.",
                "Ställ eller limma taket ovanpå tornet eller lådan."],
    "cross": ["Skjut ner del 2 i skåran på del 1 tills underkanterna möts.",
              "Sätt en droppe lim i korset om det glappar. Sitter det för trångt, ta bort en pärla längst in."],
}


def steps_for(model: dict) -> list[str]:
    if model["type"] == "pyramid" and model.get("style") == "smooth":
        return ["Prova ihop utan lim: de två smala trianglarna står mitt emot varandra, de breda täcker deras kanter.",
                "Limma kanterna så att topparna möts, och ställ taket på tornet eller lådan."]
    extra = STEPS["lid"] if model["type"] == "box" and model.get("lid") else []
    if model.get("dormers"):
        extra = extra + [
            "Takkupan: limma de trekantiga sidorna bakom framsidan, med den trappade kanten nedåt.",
            "Limma kupan på huvudtaket. Lägg sedan på kupans två takbitar, snedkanten mot huvudtaket."]
    if model.get("turret"):
        extra = extra + [
            "Takryttaren: limma ihop de fyra väggarna. De två med hack i nederkanten ska stå mitt emot varandra.",
            "Ställ den grensle över nocken och limma. Lägg spirans lager ovanpå, störst underst.",
            "Limma de halva kulorna tvärs på korset och ställ det överst."]
    steps = list(STEPS[model["type"]])
    if model.get("floor") and model["type"] in ("house", "box"):
        steps.insert(1, "Limma väggarna mot botten.")
    steps += extra
    return [s.replace("step_height", str(model.get("step_height", 2))) for s in steps]


def extent(part: dict) -> tuple[int, int]:
    return max(c for c, _ in part) + 1, max(r for _, r in part) + 1


def write_pdf(out: Path, built: list, title: str, age: int, pitch_mm: float) -> Counter:
    counts = Counter(v for _, parts in built for part in parts.values() for v in part.values())
    order = sorted(counts, key=lambda c: (-counts[c], c))
    symbols = dict(zip(order, SYMBOLS))
    page_w, page_h = A4
    left = 15 * mm
    pdf = canvas.Canvas(str(out), pagesize=A4)
    pdf.setTitle(title)
    y = page_h - 20 * mm

    def line(text, size=10, font="Helvetica", gap=5.2):
        nonlocal y
        if y < 30 * mm:
            pdf.showPage()
            y = page_h - 20 * mm
        pdf.setFillColor(black)
        pdf.setFont(font, size)
        pdf.drawString(left, y, text)
        y -= gap * mm

    line(title, 18, "Helvetica-Bold", 9)
    line(f"Ålder: {age} år. Hama Midi (5 mm). Kvadratisk platta 29 x 29. Antal pärlor: {sum(counts.values())}.")
    line("En vuxen stryker och limmar. Stryk delarna ordentligt och låt dem svalna under en tyngd.")
    if age < 8:
        line("3D-bygget är svårt för åldern: en vuxen sätter ihop delarna.")
    for model, parts in built:
        y -= 3 * mm
        line(model["name"], 13, "Helvetica-Bold", 6)
        for key, part in parts.items():
            w, h = extent(part)
            joined = math.ceil(w / BOARD) * math.ceil(h / BOARD)
            note = f". Sätt ihop {joined} plattor." if joined > 1 else ""
            line(f"- {part_name(key)}: {w} x {h} rutor ({w * pitch_mm / 10:g} x {h * pitch_mm / 10:g} cm), {len(part)} pärlor{note}")
        for number, step in enumerate(steps_for(model), 1):
            line(f"{number}. {step}", 9, gap=4.6)

    y -= 4 * mm
    line("Färg      Hama-kod   Namn                                   Antal", 10, "Helvetica-Bold", 6)
    for code in order:
        if y < 30 * mm:
            pdf.showPage()
            y = page_h - 20 * mm
        bead(pdf, left, y - 1.5 * mm, code, symbols[code], 5 * mm)
        pdf.setFillColor(black)
        pdf.setFont("Helvetica", 10)
        pdf.drawString(left + 18 * mm, y, code[1:])
        pdf.drawString(left + 38 * mm, y, BY_CODE[code][1])
        pdf.drawRightString(left + 115 * mm, y, str(counts[code]))
        y -= 5.6 * mm
    ruler(pdf, left, 18 * mm)
    pdf.showPage()

    placed = assembly.place(built)
    pdf.setFillColor(black)
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(left, page_h - 20 * mm, "Monteringsbild")
    pdf.setFont("Helvetica", 9)
    pdf.drawString(left, page_h - 26 * mm, "Sedd snett framifrån. Förenklad: sneda tak ritas trappstegsformade. Inte i skala.")
    assembly.draw_isometric(pdf, placed, left, 100 * mm, page_w - 2 * left, page_h - 135 * mm)
    pdf.setFillColor(black)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(left, 90 * mm, "Sett uppifrån (framsidan nedåt)")
    assembly.draw_plan(pdf, placed, left, 20 * mm, 90 * mm, 64 * mm)
    pdf.setFont("Helvetica", 10)
    for number, (name, _) in enumerate(placed, 1):
        pdf.drawString(left + 100 * mm, (80 - number * 6) * mm, f"{number}. {name}")
    pdf.showPage()

    pitch = pitch_mm * mm
    board = BOARD * pitch
    x0, y0 = (page_w - board) / 2, (page_h - board) / 2
    for model, parts in built:
        for heading, label, cells in [(h, *tile) for h, part in pages(model, parts) for tile in tiles(part)]:
            pdf.setFillColor(black)
            pdf.setFont("Helvetica-Bold", 13)
            pdf.drawString(x0, y0 + board + 12 * mm, f"{model['name']}: {heading}")
            pdf.setFont("Helvetica", 9)
            pdf.drawString(x0, y0 + board + 7 * mm, "UPP är mot sidans överkant. Skala 1:1, lägg under en genomskinlig platta."
                           + (f" Del av större bit: {label}." if label else ""))
            pdf.setStrokeColor(HexColor("#999999"))
            pdf.setLineWidth(0.5)
            pdf.rect(x0, y0, board, board)
            for r in range(BOARD):
                for c in range(BOARD):
                    x, yy = x0 + c * pitch, y0 + board - (r + 1) * pitch
                    code = cells.get((c, r))
                    if code:
                        bead(pdf, x, yy, code, symbols[code], pitch)
                    else:
                        pdf.setFillColor(HexColor("#bbbbbb"))
                        pdf.circle(x + pitch / 2, yy + pitch / 2, 0.35 * mm, fill=1, stroke=0)
            ruler(pdf, x0, y0 - 10 * mm)
            pdf.showPage()
    pdf.save()
    return counts


BUILDERS = {"cross": build_cross, "box": build_box, "house": build_box, "pyramid": build_pyramid,
            "finial": build_finial}


def make(out: Path, age: int, title: str, spec: dict, codes: list[str] | None = None,
         pitch_mm: float = PITCH_MM, preview_path: Path | None = None) -> dict:
    colour_limit, _ = profile(age)
    if age < 5:
        raise ValueError("3D-byggen i Midi görs från 5 år. Föreslå ett platt mönster.")
    models = spec.get("models") or []
    if not models:
        raise ValueError("models saknas.")
    built = []
    for number, model in enumerate(models, 1):
        kind = model.get("type")
        if kind not in BUILDERS:
            raise ValueError("type måste vara cross, box, house, pyramid eller finial.")
        model = {**model, "name": model.get("name") or f"Modell {number}"}
        built.append((model, BUILDERS[kind](model)))
    if len({m["name"] for m, _ in built}) != len(built):
        raise ValueError("Varje modell måste ha ett unikt namn.")
    used = {v for _, parts in built for part in parts.values() for v in part.values()}
    if len(used) > colour_limit:
        raise ValueError(f"För {age} år: högst {colour_limit} färger, modellen har {len(used)}.")
    if codes and used - set(codes):
        raise ValueError("Modellen använder färger som inte finns: " + ", ".join(sorted(used - set(codes))))
    counts = write_pdf(out, built, title, age, pitch_mm)
    if preview_path:
        preview.render(assembly.place(built), preview_path)
    return {
        "pdf": str(out),
        "preview": str(preview_path) if preview_path else None,
        "models": [{"name": m["name"], "type": m["type"],
                    "parts": [{"part": part_name(k), "size": list(extent(p)), "beads": len(p)} for k, p in parts.items()]}
                   for m, parts in built],
        "beads": sum(counts.values()),
        "colours": [{"code": c, "name": BY_CODE[c][1], "count": n} for c, n in counts.most_common()],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", type=Path, required=True)
    ap.add_argument("--age", type=int, required=True)
    ap.add_argument("--out", type=Path, default=Path("parlbygge.pdf"))
    ap.add_argument("--title", default="Pärlbygge")
    ap.add_argument("--preview", type=Path, help="Skriv en PNG med bygget från alla håll")
    ap.add_argument("--colors", help="Koder användaren har, t.ex. H01,H05,H18")
    ap.add_argument("--pitch-mm", type=float, default=PITCH_MM)
    a = ap.parse_args(argv)
    try:
        result = make(a.out, a.age, a.title, json.loads(a.spec.read_text(encoding="utf-8")),
                      [c.strip().upper() for c in a.colors.split(",")] if a.colors else None, a.pitch_mm, a.preview)
    except (ValueError, OSError) as exc:
        print(f"FEL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
