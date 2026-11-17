/*
 * mpc.h — condensed input-increment MPC for the UAV-landing controller.
 *
 * Portable, dependency-free C++ (plain float arrays, static buffers, no heap,
 * no STL containers) so the SAME source compiles on the laptop (SIL) and on the
 * STM32F103ZET6 (PIL). The Hessian is never formed: H*z is applied on the fly
 * from GammaY (flash-resident), so RAM stays tiny and the FPU-less Cortex-M3
 * only touches O(N*nu) working vectors.
 *
 * Flight-mode codes (match oracle export):
 *   0 GET_ALTITUDE  1 APPROACH  2 TRACKING  3 TRACKING_STABLE
 *   4 DESCENT       5 FLARE     6 LANDED
 */
#ifndef MPC_H
#define MPC_H

#include "mpc_constants.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Fill q[12] with the FAA time-varying state weights for (mode, deckDistance).
 * Faithful port of faa_weight_matrix.m. */
void mpc_faa_weights(int mode, float deckDistance, float q[MPC_NX]);

/* Clear the warm-start state (active set + last solution). Call once before an
 * independent solve (e.g. each unit-test vector); the closed loop does NOT call
 * it, so consecutive steps warm-start from the previous active set. */
void mpc_reset(void);

/*
 * Solve one condensed MPC step.
 *   x            : current UAV state (12)
 *   uPrev        : previous input DEVIATION from hover (4)
 *   ref          : stacked reference over the horizon (MPC_NREF = N*ny)
 *   mode         : flight-mode code (see above)
 *   deckDistance : vertical UAV-deck distance (m)
 *   du0 (out)    : first input increment to apply (4)
 *   iters        : projected-gradient iterations (e.g. 400)
 * Returns the number of iterations actually run.
 */
int mpc_condensed_step(const float x[MPC_NX], const float uPrev[MPC_NU],
                       const float ref[MPC_NREF], int mode, float deckDistance,
                       float du0[MPC_NU], int iters);

#ifdef __cplusplus
}
#endif
#endif /* MPC_H */
