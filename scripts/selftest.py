#!/usr/bin/env python3
"""Create a tiny pattern to prove that the generator runs in this environment."""
import tempfile
from pathlib import Path

from make_pattern import make

with tempfile.TemporaryDirectory() as tmp:
    result = make(Path(tmp) / "test.pdf", 8, "Självtest", spec={"legend": {"r": "H05"}, "rows": ["rr"]})
    assert result["beads"] == 2
import make_3d

with tempfile.TemporaryDirectory() as tmp:
    make_3d.make(Path(tmp) / "3d.pdf", 9, "Självtest", {"models": [{"type": "box", "width": 6, "depth": 6, "height": 6}]})
print("PASS")
