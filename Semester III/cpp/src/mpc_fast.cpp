/*
 * mpc_fast.cpp - structured, factor-updating condensed MPC solver.
 * See mpc_fast.h. Plain C++, static buffers, no heap.
 *
 * Problem per step:  min 0.5 z'Hz + f'z  s.t.  |z_i| <= DU_MAX
 * Method: primal active set (same rules as mpc.cpp). The Cholesky factor of the
 * free block H[F,F] is carried between iterations and updated, not recomputed.
 * All matrices are stored packed, lower triangular, row-major: (i,j) j<=i is
 * at i*(i+1)/2 + j.
 *
 * Optional state constraints (roll, pitch, velocities, body rates) are handled
 * by a quadratic exterior penalty on the violated prediction rows. Each outer
 * pass is a generalised Newton step on the penalised problem, globalised by a
 * backtracking line search, and every pass reuses the box-QP solver above.
 */
#ifndef MPC_REAL
#define MPC_REAL double
#endif
#define MPC_GT MPC_REAL

#include "mpc_fast.h"
#include "mpc_struct.h"
#ifdef MPCF_NET
#include "mpc_net.h"
#endif

#include <cmath>

typedef MPC_REAL real;

#define NDU MPC_NDU
#define NPK MPC_NPK
#define PK(i, j) ((i) * ((i) + 1) / 2 + (j))

#ifdef MPCF_NO_COUNT
#define CNT(k, n) ((void)0)
#else
static long st[8];
#define CNT(k, n) (st[k] += (long)(n))
#endif
enum { S_MAC, S_DIV, S_SQRT, S_ITER, S_REFAC, S_APP, S_DEL, S_FAIL };

#define PD_TOL ((real)(sizeof(real) == 4 ? 1e-6 : 1e-13))
#define KKT_TOL ((real)(sizeof(real) == 4 ? 1e-5 : 1e-7))
#define STEP_EPS ((real)(sizeof(real) == 4 ? 1e-9 : 1e-14))

/* constrained prediction rows: NCON states at every horizon step */
#define NCON 8
#define NROW (MPC_N * NCON)
static const int   CON_IDX[NCON] = { 3, 4, 6, 7, 8, 9, 10, 11 };
static const float CON_B[NCON]   = { 0.7854f, 0.7854f, 8.0f, 8.0f, 4.0f, 2.0f, 2.0f, 2.0f };

/* ---- configuration and persistent state --------------------------------- */
static int   wsMode = MPCF_WS_PREV;
static float faaScale = 1.0f;
static int   cacheOn = 1;
static float snapFrac = 0.97f;
static real  conRho = 0;
static real  conMargin = 1;
static int   conOuter = 12;
static int   pdasAfter = -1;    /* primal iterations before a block pass; -1 = never */
static int   pdasPasses = 8;
static real  bestTau = 0;      /* external start must beat the shifted one by this relative margin */
static int   bestChoice = 0;    /* 0 shifted, 1 external, set by the last BEST start */
static const real *curH0 = 0;

static real z[NDU], g[NDU], f[NDU], pstep[NDU], rhs[NDU], psol[NDU];
static float zext[NDU];
static signed char extFlag[NDU];
static signed char Wlo[NDU], Whi[NDU];
static real Hdyn[NPK];
static real Hcon[NPK];
static real L[NPK];
static int  fl[NDU];
static int  m = 0;
static int  Lvalid = 0;
static unsigned Lver = 0, verCounter = 16;
static real e[MPC_NREF];
static real yfree[NROW];
static signed char vflag[NROW];
static real fcon[NDU], zprev[NDU], dvec[NDU], ztry[NDU], gtmp[NDU];

/* ---- weights (port of faa_weight_matrix.m, identical float arithmetic) -- */
static int mode_phase(int mode) {
    if (mode == 2 || mode == 3) return 1;
    if (mode == 4) return 2;
    if (mode == 5) return 3;
    return 0;
}

