/*
 * mpc.cpp - condensed input-increment MPC (active-set box-QP).
 * See mpc.h. Plain C++, static buffers, no heap.
 *
 * Numerics: the constant matrices live in flash as float, but the per-step
 * linear algebra runs in DOUBLE. On the FPU-less Cortex-M3 float and double are
 * both software-emulated (same cost); double avoids the single-precision
 * Cholesky breakdown on the stiff (kappa ~ 1e7) condensed Hessian. Memory is the
 * only double-vs-float trade-off and is addressed by the horizon choice in M2.
 *
 * Solver: form H (MPC_NDU x MPC_NDU) once per step, then solve
 *     min 0.5 z'Hz + f'z   s.t.  |z_i| <= DU_MAX
 * by a primal active-set method (identical to oracle active_set_box). Input
 * magnitude limits are enforced by clamping the APPLIED input (caller side).
 */
#include "mpc.h"

#include <cmath>

typedef double real;

#ifdef MPC_COUNT
static long cnt_mac, cnt_div, cnt_sqrt;
#define CNT(c, n) (c += (long)(n))
extern "C" void mpc_get_ops(long out[3]) { out[0] = cnt_mac; out[1] = cnt_div; out[2] = cnt_sqrt; }
extern "C" void mpc_clear_ops(void) { cnt_mac = cnt_div = cnt_sqrt = 0; }
#else
#define CNT(c, n) ((void)0)
#endif

/* ---- dense helpers: constants are float, math is double ----------------- */
static void matvec(const float *M, int rows, int cols,
                   const real *x, real *out) {
    for (int r = 0; r < rows; ++r) {
        real s = 0.0;
        const float *Mr = M + (long)r * cols;
        for (int c = 0; c < cols; ++c) s += (real)Mr[c] * x[c];
        out[r] = s;
    }
    CNT(cnt_mac, rows * cols);
}

static void matTvec(const float *M, int rows, int cols,
                    const real *y, real *out) {
    for (int c = 0; c < cols; ++c) out[c] = 0.0;
    for (int r = 0; r < rows; ++r) {
        const float *Mr = M + (long)r * cols;
        const real yr = y[r];
        for (int c = 0; c < cols; ++c) out[c] += (real)Mr[c] * yr;
    }
    CNT(cnt_mac, rows * cols);
}

/* ---- FAA time-varying weights (faa_weight_matrix.m) --------------------- */
static int mode_to_phase(int mode) {
    if (mode == 0 || mode == 1) return 0;   /* NAVIGATION */
    if (mode == 2 || mode == 3) return 1;   /* FOLLOW     */
    if (mode == 4 || mode == 5) return 2;   /* LANDING    */
    return 0;
}

void mpc_faa_weights(int mode, float deckDistance, float q[MPC_NX]) {
    for (int i = 0; i < MPC_NX; ++i) q[i] = MPC_BASE_Q[i];
    float d = deckDistance > 0.0f ? deckDistance : 0.0f;
    int phase = mode_to_phase(mode);
    if (phase == 2) {
        q[2] = 40.0f   + MPC_FAA_ZALPHA   / std::exp(MPC_FAA_ZBETA   * d);
        q[3] = 1.0f    + MPC_FAA_ATTALPHA / std::exp(MPC_FAA_ATTBETA * d);
        q[4] = 1.0f    + MPC_FAA_ATTALPHA / std::exp(MPC_FAA_ATTBETA * d);
        q[8] = 3000.0f + MPC_FAA_VZALPHA  / std::exp(MPC_FAA_VZBETA  * d);
    }
    if (phase == 0) {
        q[3] = 0.5f; q[4] = 0.5f; q[9] = 0.1f; q[10] = 0.1f; q[11] = 0.2f;
        q[6] = 0.1f; q[7] = 0.1f; q[8] = 0.5f;
    } else if (phase == 1) {
        q[6] = 60.0f; q[7] = 60.0f; q[8] = 800.0f;
    }
    if (mode == 5) { q[5] = 100.0f; q[9] = 30.0f; q[10] = 30.0f; q[11] = 30.0f; }
}

