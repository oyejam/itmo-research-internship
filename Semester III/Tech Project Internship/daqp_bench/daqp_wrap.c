#include <string.h>
#include "api.h"
#include "daqp_wrap.h"

static c_float Hfull[DW_N * DW_N];
static c_float fvec[DW_N], ub[DW_N], lb[DW_N], xres[DW_N], lamres[DW_N + 1];
static int sensev[DW_N];
static DAQPSettings settings;
static int configured = 0;
static int warm = 0;
static c_float xprev[DW_N];

void daqp_wrap_set_warm(int on)
{
    int i;
    warm = on;
    for (i = 0; i < DW_N; ++i) xprev[i] = 0;      /* every landing starts from a cold state */
}

unsigned (*daqp_wrap_clock)(void) = 0;
unsigned daqp_wrap_setup_ticks = 0, daqp_wrap_solve_ticks = 0;

void daqp_wrap_configure(double primal_tol, double dual_tol, double zero_tol,
                         double pivot_tol, int iter_limit)
{
    daqp_default_settings(&settings);
    settings.eq_reduction = DAQP_EQ_REDUCTION_OFF;
    settings.presolve = 0;
    if (primal_tol > 0) settings.primal_tol = (c_float)primal_tol;
    if (dual_tol > 0)   settings.dual_tol   = (c_float)dual_tol;
    if (zero_tol > 0)   settings.zero_tol   = (c_float)zero_tol;
    if (pivot_tol > 0)  settings.pivot_tol  = (c_float)pivot_tol;
    if (iter_limit > 0) settings.iter_limit = iter_limit;
    configured = 1;
}

void daqp_wrap_load_row(int i, const float *row)
{
    int j;
    for (j = 0; j <= i; ++j) {
        Hfull[i * DW_N + j] = (c_float)row[j];
        Hfull[j * DW_N + i] = (c_float)row[j];
    }
}

void daqp_wrap_load_f(const float *f)
{
    int i;
    for (i = 0; i < DW_N; ++i) fvec[i] = (c_float)f[i];
}

int daqp_wrap_solve_loaded(float duMax, float *z, int *iters)
{
    int i;
    if (!configured) daqp_wrap_configure(0, 0, 0, 0, 0);
    for (i = 0; i < DW_N; ++i) {
        ub[i] = (c_float)duMax;
        lb[i] = (c_float)(-duMax);
        sensev[i] = 0;
    }

    DAQPProblem qp;
    memset(&qp, 0, sizeof(qp));
    qp.n = DW_N; qp.m = DW_N; qp.ms = DW_N;
    qp.H = Hfull; qp.f = fvec; qp.A = NULL;
    qp.bupper = ub; qp.blower = lb; qp.sense = sensev;

    DAQPResult res;
    memset(&res, 0, sizeof(res));
    res.x = xres; res.lam = lamres;

    if (warm) {                                     /* start from the bounds active in the shifted last solution */
        c_float xs[DW_N];
        for (i = 0; i < DW_N - 4; ++i) xs[i] = xprev[i + 4];
        for (i = DW_N - 4; i < DW_N; ++i) xs[i] = 0;
        daqp_primal_init_active(&qp, xs);
    }

    /* Same sequence as daqp_quadprog (setup, solve, free), with the two phases timed apart. */
    DAQPWorkspace work;
    work.settings = &settings;
    unsigned t0 = daqp_wrap_clock ? daqp_wrap_clock() : 0;
    int flag = setup_daqp_main(&qp, &work, &(res.setup_time),
                               DAQP_UPDATE_unconstrained | DAQP_UPDATE_eliminate);
    unsigned t1 = daqp_wrap_clock ? daqp_wrap_clock() : 0;
    res.exitflag = flag;
    if (flag >= 0) {
        daqp_solve(&res, &work);
        work.settings = NULL;
        free_daqp_workspace(&work);
        free_daqp_ldp(&work);
    }
    unsigned t2 = daqp_wrap_clock ? daqp_wrap_clock() : 0;
    daqp_wrap_setup_ticks = t1 - t0;
    daqp_wrap_solve_ticks = t2 - t1;

    for (i = 0; i < DW_N; ++i) { z[i] = (float)xres[i]; xprev[i] = xres[i]; }
    *iters = res.iter;
    return res.exitflag;
}

int daqp_wrap_solve(const float *Hpacked, const float *f, float duMax, float *z, int *iters)
{
    int i, k = 0;
    for (i = 0; i < DW_N; ++i) { daqp_wrap_load_row(i, Hpacked + k); k += i + 1; }
    daqp_wrap_load_f(f);
    return daqp_wrap_solve_loaded(duMax, z, iters);
}
