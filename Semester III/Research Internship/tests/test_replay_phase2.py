"""B1 must not change in Phase 3: stored Phase 2 landings are replayed with the extended code
(PHASE3_PROTOCOL.md, section 2). 12 landings: R-AR and F0, Hs 2.0 and 3.0, seeds 3000 to 3002."""
import json
import os

import numpy as np
import pytest

from landing.montecarlo import one

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CELLS = ["F0_Hs2.0", "ar_Hs2.0", "F0_Hs3.0", "ar_Hs3.0"]


@pytest.mark.slow
@pytest.mark.parametrize("label", CELLS)
def test_phase2_landings_replay_identically(label):
    path = os.path.join(ROOT, "results", "phase2", "confirm", label + ".json")
    if not os.path.exists(path):
        pytest.skip("Phase 2 results are not in this checkout")
    d = json.load(open(path))
    for stored in d["landings"][:3]:
        new = one((d["cell"], stored["seed"]))
        assert new["outcome"] == stored["outcome"] and new["steps"] == stored["steps"]
        for k, v in stored["metrics"].items():
            assert np.allclose(new["metrics"][k], v, rtol=0, atol=0) or new["metrics"][k] == v