/* ---- static working buffers (no heap) ---------------------------------- */
static real xa0[MPC_NXA];
static real w[MPC_NREF];
static real e[MPC_NREF];
static real f[MPC_NDU];
static real z[MPC_NDU];
static real Hmat[MPC_NDU * MPC_NDU];
static real gvec[MPC_NDU], pstep[MPC_NDU];
static real Hff[MPC_NDU * MPC_NDU];
static real rhs[MPC_NDU], psol[MPC_NDU];
static int  free_idx[MPC_NDU];
static signed char Wlo[MPC_NDU], Whi[MPC_NDU];

/* H = GammaY^T diag(w) GammaY + Rdu I  (symmetric). */
static void form_H() {
    for (int i = 0; i < MPC_NDU * MPC_NDU; ++i) Hmat[i] = 0.0;
    for (int i = 0; i < MPC_NREF; ++i) {
        const float *Gr = MPC_GAMMAY + (long)i * MPC_NDU;
        const real wi = w[i];
        for (int j = 0; j < MPC_NDU; ++j) {
            const real a = wi * (real)Gr[j];
            if (a == 0.0) continue;
            real *Hj = Hmat + (long)j * MPC_NDU;
            for (int l = 0; l < MPC_NDU; ++l) Hj[l] += a * (real)Gr[l];
            CNT(cnt_mac, MPC_NDU);
        }
    }
    for (int j = 0; j < MPC_NDU; ++j) Hmat[(long)j * MPC_NDU + j] += MPC_RDU;
}

/* In-place Cholesky solve A p = b (A m x m SPD row-major, overwritten). */
static int chol_solve(real *A, int m, const real *b, real *xout) {
    for (int i = 0; i < m; ++i) {
        for (int j = 0; j <= i; ++j) {
            real s = A[i * m + j];
            for (int k = 0; k < j; ++k) s -= A[i * m + k] * A[j * m + k];
            CNT(cnt_mac, j);
            if (i == j) {
                if (s <= 0.0) return -1;
                A[i * m + j] = std::sqrt(s);
                CNT(cnt_sqrt, 1);
            } else {
                A[i * m + j] = s / A[j * m + j];
                CNT(cnt_div, 1);
            }
        }
    }
    for (int i = 0; i < m; ++i) {
        real s = b[i];
        for (int k = 0; k < i; ++k) s -= A[i * m + k] * xout[k];
        xout[i] = s / A[i * m + i];
    }
    CNT(cnt_mac, m * (m - 1) / 2); CNT(cnt_div, m);
    for (int i = m - 1; i >= 0; --i) {
        real s = xout[i];
        for (int k = i + 1; k < m; ++k) s -= A[k * m + i] * xout[k];
        xout[i] = s / A[i * m + i];
    }
    CNT(cnt_mac, m * (m - 1) / 2); CNT(cnt_div, m);
    return 0;
}

void mpc_reset(void) {
    for (int i = 0; i < MPC_NDU; ++i) { z[i] = 0.0; Wlo[i] = Whi[i] = 0; }
}

