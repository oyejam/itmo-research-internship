/*
 * mpc_fast.h - structured, factor-updating version of the condensed MPC solver.
 *
 * Same problem and same active-set method as mpc.cpp, with three changes that
 * leave the answer unchanged:
 *   1. H is assembled from precomputed matrices (H = Hphase + sum q_d G_d)
 *      instead of being formed from GammaY at every step,
 *   2. the Cholesky factor of the free block is kept and updated by rank-one
 *      operations when a bound is added or released,
 *   3. a persistent factor is reused when H and the free set did not change.
 *
 * The scalar type is chosen at build time with MPC_REAL (double or float).
 */
#ifndef MPC_FAST_H
#define MPC_FAST_H

#include "mpc_constants.h"

#ifdef __cplusplus
extern "C" {
#endif

/* warm-start policies */
#define MPCF_WS_PREV  0   /* previous solution and active set (baseline)     */
#define MPCF_WS_SHIFT 1   /* previous solution shifted by one step           */
#define MPCF_WS_COLD  2   /* zero start, no active bounds                    */
#define MPCF_WS_EXT   3   /* solution supplied with mpcf_set_z0()            */
#define MPCF_WS_HYBRID 4  /* values from mpcf_set_z0(), active set shifted from the last step */
#define MPCF_WS_FLAGS 6   /* shifted previous values, bound pattern from mpcf_set_flags() */
#define MPCF_WS_BEST  5   /* whichever of shifted-previous and mpcf_set_z0() has the lower cost */

void mpcf_reset(void);

/* warmStart: one of MPCF_WS_*; faaScale scales the three FAA amplitudes;
 * cacheFactor: 1 keeps the factor between steps when H is unchanged;
 * snap: with MPCF_WS_EXT, entries with |z| >= snap*DU_MAX start on the bound. */
void mpcf_configure(int warmStart, float faaScale, int cacheFactor, float snap);

/* State constraints on roll, pitch, velocities and body rates, as an exterior
 * quadratic penalty rho on the violated prediction rows. rho <= 0 switches the
 * constraint handling off. margin scales the limits (back-off), maxOuter caps
 * the number of Newton passes per step. Intended for double precision. */
void mpcf_configure_constraints(float rho, float margin, int maxOuter);

/* Block (primal-dual active-set) passes: after afterIters primal iterations
 * without convergence, run up to maxPasses block passes, then finish with the
 * primal method. afterIters < 0 disables them. */
void mpcf_configure_pdas(int afterIters, int maxPasses);

/* MPCF_WS_BEST: use mpcf_set_z0() only if its cost is lower than that of the
 * shifted start by more than tau times max(|cost|, 1). */
void mpcf_configure_best(float tau);

void mpcf_set_z0(const float z0[MPC_NDU]);

/* predicted bound pattern for MPCF_WS_FLAGS: -1 lower, 0 free, +1 upper */
void mpcf_set_flags(const signed char flags[MPC_NDU]);

/* Problem data for one step, then the solve. mpcf_step() is the two in a row.
 * Splitting them lets a warm start be computed from the features in between. */
void mpcf_prepare(const float x[MPC_NX], const float uPrev[MPC_NU],
                  const float ref[MPC_NREF], int mode, float deckDistance);
int  mpcf_solve(float du0[MPC_NU], int maxIter);

/* feature vector for a learned warm start (valid after mpcf_prepare):
 * f (NDU), constrained-row free response (N*8), phase one-hot (4), deck distance */
#define MPCF_NROW  (MPC_N * 8)
#define MPCF_NFEAT (MPC_NDU + MPCF_NROW + 5)
void mpcf_get_features(float out[MPCF_NFEAT]);
/* previous solution shifted by one step (what MPCF_WS_SHIFT would start from) */
void mpcf_get_shifted(float out[MPC_NDU]);

/* Same arguments as mpc_condensed_step(); maxIter <= 0 means no limit.
 * Returns the number of active-set iterations used. */
int mpcf_step(const float x[MPC_NX], const float uPrev[MPC_NU],
              const float ref[MPC_NREF], int mode, float deckDistance,
              float du0[MPC_NU], int maxIter);

/* with MPCF_WS_BEST: 1 if the last step started from mpcf_set_z0(), 0 if from the shifted solution */
int  mpcf_last_choice(void);
#ifdef MPCF_NET
/* learned warm start (build with -DMPCF_NET and cpp/include/mpc_net.h) */
void mpcf_net_predict(float z0[MPC_NDU]);
int  mpcf_step_net(const float x[MPC_NX], const float uPrev[MPC_NU],
                   const float ref[MPC_NREF], int mode, float deckDistance,
                   float du0[MPC_NU], int maxIter);
#endif

void mpcf_get_f(float f[MPC_NDU]);
void mpcf_get_z(float z[MPC_NDU]);
/* out: multiply-adds, divides, square roots, iterations, full factorisations,
 * appends, deletes, factorisation failures (all since the last mpcf_reset) */
void mpcf_get_stats(long out[8]);

#ifdef __cplusplus
}
#endif
#endif /* MPC_FAST_H */
