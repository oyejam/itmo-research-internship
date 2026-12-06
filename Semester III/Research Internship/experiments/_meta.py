"""
_meta.py - what every Phase 2 results file records about the code and the protocol.

The frozen files are the ones that define the controller, the plant and the deck
(PHASE2_PROTOCOL.md, section 2). Runs whose hashes differ must not be combined.
"""
import hashlib
import os
import platform

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
FROZEN = ("controller.py", "tracker.py", "uav.py", "vessel.py", "sea.py", "paper_deck.py", "metrics.py")


def _sha(paths):
    h = hashlib.sha256()
    for p in paths:
        with open(p, "rb") as f:
            h.update(f.read().replace(b"\r\n", b"\n"))
    return h.hexdigest()


PHASE3_CODE = ("calibration.py", "uncertainty_mpc.py", "forecast.py", "closed_loop.py", "montecarlo.py")


def meta(protocol="PHASE2_PROTOCOL.md", phase3=False):
    """protocol: the protocol file whose hash is recorded. phase3: also record the hash of the files
    that Phase 3 added or extended (they are not part of the frozen set)."""
    import numpy
    import scipy
    extra = dict(phase3_code_sha256=_sha([os.path.join(ROOT, "landing", f) for f in sorted(PHASE3_CODE)])) if phase3 else {}
    return dict(
        **extra,
        protocol_file=protocol,
        protocol_sha256=_sha([os.path.join(ROOT, protocol)]),
        frozen_code_sha256=_sha([os.path.join(ROOT, "landing", f) for f in sorted(FROZEN)]),
        python=platform.python_version(), numpy=numpy.__version__, scipy=scipy.__version__,
    )
