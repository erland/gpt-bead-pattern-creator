import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import make_pattern as mp  # noqa: E402

SPEC = {"legend": {"r": "H05", "w": "H01"}, "rows": ["rr.", "rwr"]}


def test_grid_counts(tmp_path):
    result = mp.make(tmp_path / "a.pdf", 8, "Test", spec=SPEC)
    assert result["beads"] == 5
    assert {c["code"]: c["count"] for c in result["colours"]} == {"H05": 4, "H01": 1}
    assert (tmp_path / "a.pdf").read_bytes().startswith(b"%PDF")


def test_under_three_is_refused(tmp_path):
    with pytest.raises(ValueError, match="under 3"):
        mp.make(tmp_path / "a.pdf", 2, "Test", spec=SPEC)


def test_age_limits_apply_to_grids(tmp_path):
    with pytest.raises(ValueError, match="högst"):
        mp.make(tmp_path / "a.pdf", 5, "Test", spec={"legend": {"r": "H05"}, "rows": ["r" * 30]})


def test_owned_colours_limit_grid(tmp_path):
    with pytest.raises(ValueError, match="inte finns"):
        mp.make(tmp_path / "a.pdf", 8, "Test", spec=SPEC, codes=["H05"])


def test_image_respects_colour_limit_and_boards(tmp_path):
    img = Image.new("RGB", (400, 200), "white")
    draw = ImageDraw.Draw(img)
    for i, colour in enumerate(["red", "green", "blue", "yellow", "black", "orange", "purple", "brown"]):
        draw.rectangle([20 + i * 45, 20, 60 + i * 45, 180], fill=colour)
    img.save(tmp_path / "in.png")
    result = mp.make(tmp_path / "a.pdf", 7, "Test", image=tmp_path / "in.png", background=12.0)
    assert len(result["colours"]) <= 10
    assert (result["boards"]["across"], result["boards"]["down"]) == (2, 1)
    assert "H01" not in [c["code"] for c in result["colours"]]


def test_auto_matching_skips_special_colours():
    codes = mp.available(None)
    assert "H18" in codes and "H19" not in codes and "H62" not in codes