static void weights(int mode, float d, float q[MPC_NX]) {
    for (int i = 0; i < MPC_NX; ++i) q[i] = MPC_BASE_Q[i];
    if (d < 0.0f) d = 0.0f;
    const int landing = (mode == 4 || mode == 5);
    if (landing) {
        q[2] = 40.0f   + faaScale * MPC_FAA_ZALPHA   / std::exp(MPC_FAA_ZBETA   * d);
        q[3] = 1.0f    + faaScale * MPC_FAA_ATTALPHA / std::exp(MPC_FAA_ATTBETA * d);
        q[4] = 1.0f    + faaScale * MPC_FAA_ATTALPHA / std::exp(MPC_FAA_ATTBETA * d);
        q[8] = 3000.0f + faaScale * MPC_FAA_VZALPHA  / std::exp(MPC_FAA_VZBETA  * d);
    }
    if (mode == 0 || mode == 1) {
        q[3] = 0.5f; q[4] = 0.5f; q[9] = 0.1f; q[10] = 0.1f; q[11] = 0.2f;
        q[6] = 0.1f; q[7] = 0.1f; q[8] = 0.5f;
    } else if (mode == 2 || mode == 3) {
        q[6] = 60.0f; q[7] = 60.0f; q[8] = 800.0f;
    }
    if (mode == 5) { q[5] = 100.0f; q[9] = 30.0f; q[10] = 30.0f; q[11] = 30.0f; }
}

/* ---- packed helpers ------------------------------------------------------ */
static inline real hget(const real *H, int i, int j) {
    return (i >= j) ? H[PK(i, j)] : H[PK(j, i)];
}

/* out = H x + b, H packed symmetric */
static void sym_matvec(const real *H, const real *x, const real *b, real *out) {
    for (int i = 0; i < NDU; ++i) out[i] = b[i];
    for (int i = 0; i < NDU; ++i) {
        const real *Hi = H + PK(i, 0);
        const real xi = x[i];
        real s = Hi[i] * xi;
        for (int j = 0; j < i; ++j) {
            const real h = Hi[j];
            s += h * x[j];
            out[j] += h * xi;
        }
        out[i] += s;
    }
    CNT(S_MAC, NDU * (NDU + 1));
}

/* H(phase, q): phases 0,1 use the stored matrix directly, 2,3 add the four
 * deck-distance terms into the RAM buffer. */
static const real *assemble_H(int phase, const float q[MPC_NX], unsigned *ver) {
    const real *Hs = MPC_HSTAT_FLAT + (long)phase * NPK;
    if (phase < 2) { *ver = (unsigned)phase + 1; return Hs; }
    real qd[MPC_NDYN];
    const real *G[MPC_NDYN];
    for (int a = 0; a < MPC_NDYN; ++a) {
        qd[a] = (real)q[MPC_DYN_IDX[a]];
        G[a] = MPC_GDYN_FLAT + (long)a * NPK;
    }
    for (int k = 0; k < NPK; ++k) {
        real s = Hs[k];
        for (int a = 0; a < MPC_NDYN; ++a) s += qd[a] * G[a][k];
        Hdyn[k] = s;
    }
    CNT(S_MAC, MPC_NDYN * NPK);
    *ver = ++verCounter;
    return Hdyn;
}

/* ---- Cholesky of the free block, with append and delete ------------------ */
static int chol_build(const real *H, real shift) {
    for (int a = 0; a < m; ++a) {
        const int ia = fl[a];
        real *La = L + PK(a, 0);
        for (int b = 0; b <= a; ++b) {
            const real *Lb = L + PK(b, 0);
            real s = hget(H, ia, fl[b]);
            for (int k = 0; k < b; ++k) s -= La[k] * Lb[k];
            CNT(S_MAC, b);
            if (a == b) {
                const real hd = hget(H, ia, ia);
                s += shift * hd;
                if (s <= PD_TOL * hd) return -1;
                La[a] = std::sqrt(s);
                CNT(S_SQRT, 1);
            } else {
                La[b] = s / Lb[b];
                CNT(S_DIV, 1);
            }
        }
    }
    return 0;
}

static void refactor(const real *H) {
    CNT(S_REFAC, 1);
    real shift = 0;
    for (int tries = 0; tries < 6; ++tries) {
        if (chol_build(H, shift) == 0) return;
        CNT(S_FAIL, 1);
        shift = (shift == 0) ? (real)1e-10 : shift * 100;
    }
    m = 0;   /* give up: treat every variable as fixed this step */
}

static void chol_solve(const real *b, real *x) {
    for (int a = 0; a < m; ++a) {
        const real *La = L + PK(a, 0);
        real s = b[a];
        for (int k = 0; k < a; ++k) s -= La[k] * x[k];
        x[a] = s / La[a];
    }
    for (int a = m - 1; a >= 0; --a) {
        real s = x[a];
        for (int k = a + 1; k < m; ++k) s -= L[PK(k, a)] * x[k];
        x[a] = s / L[PK(a, a)];
    }
    CNT(S_MAC, m * m);
    CNT(S_DIV, 2 * m);
}

