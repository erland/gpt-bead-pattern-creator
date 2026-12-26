#!/usr/bin/env python3
"""Make a 1:1 scale PDF bead pattern for square Hama Midi pegboards (29x29).

Input is either an image (--image) or a drawn grid (--grid, JSON):
    {"legend": {"r": "H05", "w": "H01"}, "rows": ["..rr..", ".rwwr."]}
"." and space mean no bead.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path

from PIL import Image
from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hama_palette import COLORS  # noqa: E402

BOARD = 29
PITCH_MM = 5.0
SYMBOLS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
BY_CODE = {c[0]: c for c in COLORS}
# minimum age -> (max colours, max boards per side)
PROFILES = [(10, 20, 3), (7, 10, 2), (5, 6, 1), (3, 4, 1)]


def profile(age: int) -> tuple[int, int]:
    for min_age, colours, boards in PROFILES:
        if age >= min_age:
            return colours, boards
    raise ValueError("Pärlor är en kvävningsrisk för barn under 3 år. Inget mönster skapas.")


def rgb(hex_colour: str) -> tuple[int, int, int]:
    return tuple(int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))


def lab(colour: tuple[int, int, int]) -> tuple[float, float, float]:
    def linear(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116

    r, g, b = (linear(v) for v in colour)
    x = f((0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047)
    y = f(0.2126 * r + 0.7152 * g + 0.0722 * b)
    z = f((0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883)
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)


def distance(a, b) -> float:
    return math.dist(a, b)


def available(codes: list[str] | None) -> list[str]:
    if not codes:
        return [c[0] for c in COLORS if c[3]]
    unknown = [c for c in codes if c not in BY_CODE]
    if unknown:
        raise ValueError("Okända Hama-koder: " + ", ".join(unknown))
    return codes


def remove_background(img: Image.Image, tolerance: float) -> None:
    """Clear pixels connected to the border that look like the border colour."""
    px = img.load()
    w, h = img.size
    corners = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    refs = [lab(c[:3]) for c in corners if c[3] > 0]
    seen = set()
    todo = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for y in range(h) for x in (0, w - 1)]
    while todo:
        x, y = todo.pop()
        if (x, y) in seen or not (0 <= x < w and 0 <= y < h):
            continue
        seen.add((x, y))
        p = px[x, y]
        if p[3] == 0 or any(distance(lab(p[:3]), r) <= tolerance for r in refs):
            px[x, y] = (0, 0, 0, 0)
            todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]


def reduce_colours(grid: list[list[str | None]], limit: int) -> list[list[str | None]]:
    """Drop, one at a time, the colour whose replacement costs the least."""
    counts = Counter(c for row in grid for c in row if c)
    labs = {c: lab(rgb(BY_CODE[c][2])) for c in counts}
    replaced = {}
    while len(counts) > limit:
        cost, victim, target = min(
            (counts[a] * distance(labs[a], labs[b]), a, b) for a in counts for b in counts if a != b
        )
        counts[target] += counts.pop(victim)
        replaced = {k: (target if v == victim else v) for k, v in replaced.items()}
        replaced[victim] = target
    return [[replaced.get(c, c) for c in row] for row in grid]


def grid_from_image(path: Path, max_boards: int, codes: list[str], background: float | None) -> list[list[str | None]]:
    img = Image.open(path).convert("RGBA")
    img.thumbnail((600, 600))
    if background is not None:
        remove_background(img, background)
    box = img.getchannel("A").point(lambda a: 255 if a >= 128 else 0).getbbox()
    if not box:
        raise ValueError("Bilden blev tom. Prova utan --remove-background.")
    img = img.crop(box)
    side = BOARD * max_boards
    scale = min(side / img.width, side / img.height)
    cols, rows = max(1, round(img.width * scale)), max(1, round(img.height * scale))
    sample = 6
    img = img.resize((cols * sample, rows * sample), Image.LANCZOS)
    px = img.load()
    palette = {c: lab(rgb(BY_CODE[c][2])) for c in codes}
    cache: dict = {}

    def nearest(colour):
        if colour not in cache:
            value = lab(colour)
            cache[colour] = min(palette, key=lambda c: distance(value, palette[c]))
        return cache[colour]

    grid = []
    for y in range(rows):
        row = []
        for x in range(cols):
            votes = Counter()
            for dy in range(sample):
                for dx in range(sample):
                    p = px[x * sample + dx, y * sample + dy]
                    votes[nearest(p[:3]) if p[3] >= 128 else None] += 1
            row.append(votes.most_common(1)[0][0])
        grid.append(row)
    return grid


def grid_from_spec(spec: dict) -> list[list[str | None]]:
    legend, rows = spec.get("legend") or {}, spec.get("rows") or []
    if not rows:
        raise ValueError("Rutnätet saknar rader.")
    width = max(len(r) for r in rows)
    available(list(legend.values()) or None)
    grid = []
    for number, text in enumerate(rows, 1):
        row = []
        for char in text.ljust(width, "."):
            if char in ". ":
                row.append(None)
            elif char in legend:
                row.append(legend[char])
            else:
                raise ValueError(f"Rad {number}: tecknet {char!r} saknas i legend.")
        grid.append(row)
    if not any(c for row in grid for c in row):
        raise ValueError("Rutnätet har inga pärlor.")
    return grid


def layout(grid: list[list[str | None]]) -> tuple[list[list[str | None]], int, int]:
    """Centre the pattern on the fewest whole square boards that hold it."""
    rows, cols = len(grid), len(grid[0])
    across, down = math.ceil(cols / BOARD), math.ceil(rows / BOARD)
    full = [[None] * (across * BOARD) for _ in range(down * BOARD)]
    top, left = (down * BOARD - rows) // 2, (across * BOARD - cols) // 2
    for y, row in enumerate(grid):
        full[top + y][left:left + cols] = row
    return full, across, down


def text_on(hex_colour: str):
    return black if lab(rgb(hex_colour))[0] > 55 else white


def ruler(pdf, x, y):
    pdf.setStrokeColor(black)
    pdf.setFillColor(black)
    pdf.setLineWidth(0.6)
    pdf.line(x, y, x + 50 * mm, y)
    for i in range(6):
        pdf.line(x + i * 10 * mm, y, x + i * 10 * mm, y + 2 * mm)
    pdf.setFont("Helvetica", 8)
    pdf.drawString(x, y - 4 * mm, "Kontrollmått: linjen ska vara exakt 50 mm. Skriv ut i 100 % (faktisk storlek).")


def bead(pdf, x, y, code, symbol, pitch):
    colour = BY_CODE[code][2]
    pdf.setFillColor(HexColor(colour))
    pdf.setStrokeColor(HexColor("#777777"))
    pdf.setLineWidth(0.25)
    pdf.circle(x + pitch / 2, y + pitch / 2, pitch * 0.47, fill=1)
    pdf.setFillColor(text_on(colour))
    pdf.setFont("Helvetica-Bold", pitch * 0.55)
    pdf.drawCentredString(x + pitch / 2, y + pitch * 0.31, symbol)


def write_pdf(out: Path, full, across: int, down: int, title: str, age: int, pitch_mm: float) -> Counter:
    counts = Counter(c for row in full for c in row if c)
    order = sorted(counts, key=lambda c: (-counts[c], c))
    symbols = dict(zip(order, SYMBOLS))
    page_w, page_h = A4
    left = 15 * mm
    pdf = canvas.Canvas(str(out), pagesize=A4)
    pdf.setTitle(title)

    pdf.setFont("Helvetica-Bold", 18)
    pdf.drawString(left, page_h - 20 * mm, title)
    pdf.setFont("Helvetica", 10)
    plates = across * down
    size_w, size_h = across * BOARD * pitch_mm / 10, down * BOARD * pitch_mm / 10
    info = [
        f"Ålder: {age} år. Hama Midi (5 mm).",
        f"Rekommenderad platta: {plates} st kvadratisk 29 x 29"
        + (f", ihopsatta {across} i bredd och {down} på höjden." if plates > 1 else "."),
        f"Färdig yta: {size_w:g} x {size_h:g} cm. Antal pärlor: {sum(counts.values())}.",
        "En vuxen stryker ihop pärlorna.",
    ]
    if age < 5:
        info.append("OBS! Midipärlor är avsedda från 5 år. Pärla bara tillsammans med en vuxen.")
    y = page_h - 28 * mm
    for line in info:
        pdf.drawString(left, y, line)
        y -= 5 * mm

    # Overview, scaled to fit (not 1:1).
    cell = min(80 * mm / len(full[0]), 80 * mm / len(full))
    top = y - 2 * mm
    for r, row in enumerate(full):
        for c, code in enumerate(row):
            if code:
                pdf.setFillColor(HexColor(BY_CODE[code][2]))
                pdf.rect(left + c * cell, top - (r + 1) * cell, cell, cell, fill=1, stroke=0)
    pdf.setStrokeColor(HexColor("#999999"))
    pdf.setLineWidth(0.5)
    for i in range(across):
        for j in range(down):
            pdf.rect(left + i * BOARD * cell, top - (j + 1) * BOARD * cell, BOARD * cell, BOARD * cell)

    y = top - len(full) * cell - 10 * mm
    pdf.setFillColor(black)
    pdf.setFont("Helvetica-Bold", 11)
    for x, head in ((8, "Färg"), (20, "Hama-kod"), (45, "Namn")):
        pdf.drawString(left + x * mm, y, head)
    pdf.drawRightString(left + 120 * mm, y, "Antal")
    for code in order:
        y -= 5.6 * mm
        if y < 30 * mm:
            pdf.showPage()
            y = page_h - 20 * mm
        bead(pdf, left + 8 * mm, y - 1.5 * mm, code, symbols[code], 5 * mm)
        pdf.setFillColor(black)
        pdf.setFont("Helvetica", 10)
        pdf.drawString(left + 20 * mm, y, code[1:])  # written "01" on Hama's chart
        pdf.drawString(left + 45 * mm, y, BY_CODE[code][1])
        pdf.drawRightString(left + 120 * mm, y, str(counts[code]))
    ruler(pdf, left, 18 * mm)
    pdf.setFont("Helvetica", 7)
    pdf.drawString(left, 8 * mm, "Färger på skärm och papper är ungefärliga. Kontrollera koden på påsen.")
    pdf.showPage()

    pitch = pitch_mm * mm
    board_size = BOARD * pitch
    x0, y0 = (page_w - board_size) / 2, (page_h - board_size) / 2
    for j in range(down):
        for i in range(across):
            pdf.setFillColor(black)
            pdf.setFont("Helvetica-Bold", 13)
            pdf.drawString(x0, y0 + board_size + 12 * mm, f"{title}: platta {j * across + i + 1} av {plates}")
            pdf.setFont("Helvetica", 9)
            pdf.drawString(x0, y0 + board_size + 7 * mm,
                           f"Rad {j + 1}, kolumn {i + 1}. Skala 1:1, lägg under en genomskinlig platta.")
            pdf.setStrokeColor(HexColor("#999999"))
            pdf.setLineWidth(0.5)
            pdf.rect(x0, y0, board_size, board_size)
            for r in range(BOARD):
                for c in range(BOARD):
                    code = full[j * BOARD + r][i * BOARD + c]
                    x, y = x0 + c * pitch, y0 + board_size - (r + 1) * pitch
                    if code:
                        bead(pdf, x, y, code, symbols[code], pitch)
                    else:
                        pdf.setFillColor(HexColor("#bbbbbb"))
                        pdf.circle(x + pitch / 2, y + pitch / 2, 0.35 * mm, fill=1, stroke=0)
            ruler(pdf, x0, y0 - 10 * mm)
            pdf.showPage()
    pdf.save()
    return counts


def make(out: Path, age: int, title: str, image: Path | None = None, spec: dict | None = None,
         codes: list[str] | None = None, max_colours: int | None = None,
         background: float | None = None, pitch_mm: float = PITCH_MM) -> dict:
    colour_limit, max_boards = profile(age)
    colour_limit = min(max_colours or colour_limit, len(SYMBOLS))
    if colour_limit < 1:
        raise ValueError("Antalet färger måste vara minst 1.")
    if spec is not None:
        grid = grid_from_spec(spec)
        if codes:
            outside = sorted({c for row in grid for c in row if c} - set(codes))
            if outside:
                raise ValueError("Rutnätet använder färger som inte finns: " + ", ".join(outside))
    else:
        grid = grid_from_image(image, max_boards, available(codes), background)
    used = {c for row in grid for c in row if c}
    if spec is not None and (len(used) > colour_limit or max(len(grid), len(grid[0])) > BOARD * max_boards):
        raise ValueError(
            f"För {age} år: högst {colour_limit} färger och {BOARD * max_boards} x {BOARD * max_boards} rutor.")
    full, across, down = layout(reduce_colours(grid, colour_limit))
    counts = write_pdf(out, full, across, down, title, age, pitch_mm)
    return {
        "pdf": str(out),
        "boards": {"shape": "square 29x29", "across": across, "down": down},
        "beads": sum(counts.values()),
        "colours": [{"code": c, "name": BY_CODE[c][1], "count": n} for c, n in counts.most_common()],
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = ap.add_mutually_exclusive_group(required=True)
    source.add_argument("--image", type=Path)
    source.add_argument("--grid", type=Path)
    ap.add_argument("--age", type=int, required=True)
    ap.add_argument("--out", type=Path, default=Path("parlmonster.pdf"))
    ap.add_argument("--title", default="Pärlmönster")
    ap.add_argument("--colors", help="Koder användaren har, t.ex. H01,H05,H18")
    ap.add_argument("--max-colors", type=int)
    ap.add_argument("--remove-background", nargs="?", const=12.0, type=float, metavar="TOLERANS")
    ap.add_argument("--pitch-mm", type=float, default=PITCH_MM, help="Avstånd mellan piggarna")
    a = ap.parse_args(argv)
    try:
        spec = json.loads(a.grid.read_text(encoding="utf-8")) if a.grid else None
        result = make(a.out, a.age, a.title, a.image, spec,
                      [c.strip().upper() for c in a.colors.split(",")] if a.colors else None,
                      a.max_colors, a.remove_background, a.pitch_mm)
    except (ValueError, OSError) as exc:
        print(f"FEL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
