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
        m3.build_box({"type": "box", "width": 40, "depth": 8, "height": 6})