static int chol_append(const real *H, int j) {
    real *Lm = L + PK(m, 0);
    real dsum = hget(H, j, j);
    const real hjj = dsum;
    for (int a = 0; a < m; ++a) {
        const real *La = L + PK(a, 0);
        real s = hget(H, fl[a], j);
        for (int k = 0; k < a; ++k) s -= La[k] * Lm[k];
        Lm[a] = s / La[a];
        dsum -= Lm[a] * Lm[a];
    }
    CNT(S_MAC, m * (m + 1) / 2 + m);
    CNT(S_DIV, m);
    if (dsum <= PD_TOL * hjj) return -1;
    Lm[m] = std::sqrt(dsum);
    CNT(S_SQRT, 1);
    fl[m] = j;
    ++m;
    CNT(S_APP, 1);
    return 0;
}

/* remove free-list position k: L33' L33'^T = L33 L33^T + l32 l32^T */
static void chol_delete(int k) {
    const int n2 = m - k - 1;
    real v[NDU];
    for (int i = 0; i < n2; ++i) v[i] = L[PK(k + 1 + i, k)];
    for (int j = 0; j < n2; ++j) {
        real *Tjj = L + PK(k + 1 + j, k + 1 + j);
        const real r = std::sqrt((*Tjj) * (*Tjj) + v[j] * v[j]);
        const real c = r / (*Tjj);
        const real s = v[j] / (*Tjj);
        *Tjj = r;
        for (int i = j + 1; i < n2; ++i) {
            real *Tij = L + PK(k + 1 + i, k + 1 + j);
            *Tij = (*Tij + s * v[i]) / c;
            v[i] = c * v[i] - s * (*Tij);
        }
    }
    CNT(S_MAC, 2 * n2 * (n2 + 1));
    CNT(S_DIV, n2 * (n2 + 1) / 2 + n2);
    CNT(S_SQRT, n2);
    for (int r = k; r < m - 1; ++r) {
        real *dst = L + PK(r, 0);
        const real *src = L + PK(r + 1, 0);
        for (int c = 0; c < k; ++c) dst[c] = src[c];
        for (int c = k; c <= r; ++c) dst[c] = src[c + 1];
    }
    for (int a = k; a < m - 1; ++a) fl[a] = fl[a + 1];
    --m;
    CNT(S_DEL, 1);
}

/* ---- public API: configuration and diagnostics --------------------------- */
void mpcf_reset(void) {
    for (int i = 0; i < NDU; ++i) { z[i] = 0; Wlo[i] = Whi[i] = 0; zext[i] = 0; }
    m = 0; Lvalid = 0; Lver = 0;
#ifndef MPCF_NO_COUNT
    for (int i = 0; i < 8; ++i) st[i] = 0;
#endif
}

void mpcf_configure(int warmStart, float scale, int cacheFactor, float snap) {
    wsMode = warmStart; faaScale = scale; cacheOn = cacheFactor; snapFrac = snap;
}

void mpcf_configure_constraints(float rho, float margin, int maxOuter) {
    conRho = (real)rho; conMargin = (real)margin; conOuter = maxOuter;
}

void mpcf_configure_best(float tau) { bestTau = (real)tau; }

void mpcf_configure_pdas(int afterIters, int maxPasses) {
    pdasAfter = afterIters; pdasPasses = maxPasses;
}

void mpcf_set_flags(const signed char flags[NDU]) {
    for (int i = 0; i < NDU; ++i) extFlag[i] = flags[i];
}

void mpcf_set_z0(const float z0[NDU]) {
    for (int i = 0; i < NDU; ++i) zext[i] = z0[i];
}

int mpcf_last_choice(void) { return bestChoice; }

void mpcf_get_f(float out[NDU]) { for (int i = 0; i < NDU; ++i) out[i] = (float)f[i]; }
void mpcf_get_z(float out[NDU]) { for (int i = 0; i < NDU; ++i) out[i] = (float)z[i]; }
void mpcf_get_stats(long out[8]) {
#ifdef MPCF_NO_COUNT
    for (int i = 0; i < 8; ++i) out[i] = 0;
#else
    for (int i = 0; i < 8; ++i) out[i] = st[i];
#endif
}

static real objective(const real *H0, const real *zz);

