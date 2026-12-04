/*
 * test_oracle.cpp - check the C++ condensed MPC against the Python oracle.
 *
 * Runs every vector in tests/oracle_vectors.h through mpc_condensed_step and
 * compares du0 to the oracle's daqp solution. Passes if the worst-case
 * difference is within tolerance (input units: normalised rotor-speed^2).
 */
#include <cstdio>
#include <cmath>

#include "mpc.h"
#include "oracle_vectors.h"

int main() {
    const float TOL = 2.0e-2f;          /* rotor-speed^2 units (hover = 1.0) */
    const int ITERS = 600;

    float max_err = 0.0f, sum_err = 0.0f;
    int worst = -1;
    printf("%-4s %-6s %10s %10s %10s\n", "idx", "mode", "max|du|err",
           "cpp du0[0]", "orc du0[0]");
    for (int t = 0; t < TV_COUNT; ++t) {
        const OracleVec &v = ORACLE_VEC[t];
        float du0[MPC_NU];
        mpc_reset();   /* independent vectors -> cold start (match oracle) */
        mpc_condensed_step(v.x, v.uPrev, v.ref, v.mode, v.deckDistance, du0, ITERS);

        float e = 0.0f;
        for (int i = 0; i < MPC_NU; ++i) {
            float d = std::fabs(du0[i] - v.du0[i]);
            if (d > e) e = d;
        }
        sum_err += e;
        if (e > max_err) { max_err = e; worst = t; }
        printf("%-4d %-6d %10.2e %10.4f %10.4f\n", t, v.mode, e, du0[0], v.du0[0]);
    }

    printf("\nvectors      : %d\n", TV_COUNT);
    printf("mean max|err|: %.3e\n", sum_err / TV_COUNT);
    printf("worst |err|  : %.3e (vector %d)\n", max_err, worst);
    printf("tolerance    : %.3e\n", TOL);

    if (max_err <= TOL) {
        printf("RESULT: PASS - C++ matches the oracle within tolerance.\n");
        return 0;
    }
    printf("RESULT: FAIL - worst error exceeds tolerance.\n");
    return 1;
}
