/*
 * daqp_wrap.h - one-call front end to DAQP for the condensed box QP of this project
 *
 *     min  0.5 z' H z + f' z      s.t.  -duMax <= z <= duMax,   z in R^56
 *
 * H arrives as its lower triangle packed by rows (row i holds i+1 values), f as 56 values.
 * The whole problem is set up again on every call, because the Hessian changes with the
 * weight schedule; that is how DAQP has to be used for this controller. The constraints are
 * passed to DAQP as simple bounds (ms = n), so no constraint matrix is stored.
 *
 * The same file is compiled for the laptop test (shared library) and for the STM32.
 * DAQP is built with DAQP_SINGLE_PRECISION on the board (the RAM does not hold the double
 * workspace) and in both precisions on the laptop.
 */
#ifndef DAQP_WRAP_H
#define DAQP_WRAP_H

#ifdef __cplusplus
extern "C" {
#endif

#define DW_N 56
#define DW_NPACK (DW_N * (DW_N + 1) / 2)

/* Tolerances and limits; call once before the first solve (0 keeps the DAQP default). */
void daqp_wrap_configure(double primal_tol, double dual_tol, double zero_tol,
                         double pivot_tol, int iter_limit);

/* Warm start: 1 starts every solve from the bounds that were active in the last solution shifted
 * by one step (the same start as the shifted warm start of the controller), 0 is a cold start.
 * Calling this also clears the stored solution. */
void daqp_wrap_set_warm(int on);

/* Streaming interface (the board loads the problem row by row as it arrives, so no second
 * copy of the packed Hessian is needed). Row i holds i+1 values. */
void daqp_wrap_load_row(int i, const float *row);
void daqp_wrap_load_f(const float *f);
int daqp_wrap_solve_loaded(float duMax, float *z, int *iters);

/* Optional free-running tick counter (the board sets it to the DWT cycle counter); the
 * duration of the setup (factorisation of H) and of the active-set solve are then stored. */
extern unsigned (*daqp_wrap_clock)(void);
extern unsigned daqp_wrap_setup_ticks, daqp_wrap_solve_ticks;

/* Solve one QP. Returns the DAQP exit flag (1 = optimal) and stores the active-set
 * iteration count. z receives the 56 values of the solution. */
int daqp_wrap_solve(const float *Hpacked, const float *f, float duMax, float *z, int *iters);

#ifdef __cplusplus
}
#endif

#endif