static void apply_warm_start(real dumax) {
    int mode = wsMode;
    if (mode == MPCF_WS_BEST) {
        /* candidate A: shifted previous solution */
        real za[NDU];
        for (int i = 0; i < NDU - MPC_NU; ++i) za[i] = z[i + MPC_NU];
        for (int i = NDU - MPC_NU; i < NDU; ++i) za[i] = 0;
        real zb[NDU];
        for (int i = 0; i < NDU; ++i) {
            real v = (real)zext[i];
            zb[i] = v > dumax ? dumax : (v < -dumax ? -dumax : v);
            if (za[i] > dumax) za[i] = dumax;
            if (za[i] < -dumax) za[i] = -dumax;
        }
        const real ja = objective(curH0, za), jb = objective(curH0, zb);
        const real aa = ja < 0 ? -ja : ja;
        bestChoice = ((ja - jb) > bestTau * (aa > (real)1 ? aa : (real)1)) ? 1 : 0;
        mode = bestChoice ? MPCF_WS_EXT : MPCF_WS_SHIFT;
    }
    if (mode == MPCF_WS_COLD) {
        for (int i = 0; i < NDU; ++i) { z[i] = 0; Wlo[i] = Whi[i] = 0; }
    } else if (mode == MPCF_WS_SHIFT) {
        for (int i = 0; i < NDU - MPC_NU; ++i) {
            z[i] = z[i + MPC_NU]; Wlo[i] = Wlo[i + MPC_NU]; Whi[i] = Whi[i + MPC_NU];
        }
        for (int i = NDU - MPC_NU; i < NDU; ++i) { z[i] = 0; Wlo[i] = Whi[i] = 0; }
    } else if (mode == MPCF_WS_FLAGS) {
        for (int i = 0; i < NDU - MPC_NU; ++i) z[i] = z[i + MPC_NU];
        for (int i = NDU - MPC_NU; i < NDU; ++i) z[i] = 0;
        for (int i = 0; i < NDU; ++i) {
            Wlo[i] = (extFlag[i] < 0); Whi[i] = (extFlag[i] > 0);
        }
    } else if (mode == MPCF_WS_HYBRID) {
        for (int i = 0; i < NDU - MPC_NU; ++i) { Wlo[i] = Wlo[i + MPC_NU]; Whi[i] = Whi[i + MPC_NU]; }
        for (int i = NDU - MPC_NU; i < NDU; ++i) Wlo[i] = Whi[i] = 0;
        for (int i = 0; i < NDU; ++i) {
            z[i] = (real)zext[i];
            if (Whi[i] && z[i] <= 0) Whi[i] = 0;
            if (Wlo[i] && z[i] >= 0) Wlo[i] = 0;
        }
    } else if (mode == MPCF_WS_EXT) {
        const real thr = (real)snapFrac * dumax;
        for (int i = 0; i < NDU; ++i) {
            z[i] = (real)zext[i];
            Wlo[i] = Whi[i] = 0;
            if (z[i] >= thr) Whi[i] = 1;
            else if (z[i] <= -thr) Wlo[i] = 1;
        }
    }
    for (int i = 0; i < NDU; ++i) {
        if (z[i] >  dumax) z[i] =  dumax;
        if (z[i] < -dumax) z[i] = -dumax;
        if (Wlo[i]) z[i] = -dumax;
        if (Whi[i]) z[i] =  dumax;
    }
}

/* re-derive the working set from z (after a damped move that left the bounds) */
static void flags_from_z(real dumax) {
    for (int i = 0; i < NDU; ++i) {
        Wlo[i] = Whi[i] = 0;
        if (z[i] >=  dumax) { z[i] =  dumax; Whi[i] = 1; }
        else if (z[i] <= -dumax) { z[i] = -dumax; Wlo[i] = 1; }
    }
}

/* ---- box-constrained QP: primal active set with block (PDAS) passes -------- */
static void make_free_list(void) {
    m = 0;
    for (int i = 0; i < NDU; ++i) if (!Wlo[i] && !Whi[i]) fl[m++] = i;
}

/* Reuses the carried factor when the matrix version and the free set are
 * unchanged, otherwise factors the free block from scratch. */
static void ensure_factor(const real *H, unsigned ver) {
    int reuse = 0;
    if (cacheOn && Lvalid && Lver == ver) {
        signed char mark[NDU];
        for (int i = 0; i < NDU; ++i) mark[i] = 0;
        for (int a = 0; a < m; ++a) mark[fl[a]] = 1;
        reuse = 1;
        for (int i = 0; i < NDU; ++i)
            if (mark[i] != (!Wlo[i] && !Whi[i])) { reuse = 0; break; }
    }
    if (!reuse) {
        make_free_list();
        refactor(H);
    }
    Lvalid = 1;
    Lver = ver;
}