int mpc_condensed_step(const float x[MPC_NX], const float uPrev[MPC_NU],
                       const float ref[MPC_NREF], int mode, float deckDistance,
                       float du0[MPC_NU], int iters) {
    for (int i = 0; i < MPC_NX; ++i) xa0[i] = (real)x[i];
    for (int i = 0; i < MPC_NU; ++i) xa0[MPC_NX + i] = (real)uPrev[i];

    float q[MPC_NX];
    mpc_faa_weights(mode, deckDistance, q);
    for (int k = 0; k < MPC_N; ++k)
        for (int i = 0; i < MPC_NY; ++i) w[k * MPC_NY + i] = (real)q[i];

    matvec(MPC_PHIY, MPC_NREF, MPC_NXA, xa0, e);
    for (int i = 0; i < MPC_NREF; ++i) e[i] = (e[i] - (real)ref[i]) * w[i];
    matTvec(MPC_GAMMAY, MPC_NREF, MPC_NDU, e, f);

    form_H();

    const real DUMAX = (real)MPC_DU_MAX;
    /* warm start: reuse the persistent active set/solution, made box-consistent */
    for (int i = 0; i < MPC_NDU; ++i) {
        if (z[i] >  DUMAX) z[i] =  DUMAX;
        if (z[i] < -DUMAX) z[i] = -DUMAX;
        if (Wlo[i]) z[i] = -DUMAX;
        if (Whi[i]) z[i] =  DUMAX;
    }
    int maxit = (iters > 0) ? iters : (4 * MPC_NDU + 20);
    int it = 0;
    for (; it < maxit; ++it) {
        /* g = H z + f */
        for (int i = 0; i < MPC_NDU; ++i) {
            const real *Hi = Hmat + (long)i * MPC_NDU;
            real s = f[i];
            for (int l = 0; l < MPC_NDU; ++l) s += Hi[l] * z[l];
            gvec[i] = s;
        }
        CNT(cnt_mac, MPC_NDU * MPC_NDU);
        int m = 0;
        for (int i = 0; i < MPC_NDU; ++i)
            if (!Wlo[i] && !Whi[i]) free_idx[m++] = i;
        for (int i = 0; i < MPC_NDU; ++i) pstep[i] = 0.0;
        if (m > 0) {
            for (int a = 0; a < m; ++a) {
                int ia = free_idx[a];
                const real *Hi = Hmat + (long)ia * MPC_NDU;
                rhs[a] = -gvec[ia];
                for (int b = 0; b < m; ++b) Hff[a * m + b] = Hi[free_idx[b]];
            }
            if (chol_solve(Hff, m, rhs, psol) == 0)
                for (int a = 0; a < m; ++a) pstep[free_idx[a]] = psol[a];
        }
        /* ratio test: largest alpha in (0,1] keeping free vars in the box */
        real alpha = 1.0; int hitj = -1, hb = 0;
        for (int a = 0; a < m; ++a) {
            int j = free_idx[a];
            if (pstep[j] > 1e-14) {
                real aa = (DUMAX - z[j]) / pstep[j];
                if (aa < alpha) { alpha = aa; hitj = j; hb = 1; }
            } else if (pstep[j] < -1e-14) {
                real aa = (-DUMAX - z[j]) / pstep[j];
                if (aa < alpha) { alpha = aa; hitj = j; hb = -1; }
            }
        }
        if (hitj >= 0 && alpha < 1.0 - 1e-12) {
            for (int i = 0; i < MPC_NDU; ++i) z[i] += alpha * pstep[i];
            if (hb == 1) { z[hitj] =  DUMAX; Whi[hitj] = 1; }
            else         { z[hitj] = -DUMAX; Wlo[hitj] = 1; }
            continue;
        }
        /* full step -> free-subspace minimum; release the worst-KKT bound var */
        for (int i = 0; i < MPC_NDU; ++i) z[i] += pstep[i];
        for (int i = 0; i < MPC_NDU; ++i) {
            const real *Hi = Hmat + (long)i * MPC_NDU;
            real s = f[i];
            for (int l = 0; l < MPC_NDU; ++l) s += Hi[l] * z[l];
            gvec[i] = s;
        }
        CNT(cnt_mac, MPC_NDU * MPC_NDU);
        real best = 1e-7; int rel = -1, kind = 0;
        for (int i = 0; i < MPC_NDU; ++i) {
            if (Wlo[i] && gvec[i] < -best) { best = -gvec[i]; rel = i; kind = -1; }
            if (Whi[i] && gvec[i] >  best) { best =  gvec[i]; rel = i; kind = 1; }
        }
        if (rel < 0) { ++it; break; }
        if (kind < 0) Wlo[rel] = 0; else Whi[rel] = 0;
    }

    for (int i = 0; i < MPC_NU; ++i) du0[i] = (float)z[i];
    return it;
}
