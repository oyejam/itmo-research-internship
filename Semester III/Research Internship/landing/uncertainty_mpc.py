"""
uncertainty_mpc.py - the paper's MPC with optional deck-relative limits (PHASE3_PROTOCOL.md, section 5).

The paper's controller limits the states in absolute terms (vertical speed 4 m/s, roll and pitch
45 degrees, and so on). It has no limit that refers to the deck. This subclass adds them as soft
constraints of the same kind, with the same slack weights, by narrowing the existing bounds on
the vertical speed (state 8) and, optionally, on roll and pitch (states 3 and 4) around the
predicted deck values:

    deck_vz(k) - v(k) <= vz(k) <= deck_vz(k) + v(k)

The bounds are set by set_relative(...) before each solve and cleared by set_relative(None).
With nothing set the solve is the same as that of the parent class.
"""

from __future__ import annotations

import daqp
import numpy as np

from .controller import Mpc


class UncertaintyMpc(Mpc):
    def __init__(self, p=None, form="soft"):
        super().__init__(p, form)
        self.rel = None
        self._pos = {int(s): j for j, s in enumerate(self.bounded)}

    def set_relative(self, vz_center=None, vz_half=None, att_center=None, att_half=None):
        """vz_center, vz_half: (N,) arrays. att_center: (N, 2) (roll, pitch of the deck), att_half: (N, 2)."""
        if vz_center is None and att_center is None:
            self.rel = None
        else:
            self.rel = dict(vz=None if vz_center is None else (np.asarray(vz_center, float), np.asarray(vz_half, float)),
                            att=None if att_center is None else (np.asarray(att_center, float), np.asarray(att_half, float)))

    def _bounds(self):
        N, nb = self.N, len(self.bounded)
        xmax = np.tile(self.xmax[self.bounded], N)
        xmin = np.tile(self.xmin[self.bounded], N)
        if self.rel is None:
            return xmin, xmax
        k = np.arange(N)
        if self.rel["vz"] is not None:
            c, h = self.rel["vz"]
            j = k * nb + self._pos[8]
            xmax[j] = np.minimum(xmax[j], c + h)
            xmin[j] = np.maximum(xmin[j], c - h)
        if self.rel["att"] is not None:
            c, h = self.rel["att"]
            for col, state in ((0, 3), (1, 4)):
                j = k * nb + self._pos[state]
                xmax[j] = np.minimum(xmax[j], c[:, col] + h[:, col])
                xmin[j] = np.maximum(xmin[j], c[:, col] - h[:, col])
        return xmin, xmax

    def _solve_soft(self, H, f, x, uprev):
        """The parent's soft-constrained QP with the bounds of _bounds()."""
        if self.rel is None:
            return super()._solve_soft(H, f, x, uprev)
        N, nu = self.N, self.nu
        ndu = N * nu
        ns = len(self.rows)
        xa0 = np.concatenate([x, uprev])
        bu = self.PhiU @ xa0
        bx = self.Px @ xa0
        xmin, xmax = self._bounds()
        l2 = self.p["mpc"]["softWeightL2"]
        Hs = np.block([[H, np.zeros((ndu, ns))], [np.zeros((ns, ndu)), l2 * np.eye(ns)]])
        fs = np.concatenate([f, self.p["mpc"]["softWeight"] * np.ones(ns)])
        Z = np.zeros((ndu, ns))
        A = np.block([[self.GamU, Z],
                      [-self.GamU, Z],
                      [self.Mx, -np.eye(ns)],
                      [-self.Mx, -np.eye(ns)]])
        up = np.concatenate([np.tile([self.umax] * nu, N) - bu,
                             -np.tile([self.umin] * nu, N) + bu,
                             xmax - bx, -xmin + bx])
        n = ndu + ns
        b_up = np.concatenate([np.full(ndu, self.dumax), np.full(ns, 1e30), up])
        b_lo = np.concatenate([np.full(ndu, -self.dumax), np.zeros(ns), np.full(len(up), -1e30)])
        sense = np.zeros(len(b_up), dtype=np.int32)
        z, _, flag, _ = daqp.solve(np.ascontiguousarray(0.5 * (Hs + Hs.T) + 1e-8 * np.eye(n)),
                                   np.ascontiguousarray(fs), np.ascontiguousarray(A),
                                   np.ascontiguousarray(b_up), np.ascontiguousarray(b_lo), sense)
        if flag != 1:
            return np.zeros(ndu)
        return np.asarray(z)[:ndu]