/* Primal active set on the free block; one bound is added or released per
 * iteration and the factor is updated. *converged is set when the KKT test passes. */
static int primal_loop(const real *H, const real *fv, real dumax, int maxit, int *converged) {
    int it = 0;
    *converged = 0;
    for (; it < maxit; ++it) {
        sym_matvec(H, z, fv, g);
        for (int i = 0; i < NDU; ++i) pstep[i] = 0;
        if (m > 0) {
            for (int a = 0; a < m; ++a) rhs[a] = -g[fl[a]];
            chol_solve(rhs, psol);
            for (int a = 0; a < m; ++a) pstep[fl[a]] = psol[a];
        }
        real alpha = 1; int hitj = -1, hb = 0, hpos = -1;
        for (int a = 0; a < m; ++a) {
            const int j = fl[a];
            if (pstep[j] > STEP_EPS) {
                const real aa = (dumax - z[j]) / pstep[j];
                if (aa < alpha) { alpha = aa; hitj = j; hb = 1; hpos = a; }
            } else if (pstep[j] < -STEP_EPS) {
                const real aa = (-dumax - z[j]) / pstep[j];
                if (aa < alpha) { alpha = aa; hitj = j; hb = -1; hpos = a; }
            }
        }
        if (hitj >= 0 && alpha < (real)1 - (real)1e-12) {
            for (int i = 0; i < NDU; ++i) z[i] += alpha * pstep[i];
            if (hb == 1) { z[hitj] =  dumax; Whi[hitj] = 1; }
            else         { z[hitj] = -dumax; Wlo[hitj] = 1; }
            chol_delete(hpos);
            continue;
        }
        for (int i = 0; i < NDU; ++i) z[i] += pstep[i];
        sym_matvec(H, z, fv, g);
        real best = KKT_TOL; int rel = -1, kind = 0;
        for (int i = 0; i < NDU; ++i) {
            if (Wlo[i] && g[i] < -best) { best = -g[i]; rel = i; kind = -1; }
            if (Whi[i] && g[i] >  best) { best =  g[i]; rel = i; kind = 1; }
        }
        if (rel < 0) { ++it; *converged = 1; break; }
        if (kind < 0) Wlo[rel] = 0; else Whi[rel] = 0;
        if (chol_append(H, rel) != 0) {
            CNT(S_FAIL, 1);
            make_free_list();
            refactor(H);
        }
    }
    return it;
}

/* Primal-dual active-set passes (semismooth Newton on z = P_box(z - D^-1 g)):
 * every variable is assigned to lower, upper or free in one go, the free block
 * is factored and solved. Returns the number of passes; leaves z inside the box. */
static int pdas(const real *H, const real *fv, real dumax, int *converged) {
    int pass = 0;
    *converged = 0;
    for (; pass < pdasPasses; ++pass) {
        sym_matvec(H, z, fv, g);
        int changed = 0;
        for (int i = 0; i < NDU; ++i) {
            const real t = z[i] - g[i] / hget(H, i, i);
            signed char w = 0;
            if (t > dumax) w = 1; else if (t < -dumax) w = -1;
            const signed char cw = Whi[i] ? 1 : (Wlo[i] ? -1 : 0);
            if (w != cw) changed = 1;
            Whi[i] = (w == 1); Wlo[i] = (w == -1);
            if (w == 1) z[i] = dumax; else if (w == -1) z[i] = -dumax;
        }
        CNT(S_DIV, NDU);
        int outside = 0;
        for (int i = 0; i < NDU; ++i)
            if (!Wlo[i] && !Whi[i] && (z[i] > dumax || z[i] < -dumax)) outside = 1;
        if (!changed && !outside) { *converged = 1; ++pass; break; }
        make_free_list();
        refactor(H);
        sym_matvec(H, z, fv, g);
        for (int a = 0; a < m; ++a) rhs[a] = -g[fl[a]];
        chol_solve(rhs, psol);
        for (int a = 0; a < m; ++a) z[fl[a]] += psol[a];
        Lvalid = 0;
    }
    /* project, so that the primal method can continue from a feasible point */
    for (int i = 0; i < NDU; ++i) {
        if (z[i] > dumax) z[i] = dumax;
        if (z[i] < -dumax) z[i] = -dumax;
    }
    flags_from_z(dumax);
    return pass;
}

