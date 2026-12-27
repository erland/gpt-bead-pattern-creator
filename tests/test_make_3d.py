import itertools
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_3d as m3  # noqa: E402

TREE = {"legend": {"g": "H10"}, "rows": [
    "....g....", "...ggg...", "..ggggg..", "...ggg...", "..ggggg..", ".ggggggg.", "ggggggggg", "...ggg..."]}


def test_every_box_size_partitions_into_connected_parts():
    for w, d, h in itertools.product((6, 7, 10, 13, 29), (6, 9, 16), (6, 7, 12)):
        owners = m3.shell_owners(w, d, h)
        shell = {(x, y, z) for x in range(w) for y in range(d) for z in range(h)
                 if x in (0, w - 1) or y in (0, d - 1) or z == 0}
        assert set(owners) == shell
        for face in ("front", "back", "left", "right", "floor"):
            cells = [m3.to_2d(face, *v, w, d, h) for v, f in owners.items() if f == face]
            assert len(cells) == len(set(cells)) and m3.connected(cells), (w, d, h, face)


def test_house_parts_are_connected_and_fit_a_board():
    for w, d, h in itertools.product((6, 15, 27), (6, 11, 20), (6, 10, 18)):
        parts = m3.build_box({"type": "house", "width": w, "depth": d, "height": h})
        for name, part in parts.items():
            assert m3.connected(part), (w, d, h, name)
            assert max(m3.extent(part)) <= 29
        assert len(parts["roof_front"]) - len(parts["roof_back"]) == w + 2


def test_cross_slots_complement_each_other():
    parts = m3.build_cross({"parts": [TREE, TREE]})
    missing = [{r for r in range(8) if (4, r) not in parts[p]} for p in ("part_1", "part_2")]
    assert missing[0] == {0, 1, 2, 3} and missing[1] == {4, 5, 6, 7}


def test_cross_that_would_fall_apart_is_refused():
    pole = {"legend": {"g": "H10"}, "rows": ["g"] * 8}
    with pytest.raises(ValueError, match="går isär"):
        m3.build_cross({"parts": [pole, pole]})


def test_pdf_and_counts(tmp_path):
    spec = {"models": [{"type": "house", "width": 15, "depth": 12, "height": 10},
                       {"type": "box", "width": 8, "depth": 8, "height": 6, "lid": True}]}
    result = m3.make(tmp_path / "a.pdf", 10, "Test", spec)
    assert result["beads"] == sum(c["count"] for c in result["colours"])
    assert (tmp_path / "a.pdf").read_bytes().startswith(b"%PDF")


def test_age_and_size_limits(tmp_path):
    spec = {"models": [{"type": "box", "width": 8, "depth": 8, "height": 6}]}
    with pytest.raises(ValueError):
        m3.make(tmp_path / "a.pdf", 4, "Test", spec)
    with pytest.raises(ValueError, match="width"):
        m3.build_box({"type": "box", "width": 60, "depth": 8, "height": 6})


def church(**house):
    return {"models": [
        {"type": "house", "name": "Kyrkan", "width": 21, "depth": 14, "height": 12, "at": [9, 0], **house},
        {"type": "box", "name": "Tornet", "width": 9, "depth": 9, "height": 20, "at": [0, 3]},
        {"type": "pyramid", "name": "Spiran", "width": 9, "on": "Tornet"}]}


def test_church_with_pyramid_and_assembly(tmp_path):
    result = m3.make(tmp_path / "a.pdf", 10, "Kyrka", church(overhang=False))
    assert len(result["models"][2]["parts"]) == 8
    assert result["beads"] == sum(p["beads"] for m in result["models"] for p in m["parts"])


def test_colliding_models_are_refused(tmp_path):
    with pytest.raises(ValueError, match="krockar"):
        m3.make(tmp_path / "a.pdf", 10, "Kyrka", church(at=[8, 0]))


def test_pyramid_layers_rest_on_each_other_and_pack():
    model = {"type": "pyramid", "width": 13, "depth": 9}
    parts = m3.build_pyramid(model)
    voxels = m3.assembly.model_voxels(model, parts)
    top = max(z for _, _, z in voxels)
    for z in range(1, top + 1):
        layer = {(x, y) for x, y, k in voxels if k == z}
        below = {(x, y) for x, y, k in voxels if k == z - 1}
        assert layer & below
    for part in parts.values():
        assert m3.connected(part)
    boards = m3.pack(list(parts.values()))
    assert sum(map(len, boards)) == sum(map(len, parts.values()))
    assert all(max(m3.extent(b)) <= 29 for b in boards)


@pytest.mark.parametrize("kind", ["box", "house"])
def test_assembly_voxels_match_the_parts(kind):
    model = {"type": kind, "width": 11, "depth": 10, "height": 8}
    parts = m3.build_box(model)
    voxels = m3.assembly.model_voxels(model, parts)
    owners = m3.shell_owners(11, 10, 8, model["floor"])
    assert set(owners) <= set(voxels)


