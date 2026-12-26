#!/usr/bin/env python3
"""Make 1:1 scale PDF parts for glued 3D models in Hama Midi: crossed parts, boxes and houses.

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
       "parts": [{"legend": {"g": "H10"}, "rows": [...]}, {"legend": {"g": "H10"}, "rows": [...]}]}
    ]}
Sizes are outer sizes in beads. Decor rows are drawn from the top left of a part; "." keeps the base colour.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from reportlab.lib.colors import HexColor, black
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_pattern import (BOARD, BY_CODE, PITCH_MM, SYMBOLS, available, bead,  # noqa: E402
                          grid_from_spec, profile, ruler)

MIN_SIZE = 6
DEFAULTS = {"walls": "H05", "roof": "H12", "floor": "H10", "door": "H21", "window": "H09", "lid": "H03"}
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


def shell_owners(w: int, d: int, h: int) -> dict:
    """Give every outer voxel of an open-topped box to exactly one face. Front is y=0."""
    owners = {}
    for x in range(w):
        for y in range(d):
            for z in range(h):
                xs, ys = x in (0, w - 1), y in (0, d - 1)
                if not (xs or ys or z == 0):
                    continue
                side = "left" if x == 0 else "right"
                end = "front" if y == 0 else "back"
                if z == 0:
                    if xs and not ys:
                        face = "floor" if finger(y - 1, d - 2) else side
                    elif ys and not xs:
                        face = "floor" if finger(x - 1, w - 2) else end
                    else:
                        face = "floor"
                elif xs and ys:
                    face = end if finger(z - 1, h - 1) else side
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


def check_size(name: str, value, low=MIN_SIZE, high=BOARD) -> int:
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
        rect(parts["front"], (w - dw) // 2, top - 1 - dh, dw, dh, colour(model, "door"))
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


def build_box(model: dict) -> dict:
    house = model["type"] == "house"
    w = check_size("width", model.get("width"), high=BOARD - 2 if house else BOARD)
    d = check_size("depth", model.get("depth"))
    h = check_size("height", model.get("height"))
    gable = (d + 1) // 2 if house else 0
    if h + gable > BOARD:
        raise ValueError(f"Gaveln blir {h + gable} rutor hög; högst {BOARD} får plats på en platta.")
    owners = shell_owners(w, d, h)
    for k in range(gable):
        for y in range(k, d - k):
            owners[(0, y, h + k)] = "left"
            owners[(w - 1, y, h + k)] = "right"
    parts = {f: {} for f in ("front", "back", "left", "right", "floor")}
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
        if length + 1 > BOARD:
            raise ValueError("Taket får inte plats på en platta. Minska depth.")
        for name, rows in (("roof_front", length + 1), ("roof_back", length)):
            parts[name] = {(c, r): roof for c in range(w + 2) for r in range(rows)}
    elif model.get("lid"):
        lid = colour(model, "lid")
        parts["lid"] = {(c, r): lid for c in range(w) for r in range(d)}
        parts["lid_rim"] = {(c, r): lid for c in range(w - 2) for r in range(d - 2)}
    apply_decor(model, parts)
    return parts


def build_cross(model: dict) -> dict:
    specs = model.get("parts") or []
    if len(specs) != 2:
        raise ValueError("cross kräver exakt två delar i parts.")
    grids = [grid_from_spec(s) for s in specs]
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
    "house": ["Limma fram- och baksidan mot botten så att tapparna greppar i varandra.",
              "Limma dit gavlarna. Spetsen ska vara uppåt.",
              "Limma Tak bak (den kortare) mot gavlarnas trappsteg, med nederkanten i höjd med väggens överkant.",
              "Limma Tak fram. Den går omlott över Tak bak i nocken."],
    "box": ["Limma fram- och baksidan mot botten så att tapparna greppar i varandra.",
            "Limma dit sidorna."],
    "lid": ["Limma innerkanten mitt under locket. Locket ligger löst på lådan."],
    "cross": ["Skjut ner del 2 i skåran på del 1 tills underkanterna möts.",
              "Sätt en droppe lim i korset om det glappar. Sitter det för trångt, ta bort en pärla längst in."],
}


def steps_for(model: dict) -> list[str]:
    extra = STEPS["lid"] if model["type"] == "box" and model.get("lid") else []
    return STEPS[model["type"]] + extra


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
            line(f"- {NAMES[key]}: {w} x {h} rutor ({w * pitch_mm / 10:g} x {h * pitch_mm / 10:g} cm), {len(part)} pärlor")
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

    pitch = pitch_mm * mm
    board = BOARD * pitch
    x0, y0 = (page_w - board) / 2, (page_h - board) / 2
    for model, parts in built:
        for key, part in parts.items():
            width, height = extent(part)
            offset_x, offset_y = (BOARD - width) // 2, (BOARD - height) // 2
            pdf.setFillColor(black)
            pdf.setFont("Helvetica-Bold", 13)
            pdf.drawString(x0, y0 + board + 12 * mm, f"{model['name']}: {NAMES[key]}")
            pdf.setFont("Helvetica", 9)
            pdf.drawString(x0, y0 + board + 7 * mm, "UPP är mot sidans överkant. Skala 1:1, lägg under en genomskinlig platta.")
            pdf.setStrokeColor(HexColor("#999999"))
            pdf.setLineWidth(0.5)
            pdf.rect(x0, y0, board, board)
            for r in range(BOARD):
                for c in range(BOARD):
                    x, yy = x0 + c * pitch, y0 + board - (r + 1) * pitch
                    code = part.get((c - offset_x, r - offset_y))
                    if code:
                        bead(pdf, x, yy, code, symbols[code], pitch)
                    else:
                        pdf.setFillColor(HexColor("#bbbbbb"))
                        pdf.circle(x + pitch / 2, yy + pitch / 2, 0.35 * mm, fill=1, stroke=0)
            ruler(pdf, x0, y0 - 10 * mm)
            pdf.showPage()
    pdf.save()
    return counts


def make(out: Path, age: int, title: str, spec: dict, codes: list[str] | None = None,
         pitch_mm: float = PITCH_MM) -> dict:
    colour_limit, _ = profile(age)
    if age < 5:
        raise ValueError("3D-byggen i Midi görs från 5 år. Föreslå ett platt mönster.")
    models = spec.get("models") or []
    if not models:
        raise ValueError("models saknas.")
    built = []
    for number, model in enumerate(models, 1):
        kind = model.get("type")
        if kind not in ("cross", "box", "house"):
            raise ValueError("type måste vara cross, box eller house.")
        model = {**model, "name": model.get("name") or f"Modell {number}"}
        built.append((model, build_cross(model) if kind == "cross" else build_box(model)))
    used = {v for _, parts in built for part in parts.values() for v in part.values()}
    if len(used) > colour_limit:
        raise ValueError(f"För {age} år: högst {colour_limit} färger, modellen har {len(used)}.")
    if codes and used - set(codes):
        raise ValueError("Modellen använder färger som inte finns: " + ", ".join(sorted(used - set(codes))))
    counts = write_pdf(out, built, title, age, pitch_mm)
    return {
        "pdf": str(out),
        "models": [{"name": m["name"], "type": m["type"],
                    "parts": [{"part": NAMES[k], "size": list(extent(p)), "beads": len(p)} for k, p in parts.items()]}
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
    ap.add_argument("--colors", help="Koder användaren har, t.ex. H01,H05,H18")
    ap.add_argument("--pitch-mm", type=float, default=PITCH_MM)
    a = ap.parse_args(argv)
    try:
        result = make(a.out, a.age, a.title, json.loads(a.spec.read_text(encoding="utf-8")),
                      [c.strip().upper() for c in a.colors.split(",")] if a.colors else None, a.pitch_mm)
    except (ValueError, OSError) as exc:
        print(f"FEL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