/* Minimises 0.5 z'Hz + fv'z over |z_i| <= dumax, starting from the current z,
 * Wlo, Whi. H has identity-version `ver` (factor reuse key). Returns iterations;
 * a block pass counts as three iterations. */
static int solve_box(const real *H, unsigned ver, const real *fv, real dumax, int maxit) {
    ensure_factor(H, ver);
    int conv = 0;
    int first = maxit;
    if (pdasAfter >= 0 && pdasAfter < maxit) first = pdasAfter;
    int used = primal_loop(H, fv, dumax, first, &conv);
    if (!conv && pdasAfter >= 0 && used >= first && used < maxit) {
        int pc = 0;
        used += 3 * pdas(H, fv, dumax, &pc);
        Lvalid = 0;
        ensure_factor(H, ver);
        if (used < maxit) used += primal_loop(H, fv, dumax, maxit - used, &conv);
    }
    CNT(S_ITER, used);
    return used;
}

/* ---- state-constraint penalty -------------------------------------------- */
static inline int row_cols(int k) { return MPC_NU * (k + 1); }

/* y = free response + GammaY z for every constrained row */
static void eval_rows(const real *zz, real *y) {
    for (int k = 0; k < MPC_N; ++k) {
        const int cm = row_cols(k);
        for (int c = 0; c < NCON; ++c) {
            const float *Gr = MPC_GAMMAY + (long)(k * MPC_NY + CON_IDX[c]) * NDU;
            real s = yfree[k * NCON + c];
            for (int j = 0; j < cm; ++j) s += (real)Gr[j] * zz[j];
            y[k * NCON + c] = s;
        }
    }
    CNT(S_MAC, NCON * MPC_NU * MPC_N * (MPC_N + 1) / 2);
}

/* marks the violated rows at zz; returns their number */
static int classify(const real *zz, real *y) {
    eval_rows(zz, y);
    int nv = 0;
    for (int k = 0; k < MPC_N; ++k)
        for (int c = 0; c < NCON; ++c) {
            const int r = k * NCON + c;
            const real b = conMargin * (real)CON_B[c];
            if (y[r] > b) { vflag[r] = 1; ++nv; }
            else if (y[r] < -b) { vflag[r] = -1; ++nv; }
            else vflag[r] = 0;
        }
    return nv;
}

/* penalised objective at zz, using base Hessian H0 and base gradient f */
static real objective(const real *H0, const real *zz) {
    real yv[NROW];
    sym_matvec(H0, zz, f, gtmp);
    real J = 0;
    for (int i = 0; i < NDU; ++i) J += zz[i] * (gtmp[i] + f[i]);
    J *= (real)0.5;
    eval_rows(zz, yv);
    real pen = 0;
    for (int k = 0; k < MPC_N; ++k)
        for (int c = 0; c < NCON; ++c) {
            const int r = k * NCON + c;
            const real b = conMargin * (real)CON_B[c];
            real v = 0;
            if (yv[r] > b) v = yv[r] - b;
            else if (yv[r] < -b) v = yv[r] + b;
            pen += v * v;
        }
    return J + (real)0.5 * conRho * pen;
}

/* Hcon = H0 + rho * sum a a', fcon = f + rho * sum (c -+ b) a over violated rows */
static void build_penalised(const real *H0, const real *y) {
    for (int k = 0; k < NPK; ++k) Hcon[k] = H0[k];
    for (int i = 0; i < NDU; ++i) fcon[i] = f[i];
    long ops = 0;
    for (int k = 0; k < MPC_N; ++k) {
        const int cm = row_cols(k);
        for (int c = 0; c < NCON; ++c) {
            const int r = k * NCON + c;
            if (!vflag[r]) continue;
            const real b = conMargin * (real)CON_B[c];
            const real viol = (vflag[r] > 0) ? (y[r] - b) : (y[r] + b);
            /* rho*(c-b) a with c = y - a z is not needed: use rho*(yfree -+ b) */
            const real off = (vflag[r] > 0) ? (yfree[r] - b) : (yfree[r] + b);
            (void)viol;
            const float *Gr = MPC_GAMMAY + (long)(k * MPC_NY + CON_IDX[c]) * NDU;
            for (int p = 0; p < cm; ++p) {
                const real ap = conRho * (real)Gr[p];
                real *Hp = Hcon + PK(p, 0);
                for (int q = 0; q <= p; ++q) Hp[q] += ap * (real)Gr[q];
                fcon[p] += off * ap;
            }
            ops += cm * (cm + 1) / 2 + cm;
        }
    }
    CNT(S_MAC, ops);
}

