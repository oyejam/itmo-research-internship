/* Compare the structured solver (mpc_fast.cpp) with the baseline (mpc.cpp). */
#include <cmath>
#include <cstdio>

#include "mpc.h"
#include "mpc_fast.h"
#include "oracle_vectors.h"

int main() {
    double worstBase = 0, worstOracle = 0;
    std::printf("idx  mode  it(base) it(fast)  max|fast-base|  max|fast-oracle|\n");
    for (int v = 0; v < TV_COUNT; ++v) {
        const OracleVec &t = ORACLE_VEC[v];
        float a[4], b[4];
        mpc_reset();
        const int ia = mpc_condensed_step(t.x, t.uPrev, t.ref, t.mode, t.deckDistance, a, 600);
        mpcf_reset();
        mpcf_configure(MPCF_WS_COLD, 1.0f, 1, 0.97f);
        const int ib = mpcf_step(t.x, t.uPrev, t.ref, t.mode, t.deckDistance, b, 600);
        double eb = 0, eo = 0;
        for (int i = 0; i < 4; ++i) {
            eb = std::fmax(eb, std::fabs((double)a[i] - b[i]));
            eo = std::fmax(eo, std::fabs((double)t.du0[i] - b[i]));
        }
        worstBase = std::fmax(worstBase, eb);
        worstOracle = std::fmax(worstOracle, eo);
        std::printf("%-4d %-5d %8d %8d   %12.3e   %14.3e\n", v, t.mode, ia, ib, eb, eo);
    }
    std::printf("\nworst |fast - baseline| : %.3e\nworst |fast - oracle|   : %.3e\n",
                worstBase, worstOracle);
    const bool ok = worstBase < 1e-5 && worstOracle < 2e-2;
    std::printf("RESULT: %s\n", ok ? "PASS" : "FAIL");
    return ok ? 0 : 1;
}