def test_smooth_pyramid(tmp_path):
    for w in (6, 9, 14):
        parts = m3.build_pyramid({"type": "pyramid", "width": w, "style": "smooth"})
        assert len(parts) == 4 and all(m3.connected(p) for p in parts.values())
        assert m3.extent(parts["wide_1"]) == (w, 2 * ((w + 1) // 2))
        assert m3.extent(parts["narrow_1"])[0] == w - 2
    spec = {"models": [{"type": "pyramid", "width": 9, "style": "smooth"}]}
    assert m3.make(tmp_path / "a.pdf", 10, "Tak", spec)["beads"] > 0
    with pytest.raises(ValueError, match="kvadratiskt"):
        m3.build_pyramid({"type": "pyramid", "width": 9, "depth": 8, "style": "smooth"})


def test_dormer_parts_and_assembly(tmp_path):
    for dw, dh, side in ((5, 3, "front"), (5, 4, "back"), (7, 5, "front")):
        model = {"type": "house", "width": 21, "depth": 21, "height": 10, "dormers": [{"width": dw, "height": dh, "side": side}]}
        parts = m3.build_box(model)
        dormer = {k: v for k, v in parts.items() if k.startswith("dormer1_")}
        assert len(dormer) == 5 and all(m3.connected(p) for p in dormer.values())
        plain = m3.build_box({"type": "house", "width": 21, "depth": 21, "height": 10})
        base = set(m3.assembly.model_voxels({"type": "house", "width": 21, "depth": 21, "height": 10}, plain))
        extra = m3.assembly.dormer_voxels(model["dormers_placed"][0], parts, "dormer1", 21, 10)
        assert not base & set(extra)  # rests on the roof, never inside it
    spec = {"models": [{"type": "house", "width": 17, "depth": 16, "height": 10, "dormers": [{}]}]}
    assert m3.make(tmp_path / "a.pdf", 10, "Kupa", spec)["beads"] > 0


def test_dormer_needs_a_deep_enough_house():
    with pytest.raises(ValueError, match="minst 15"):
        m3.build_box({"type": "house", "width": 17, "depth": 12, "height": 10, "dormers": [{}]})


def test_long_parts_span_joined_boards(tmp_path):
    spec = {"models": [{"type": "house", "name": "Långhus", "width": 54, "depth": 18, "height": 10}]}
    result = m3.make(tmp_path / "a.pdf", 10, "Långhus", spec, preview_path=tmp_path / "a.png")
    assert result["models"][0]["parts"][0]["size"] == [54, 10]
    assert (tmp_path / "a.png").read_bytes().startswith(b"\x89PNG")
    part = {(c, r): "H01" for c in range(54) for r in range(31)}
    boards = m3.tiles(part)
    assert len(boards) == 4 and sum(len(cells) for _, cells in boards) == len(part)
    assert all(0 <= c < 29 and 0 <= r < 29 for _, cells in boards for c, r in cells)
    with pytest.raises(ValueError, match="width"):
        m3.build_box({"type": "box", "width": 59, "depth": 8, "height": 8})


def test_elevation_shows_the_nearest_bead():
    voxels = {(0, 0, 0): "H01", (0, 1, 0): "H05", (1, 1, 0): "H10"}
    assert m3.preview.elevation(voxels, "front") == {(0, 0): "H01", (1, 0): "H10"}
    assert m3.preview.elevation(voxels, "back") == {(1, 0): "H05", (0, 0): "H10"}


def test_houses_have_no_floor_and_the_walls_still_close():
    model = {"type": "house", "width": 15, "depth": 12, "height": 10}
    parts = m3.build_box(model)
    assert "floor" not in parts
    walls = sum(len(parts[f]) for f in ("front", "back", "left", "right"))
    shell = m3.shell_owners(15, 12, 10, floor=False)
    assert walls == len(shell) + 2 * sum(12 - 2 * k for k in range(6))  # walls plus both gables
    assert max(r for _, r in parts["front"]) == 9  # the walls reach the ground
    assert "floor" in m3.build_box({**model, "floor": True})


def test_ridge_turret_and_finial(tmp_path):
    spec = {"models": [
        {"type": "house", "name": "Kyrkan", "width": 30, "depth": 18, "height": 10,
         "turret": {"size": 6, "height": 6, "weathercock": True}},
        {"type": "box", "name": "Tornet", "width": 10, "depth": 10, "height": 16, "floor": False,
         "lid": True, "cornice": 1, "at": [36, 0]},
        {"type": "finial", "name": "Korset", "size": 5, "on": "Tornet"}]}
    result = m3.make(tmp_path / "a.pdf", 10, "Kyrka", spec, preview_path=tmp_path / "a.png")
    names = [p["part"] for p in result["models"][0]["parts"]]
    assert "Takryttaren: vänster gavel/sida" in names and "Takryttaren: kula och kors" in names
    model = {**spec["models"][0]}
    parts = m3.build_box(model)
    left, front = parts["turret_left"], parts["turret_front"]
    bottom = lambda part, c: max(r for x, r in part if x == c)
    assert bottom(left, 2) < bottom(left, 1)  # V cut over the ridge
    assert len({bottom(front, c) for c in range(1, 5)}) == 1  # straight bottom
    assert all(m3.connected(p) for k, p in parts.items() if k.startswith("turret_"))
    lid = m3.build_box({**spec["models"][1]})["lid"]
    assert m3.extent(lid) == (12, 12)
    with pytest.raises(ValueError, match="size"):
        m3.finial_parts(3, True, False, "H03")