/* ---- one MPC step: prepare (problem data) then solve -------------------- */
static const real *curH = 0;
static unsigned curVer = 0;
static int curMode = 0;
static float curDeck = 0;

void mpcf_prepare(const float x[MPC_NX], const float uPrev[MPC_NU],
                  const float ref[MPC_NREF], int mode, float deckDistance) {
    static const signed char conSlot[MPC_NY] = { -1, -1, -1, 0, 1, -1, 2, 3, 4, 5, 6, 7 };
    real xa0[MPC_NXA];
    for (int i = 0; i < MPC_NX; ++i) xa0[i] = (real)x[i];
    for (int i = 0; i < MPC_NU; ++i) xa0[MPC_NX + i] = (real)uPrev[i];

    float q[MPC_NX];
    weights(mode, deckDistance, q);

    /* e = diag(w) (PhiY xa0 - ref),  f = GammaY' e */
    for (int r = 0; r < MPC_NREF; ++r) {
        const float *Pr = MPC_PHIY + (long)r * MPC_NXA;
        real s = 0;
        for (int c = 0; c < MPC_NXA; ++c) s += (real)Pr[c] * xa0[c];
        const int ci = r % MPC_NY;
        if (conSlot[ci] >= 0) yfree[(r / MPC_NY) * NCON + conSlot[ci]] = s;
        e[r] = (s - (real)ref[r]) * (real)q[ci];
    }
    CNT(S_MAC, MPC_NREF * MPC_NXA);
    for (int c = 0; c < NDU; ++c) f[c] = 0;
    for (int r = 0; r < MPC_NREF; ++r) {
        const float *Gr = MPC_GAMMAY + (long)r * NDU;
        const real er = e[r];
        /* GammaY is block lower triangular: row r only touches the first
         * MPC_NU*(r/MPC_NY + 1) columns */
        const int cmax = MPC_NU * (r / MPC_NY + 1);
        for (int c = 0; c < cmax; ++c) f[c] += (real)Gr[c] * er;
        CNT(S_MAC, cmax);
    }

    curMode = mode;
    curDeck = deckDistance;
    curH = assemble_H(mode_phase(mode), q, &curVer);
}

int mpcf_solve(float du0[MPC_NU], int maxIter) {
    const real *H0 = curH;
    const unsigned ver0 = curVer;
    const real DUMAX = (real)MPC_DU_MAX;
    curH0 = H0;
    apply_warm_start(DUMAX);

    const int maxit = (maxIter > 0) ? maxIter : (4 * NDU + 20);
    int used = 0;

    if (conRho <= 0) {
        used = solve_box(H0, ver0, f, DUMAX, maxit);
    } else {
        real y[NROW];
        for (int outer = 0; outer < conOuter && used < maxit; ++outer) {
            const int nv = classify(z, y);
            const real *Hs = H0; unsigned vs = ver0; const real *fs = f;
            if (nv > 0) {
                build_penalised(H0, y);
                Hs = Hcon; vs = ++verCounter; fs = fcon;
            }
            for (int i = 0; i < NDU; ++i) zprev[i] = z[i];
            used += solve_box(Hs, vs, fs, DUMAX, maxit - used);
            real dn = 0;
            for (int i = 0; i < NDU; ++i) {
                dvec[i] = z[i] - zprev[i];
                const real a = dvec[i] < 0 ? -dvec[i] : dvec[i];
                if (a > dn) dn = a;
            }
            if (dn < (real)1e-9) break;
            /* no violated row at the start and none at the result: this is the
             * optimum of the unpenalised problem */
            if (nv == 0 && classify(z, y) == 0) break;
            /* backtracking on the penalised objective along zprev -> z */
            const real J0 = objective(H0, zprev);
            real J1 = objective(H0, z);
            const real tol = (real)1e-9 * ((J0 < 0 ? -J0 : J0) + 1);
            if (J1 > J0 + tol) {
                real alpha = 1;
                int bt = 0;
                do {
                    alpha *= (real)0.5; ++bt;
                    for (int i = 0; i < NDU; ++i) ztry[i] = zprev[i] + alpha * dvec[i];
                    J1 = objective(H0, ztry);
                } while (J1 > J0 + tol && bt < 8);
                for (int i = 0; i < NDU; ++i) z[i] = ztry[i];
                flags_from_z(DUMAX);
                Lvalid = 0;
            }
        }
    }

    for (int i = 0; i < MPC_NU; ++i) du0[i] = (float)z[i];
    return used;
}

