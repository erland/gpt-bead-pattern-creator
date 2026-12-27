"""Draw the finished build as a PNG so that it can be compared with photos before printing.

Four straight views (front, back, left, right) and two angled views. Uses the same voxels as
the assembly picture, so sloped roofs look stepped.
"""
from __future__ import annotations

import math
from pathlib import Path

import reportlab
from PIL import Image, ImageDraw, ImageFont

from hama_palette import COLORS

HEX = {c[0]: c[2] for c in COLORS}
PANEL_W, PANEL_H, TITLE_H = 640, 520, 28


def shade(colour: str, factor: float) -> tuple[int, int, int]:
    return tuple(int(int(colour[i:i + 2], 16) * factor) for i in (1, 3, 5))


def elevation(voxels: dict, side: str) -> dict:
    """{(column, height): colour} as seen straight from one side; the nearest bead wins."""
    xs = [x for x, _, _ in voxels]
    ys = [y for _, y, _ in voxels]
    view: dict = {}
    for (x, y, z), code in voxels.items():
        column, depth = {
            "front": (x - min(xs), y),
            "back": (max(xs) - x, -y),
            "left": (max(ys) - y, x),
            "right": (y - min(ys), -x),
        }[side]
        if (column, z) not in view or depth < view[(column, z)][0]:
            view[(column, z)] = (depth, code)
    return {key: code for key, (_, code) in view.items()}


def draw_elevation(draw, view: dict, left: int, top: int) -> None:
    width = 1 + max(c for c, _ in view)
    height = 1 + max(z for _, z in view)
    cell = min((PANEL_W - 20) / width, (PANEL_H - 20) / height)
    x0 = left + (PANEL_W - width * cell) / 2
    y0 = top + PANEL_H - 10
    for (c, z), code in view.items():
        draw.rectangle([x0 + c * cell, y0 - (z + 1) * cell, x0 + (c + 1) * cell, y0 - z * cell],
                       fill=shade(HEX[code], 1.0), outline=(120, 120, 120))


def draw_angled(draw, voxels: dict, left: int, top: int) -> None:
    cos = math.cos(math.radians(30))

    def project(x, y, z):
        return (x + y) * cos, z + (y - x) * 0.5

    corners = [project(x + i, y + j, z + k) for x, y, z in voxels for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    min_x, max_x = min(c[0] for c in corners), max(c[0] for c in corners)
    min_y, max_y = min(c[1] for c in corners), max(c[1] for c in corners)
    scale = min((PANEL_W - 20) / (max_x - min_x), (PANEL_H - 20) / (max_y - min_y))
    off_x = left + (PANEL_W - (max_x - min_x) * scale) / 2
    off_y = top + (PANEL_H + (max_y - min_y) * scale) / 2
    faces = (
        ((0, -1, 0), ((0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)), 0.88),
        ((1, 0, 0), ((1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)), 0.72),
        ((0, 0, 1), ((0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)), 1.0),
    )
    for x, y, z in sorted(voxels, key=lambda v: v[0] - v[1] + v[2]):
        for (dx, dy, dz), offsets, light in faces:
            if (x + dx, y + dy, z + dz) in voxels:
                continue
            points = []
            for i, j, k in offsets:
                px, py = project(x + i, y + j, z + k)
                points.append((off_x + (px - min_x) * scale, off_y - (py - min_y) * scale))
            draw.polygon(points, fill=shade(HEX[voxels[(x, y, z)]], light), outline=(110, 110, 110))


def render(placed: list, out: Path) -> None:
    voxels = {k: v for _, part in placed for k, v in part.items()}
    turned = {(-x, -y, z): v for (x, y, z), v in voxels.items()}
    panels = [("Framifrån", "front"), ("Bakifrån", "back"), ("Snett framifrån", voxels),
              ("Från vänster", "left"), ("Från höger", "right"), ("Snett bakifrån", turned)]
    image = Image.new("RGB", (PANEL_W * 3, (PANEL_H + TITLE_H) * 2), (205, 225, 240))
    draw = ImageDraw.Draw(image)
    # Vera ships with reportlab and has å, ä and ö.
    font = ImageFont.truetype(str(Path(reportlab.__file__).parent / "fonts" / "Vera.ttf"), 18)
    for number, (title, view) in enumerate(panels):
        left, top = (number % 3) * PANEL_W, (number // 3) * (PANEL_H + TITLE_H)
        draw.text((left + 10, top + 4), title, fill=(0, 0, 0), font=font)
        if isinstance(view, str):
            draw_elevation(draw, elevation(voxels, view), left, top + TITLE_H)
        else:
            draw_angled(draw, view, left, top + TITLE_H)
    image.save(out, "PNG")