#ifdef MPCF_NET
/* residual warm-start network: z0 = clamp(zshift + net(features, zshift)) */
void mpcf_net_predict(float z0[NDU]) {
    float in[NET_IN];
    float f1[NET_H], f2[NET_H];
    const float dm = 1.0f / MPC_DU_MAX;
    int n = 0;
    for (int i = 0; i < NDU; ++i, ++n) in[n] = ((float)std::asinh((float)f[i] / NET_SCALE[n]) - NET_MEAN[n]) / NET_STD[n];
    for (int i = 0; i < NROW; ++i, ++n) in[n] = ((float)std::asinh((float)yfree[i] / NET_SCALE[n]) - NET_MEAN[n]) / NET_STD[n];
    const int ph = mode_phase(curMode);
    for (int i = 0; i < 4; ++i, ++n) in[n] = ((i == ph ? 1.0f : 0.0f) - NET_MEAN[n]) / NET_STD[n];
    {
        float d = curDeck; d = d < 0 ? 0 : (d > 10 ? 10 : d);
        in[n] = ((d / 10.0f) - NET_MEAN[n]) / NET_STD[n]; ++n;
    }
    float zs[NDU];
    for (int i = 0; i < NDU - MPC_NU; ++i) zs[i] = (float)z[i + MPC_NU] * dm;
    for (int i = NDU - MPC_NU; i < NDU; ++i) zs[i] = 0.0f;
    for (int i = 0; i < NDU; ++i) in[n + i] = zs[i];
    for (int o = 0; o < NET_H; ++o) {
        const float *w = NET_W0 + (long)o * NET_IN;
        float s = NET_B0[o];
        for (int i = 0; i < NET_IN; ++i) s += w[i] * in[i];
        f1[o] = s > 0 ? s : 0;
    }
    for (int o = 0; o < NET_H; ++o) {
        const float *w = NET_W1 + (long)o * NET_H;
        float s = NET_B1[o];
        for (int i = 0; i < NET_H; ++i) s += w[i] * f1[i];
        f2[o] = s > 0 ? s : 0;
    }
    for (int o = 0; o < NDU; ++o) {
        const float *w = NET_W2 + (long)o * NET_H;
        float s = NET_B2[o] + zs[o];
        for (int i = 0; i < NET_H; ++i) s += w[i] * f2[i];
        s = s > 1 ? 1 : (s < -1 ? -1 : s);
        z0[o] = s * MPC_DU_MAX;
    }
    CNT(S_MAC, NET_IN * NET_H + NET_H * NET_H + NET_H * NDU);
}

int mpcf_step_net(const float x[MPC_NX], const float uPrev[MPC_NU],
                  const float ref[MPC_NREF], int mode, float deckDistance,
                  float du0[MPC_NU], int maxIter) {
    mpcf_prepare(x, uPrev, ref, mode, deckDistance);
    float z0[NDU];
    mpcf_net_predict(z0);
    mpcf_set_z0(z0);
    return mpcf_solve(du0, maxIter);
}
#endif

int mpcf_step(const float x[MPC_NX], const float uPrev[MPC_NU],
              const float ref[MPC_NREF], int mode, float deckDistance,
              float du0[MPC_NU], int maxIter) {
    mpcf_prepare(x, uPrev, ref, mode, deckDistance);
    return mpcf_solve(du0, maxIter);
}

void mpcf_get_shifted(float out[NDU]) {
    for (int i = 0; i < NDU - MPC_NU; ++i) out[i] = (float)z[i + MPC_NU];
    for (int i = NDU - MPC_NU; i < NDU; ++i) out[i] = 0.0f;
}

/* features for a learned warm start: f, free response of the constrained rows,
 * phase one-hot, deck distance */
void mpcf_get_features(float out[MPCF_NFEAT]) {
    int n = 0;
    for (int i = 0; i < NDU; ++i) out[n++] = (float)f[i];
    for (int i = 0; i < NROW; ++i) out[n++] = (float)yfree[i];
    const int ph = mode_phase(curMode);
    for (int i = 0; i < 4; ++i) out[n++] = (i == ph) ? 1.0f : 0.0f;
    out[n++] = curDeck;
}
